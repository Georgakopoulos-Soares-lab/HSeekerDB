---
name: bioinformatics-usefulness-assesser
description: 'HDNAdb feature audit and improvement advisor. Analyzes the current database, API, and React UI to propose missing bioinformatics features, richer visualizations, metadata enhancements, external integrations, and UX improvements. Use when you want to find gaps, plan new features, improve the frontend, or make the platform more useful for genomics researchers. Triggers: propose features, improve UI, add visualizations, missing features, what should I add, enrich UI, bioinformatics features, plugin ideas, hdnadb improvements.'
argument-hint: 'Focus area: ui | visualizations | api | metadata | integrations | all'
---

# HDNAdb Bioinformatics Usefulness Assesser

## Purpose

Perform a deep audit of the HDNAdb platform and produce a prioritized, actionable improvement plan covering:
- Missing bioinformatics features
- Richer or new visualizations
- UI/UX upgrades
- API enhancements
- Metadata and annotation enrichment
- External plugin/tool integrations

This is a **proposal skill** — no code is written unless the user asks for implementation. Output is a structured assessment with rationale.

---

## When to Use

- "What features are missing from HDNAdb?"
- "How can I improve the UI?"
- "What visualizations should I add?"
- "What plugins or integrations would be useful?"
- "Make HDNAdb more useful for researchers"
- "Propose improvements"

---

## Procedure

### Step 1 — Read the Current State

Read these files to understand what already exists before proposing anything new:

