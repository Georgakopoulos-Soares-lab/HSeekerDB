# syntax=docker/dockerfile:1
# ──────────────────────────────────────────────────────────────────────────────
# HDNAdb — production image for Railway.
#
# Multi-stage:
#   1) frontend  → compile the Vite/React SPA to static assets
#   2) tpxbuild  → compile the Triplexator C++ binary (patched for modern toolchains)
#   3) runtime   → python deps + R/Bioconductor `triplex` + the triplexator binary
#
# The 42GB DuckDB file is NOT in this image. It is fetched at first boot by
# entrypoint.sh from $DB_DOWNLOAD_URL onto a mounted Railway Volume.
#
# Sequence-scoring engines provisioned here:
#   • hseeker     — pip (manylinux x86_64 wheel), in requirements.txt
#   • triplexator — built in stage 2, copied to /usr/local/bin/triplexator
#   • triplex     — Bioconductor R package, installed into the runtime image
# ──────────────────────────────────────────────────────────────────────────────

# ── Stage 1: build frontend ─────────────────────────────────────────────────
FROM node:20-bookworm-slim AS frontend
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build


# ── Stage 2: build triplexator ───────────────────────────────────────────────
# Triplexator (v1.3.2, ~2013) bundles an old SeqAn that needs two patches to
# compile on a modern C++11 standard library:
#   1) drop explicit template args from std::make_pair<...>(...)  (ill-formed in C++11)
#   2) make RepeatLess_::operator() const  (std::map calls the comparator as const)
FROM debian:bookworm-slim AS tpxbuild
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      git cmake g++ make libboost-iostreams-dev zlib1g-dev ca-certificates \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /build
RUN git clone --depth 1 https://github.com/Gurado/triplexator.git
WORKDIR /build/triplexator

# Patch 1 — explicit make_pair template args.
RUN sed -i \
 's|::std::make_pair<unsigned,::std::pair< ::std::string,unsigned> >(seqNo,::std::make_pair< ::std::string,unsigned>(filename,seqNoWithinFile))|::std::make_pair(seqNo, ::std::make_pair(filename, seqNoWithinFile))|g' \
 src/triplexator.cpp
# Patch 2 — const comparator operator().
RUN sed -i \
 's|inline bool operator() (TPos const &a, TPos const &b) {|inline bool operator() (TPos const \&a, TPos const \&b) const {|' \
 src/seqan/index/repeat_base.h
# Patch 3 — qualify unguarded empty() calls. SeqAn (~2013) calls empty(finder.hits)
# unqualified; on GCC 12 / C++17 this is ambiguous with std::empty() (find_index_qgrams.h:491
# + 4 sibling copies in find_pigeonhole.h/find_swift.h). Qualify to seqan::empty.
RUN sed -i 's|!empty(finder.hits)|!seqan::empty(finder.hits)|g' \
      src/find_index_qgrams.h \
      src/seqan/index/find_pigeonhole.h \
      src/seqan/index/find_swift.h

RUN mkdir -p build/Release && cd build/Release \
 && cmake ../.. \
      -DCMAKE_BUILD_TYPE=Release \
      -DCMAKE_POLICY_VERSION_MINIMUM=3.5 \
      -DCMAKE_CXX_FLAGS="-w -DSEQAN_HAS_ZLIB=1 -DSEQAN_HAS_BZIP2=0" \
 && make -j"$(nproc)" \
 && test -x /build/triplexator/bin/triplexator


# ── Stage 3: python runtime ──────────────────────────────────────────────────
FROM python:3.11-slim-bookworm AS runtime

# System deps:
#   curl/ca-certificates/gzip/rsync — DB download at boot
#   r-base + r-base-dev + build-essential — run/compile the Bioconductor triplex pkg
#   libcurl4-openssl-dev — curl-config for R RCurl (→ GenomeInfoDb/Biostrings/triplex)
#   libboost-iostreams-dev — runtime shared lib for the triplexator binary
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      curl ca-certificates gzip rsync \
      r-base r-base-dev build-essential \
      libcurl4-openssl-dev \
      libboost-iostreams-dev zlib1g \
 && rm -rf /var/lib/apt/lists/*

# Bioconductor triplex (compiles Biostrings + deps — slow, but cached as a layer).
RUN R -e 'install.packages("BiocManager", repos="https://cloud.r-project.org"); BiocManager::install("triplex", update=FALSE, ask=FALSE)' \
 && R -e 'library(triplex); cat("triplex", as.character(packageVersion("triplex")), "OK\n")'

WORKDIR /app

# Python deps (pinned — duckdb==0.10.3 must match the DB storage format; hseeker scoring).
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Triplexator binary from the build stage.
COPY --from=tpxbuild /build/triplexator/bin/triplexator /usr/local/bin/triplexator

# Backend source (includes backend/scoring/triplex_score.R).
COPY backend/ ./backend/

# Pipeline scripts (includes migrations/add_assembly_taxonomy.py run at boot).
COPY pipeline/ ./pipeline/

# Built frontend → exactly where backend/main.py expects it (repo-root/frontend/dist).
COPY --from=frontend /build/frontend/dist ./frontend/dist

# Entrypoint downloads the DB (if absent) then launches uvicorn.
COPY entrypoint.sh ./entrypoint.sh
RUN chmod +x ./entrypoint.sh

# Defaults — overridden by Railway env vars.
#   DUCKDB_PATH points at the mounted volume; DB_DOWNLOAD_URL must be set in Railway.
#   TRIPLEXATOR_BIN / RSCRIPT_CMD wire the scoring engines (no conda in the image).
ENV DUCKDB_PATH=/data/hdnadb_extractions.duckdb \
    TRIPLEXATOR_BIN=/usr/local/bin/triplexator \
    RSCRIPT_CMD=Rscript \
    PYTHONUNBUFFERED=1 \
    PORT=8000

ENTRYPOINT ["./entrypoint.sh"]