**Frontend components** (what's already built):
- [App.tsx](../../../frontend/src/App.tsx) — tab layout and navigation
- [StatsDashboard.tsx](../../../frontend/src/components/StatsDashboard.tsx)
- [AssemblyProfile.tsx](../../../frontend/src/components/AssemblyProfile.tsx)
- [GenomeBrowser.tsx](../../../frontend/src/components/GenomeBrowser.tsx)
- [DensityHeatmap.tsx](../../../frontend/src/components/DensityHeatmap.tsx)
- [ProportionExplorer.tsx](../../../frontend/src/components/ProportionExplorer.tsx)
- [SequenceAnalyzer.tsx](../../../frontend/src/components/SequenceAnalyzer.tsx)
- [AdvancedSearch.tsx](../../../frontend/src/components/AdvancedSearch.tsx)
- [DataExport.tsx](../../../frontend/src/components/DataExport.tsx)

**API surface** (what's already queryable):
- [regions.py](../../../backend/routers/regions.py)
- [assemblies.py](../../../backend/routers/assemblies.py)
- [stats.py](../../../backend/routers/stats.py)
- [sequences.py](../../../backend/routers/sequences.py)
- [search.py](../../../backend/routers/search.py)

**Data model**:
- [types.ts](../../../frontend/src/api/types.ts) — all frontend types
- [schema.sql](../../../pipeline/schema.sql) — DB schema

### Step 2 — Assess by Category

For each category below, identify gaps relative to the existing implementation and propose concrete improvements with bioinformatics rationale.

---

## Assessment Categories

### 1. Visualizations

Evaluate and propose for these visualization types — note which already exist:

| Already Exists | Proposed Additions |
|---|---|
| Density heatmap (chromosome-level windows) | **Circos-style circular genome plot** — show H-DNA density per chromosome as arcs; useful for comparing distribution across all chromosomes simultaneously |
| Proportion explorer (GA/GT/AT bins) | **Ternary / triangle plot** — plot all 3 proportions (GA, GT, AT) simultaneously in a single triangular composition plot; reveals clustering of sequence types |
| Arm-length histogram in stats | **Violin + box overlay** — replace or supplement histograms with violin plots showing full distribution shape for arm_length and sequence_length |
| Motif frequency table | **Sequence logo / PWM viewer** — visualize top H-DNA motifs as position weight matrix logos (like WebLogo); shows nucleotide conservation per position |
| Simple line/bar charts | **Scatter plot: GA vs GT proportion colored by is_HDNA** — reveals decision boundaries between H-DNA positive/negative; key for understanding classification |
| Per-assembly stats table | **Phylogenetic tree with H-DNA overlay** — map H-DNA prevalence onto a species tree; requires NCBI taxonomy lineage fetch |
| None | **Genome-wide Manhattan plot** — plot H-DNA site density across chromosomal positions (like GWAS Manhattan); intuitive for genomicists |
| None | **IGV.js embedded genome browser** — replace the custom paginated table with a full IGV.js track-based viewer; load H-DNA sites as a BED track |

### 2. Missing Bioinformatics Features

| Feature | Rationale |
|---|---|
| **Taxonomic lineage drill-down** | Currently only organism_name is stored. Add kingdom/phylum/class/order/family/genus from NCBI Taxonomy. Enables filtering by clade (e.g. "all Firmicutes"). |
| **GC content per assembly** | Critical genomic property. Correlates strongly with H-DNA propensity. Fetch from NCBI assembly stats or compute from seqID sequences. |
| **Repeat masking flag** | H-DNA sites overlapping known repetitive elements (SINE, LINE, LTR) are biologically different. Add RepeatMasker overlap annotation. |
| **Gene feature overlap** | Annotate sites as: coding / UTR / intron / intergenic using NCBI gene features. H-DNA in promoters vs exons is a key research question. |
| **Strand-specific querying** | Mirror repeats are strand-symmetric but downstream analyses (e.g. transcription direction) need strand. Add forward/reverse strand column. |
| **Sequence entropy / complexity filter** | Low-complexity sequences (dust-masked) inflate H-DNA counts. Add Shannon entropy or SEG complexity score per site. |
| **Cross-species conservation score** | For assemblies with multiple strains/species, compute how many share the same H-DNA site (syntenic conservation). |
| **Enrichment analysis endpoint** | Given a user-selected set of assemblies or chromosomes, compute whether H-DNA is enriched vs background (hypergeometric test). |
| **JASPAR / motif database integration** | Match H-DNA arm sequences against known transcription factor binding sites (JASPAR) — H-DNA in TF binding sites has regulatory implications. |
| **Batch accession lookup API** | POST endpoint accepting a list of genomic coordinates (BED format) and returning all overlapping H-DNA sites — critical for researchers with their own data. |

### 3. UI / UX Improvements

| Area | Current State | Proposed |
|---|---|---|
| **Navigation** | Flat tab bar, all tabs always visible | Collapsible sidebar with section grouping (Analysis / Export / Info); keyboard shortcut navigation (1–9) |
| **Search** | Multi-field form with filters | Add a **natural language query bar** powered by backend SQL translation (e.g. "all Campylobacter phage sites with arm_length > 50") |
| **Assembly Browser** | Table view | Add **species card grid** with organism thumbnail from NCBI, assembly stats sparklines, and quick-compare checkboxes |
| **Data Export** | Format selector + download | Add **real-time preview** of first 10 rows before download; add **R/Python code snippet** generator for the current query |
| **URL state** | No deep-linking | Encode active tab + filter state in URL hash so analyses can be bookmarked and shared |
| **Dark mode** | Not present | Add dark/light toggle (Tailwind `dark:` classes) |
| **Loading states** | Spinner only | Add skeleton loaders that match the layout of each component |
| **Error handling** | Basic | Show diff between "no results" vs "server error" vs "query too broad"; suggest query adjustments |
| **Responsive layout** | Desktop-only | Make sidebar and tables mobile-responsive for tablet use at bench |
| **Tooltips on data points** | Missing in charts | Rich hover tooltips on all chart elements showing exact values + NCBI links |

### 4. API Enhancements

| Endpoint | Proposed Enhancement |
|---|---|
| `GET /api/v1/regions` | Add `?format=bed` / `?format=gff3` response format directly (no separate export endpoint needed) |
| `GET /api/v1/assemblies` | Add `?taxon_rank=genus&taxon_name=Campylobacter` filter; add `?min_hdna_pct=X` filter |
| `GET /api/v1/stats` | Add per-assembly breakdown endpoint: `GET /api/v1/stats/assembly/{accession}` returning full stats for one organism |
| New: `POST /api/v1/intersect` | Accept BED file body, return all H-DNA sites overlapping the user's regions — the #1 most useful feature for bench biologists |
| New: `GET /api/v1/taxonomy/{accession}` | Return full NCBI lineage (kingdom → species) for an assembly |
| New: `GET /api/v1/compare` | Accept two accessions, return side-by-side proportion stats, arm-length distributions, H-DNA density per chromosome |
| New: `GET /api/v1/motifs/logo` | Return position weight matrix JSON for the top-N motifs filtered by current query |
| New: `WebSocket /ws/query` | Stream large result sets progressively instead of chunked HTTP downloads |

### 5. Metadata & Annotation Enrichment

| Metadata | Source | Priority |
|---|---|---|
| **NCBI Taxonomy lineage** | `https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=taxonomy&id={taxid}` | High — enables taxonomic filtering |
| **Assembly genome size (bp)** | NCBI Datasets API `dataset_report.assembly_info.total_length` | High — needed for H-DNA density normalization |
| **Assembly N50** | NCBI Datasets API | Medium — assembly quality metric |
| **RefSeq category** | NCBI Datasets (reference/representative/other) | Medium — filter high-quality assemblies |
| **BioProject / BioSample** | Already partially in NCBI response | Medium — links to experimental context |
| **Publication (PubMed)** | NCBI Assembly → BioProject → PubMed | Low — link sites to original sequencing papers |
| **Host organism** (for phages/viruses) | NCBI BioSample `host` attribute | High for viral assemblies — ~50 phage assemblies in the DB |

### 6. External Integrations & Plugins

| Integration | What It Adds |
|---|---|
| **IGV.js** | Embedded genome browser; H-DNA sites as a BED track alongside gene annotations |
| **JBrowse 2** | Full-featured alternative to IGV.js; supports synteny views across assemblies |
| **UCSC Genome Browser links** | Deep-link from any site to the equivalent UCSC region view for human/mouse |
| **Ensembl REST API** | Fetch gene overlaps for eukaryotic assemblies with Ensembl IDs |
| **Rfam / JASPAR motif matching** | Match arm sequences against RNA/TF motif databases |
| **Galaxy Tool** | Export current query directly into a Galaxy workflow for downstream analysis |
| **R/Bioconductor package** | Thin API wrapper as an R package (`hdnadbr`) so bench biologists can query directly from R |
| **Python SDK** | `pip install hdnadb-client` — simple Python client mirroring the REST API |
| **NCBI BLAST link** | For any sequence in the Sequence Analyzer, add a "BLAST this" button → NCBI BLAST with pre-filled query |
| **Citation manager export** | Export assembly metadata as BibTeX / RIS for publication reference lists |

---

## Output Format

Produce a structured report with:

1. **Executive Summary** — 3-5 sentence overview of the platform's current strength and biggest gaps
2. **Priority Matrix** — table of all proposals ranked by: Impact (H/M/L) × Effort (H/M/L)
3. **Section-by-section proposals** — as detailed above
4. **Quick wins** — features that can be implemented in < 1 day
5. **Roadmap suggestions** — logical sequence for implementing high-impact features

If an argument is passed (e.g. `/bioinformatics-usefulness-assesser ui`), focus the assessment on that category only.

---

## Context

- **Database**: 88,997,221 H-DNA sites, 144,638 assemblies (100% organism names populated), DuckDB 0.10.3
- **H-DNA prevalence**: ~13.7% of sites are H-DNA positive
- **Existing tabs**: Dashboard, Assembly Browser, Genome Browser, Density Heatmap, Proportion Explorer, Sequence Analyzer, Advanced Search, Data Export
- **Stack**: React 18 + TypeScript + Vite + TanStack Query / FastAPI + DuckDB / conda `hdnadb`
- **Export formats**: TSV, BED, BED6, FASTA
