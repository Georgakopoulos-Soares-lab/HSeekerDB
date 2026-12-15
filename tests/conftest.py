"""
tests/conftest.py
==================
Shared pytest fixtures that build a small DuckDB seeded with representative data
matching the **current** (June 2026 migration) schema:

  hdna_sites:  id, assembly_acc, seq_id, start, end, left_arm, right_arm,
               arm_length, spacer_sequence, spacer_length, full_sequence,
               total_length, ga_pct, ct_pct, mirror_identity, is_perfect

  assembly_metadata: accession + NCBI metadata columns
  assemblies:        accession only (enrichment-progress count)

The production DB additionally has pre-aggregated cache tables
(global_stats_cache, arm_length_dist_cache, …). We deliberately omit them so the
API endpoints exercise their *live* fallback queries against hdna_sites.
"""
import pytest
import duckdb


@pytest.fixture(scope="session")
def test_db_path(tmp_path_factory) -> str:
    db_dir = tmp_path_factory.mktemp("db")
    db_path = str(db_dir / "test_hdnadb.duckdb")
    conn = duckdb.connect(db_path)
    _seed_db(conn)
    conn.close()
    return db_path


# Seed rows: (assembly_acc, seq_id, start, left_arm, right_arm, arm_length,
#             spacer, spacer_length, ga_pct, ct_pct, mirror_identity, is_perfect)
# 12 rows · 2 assemblies (pig + human) · perfect/imperfect mix. left_arm holds
# the substring 'gccc' on two rows (motif-search tests).
_SEED_ROWS = [
    # pig — CM000812.6
    ("GCA_000003025.7", "CM000812.6",  10837, "aataaagaaa", "aaagaaataa", 10, "t",      1, 90.0,  5.0, 95.0, False),
    ("GCA_000003025.7", "CM000812.6",  23936, "aaaaacaaaaa", "aaaaacaaaaa", 11, "c",     1, 90.0,  0.0, 92.0, False),
    ("GCA_000003025.7", "CM000812.6",  88807, "gcccccgccc", "cccgcccccg", 12, None,      0,  8.0, 92.0, 100.0, True),
    ("GCA_000003025.7", "CM000812.6", 141023, "ggcgggggggca", "acgggggggcgg", 12, "ag",   2, 90.0, 90.0, 100.0, True),
    ("GCA_000003025.7", "CM000812.6", 214104, "ggagagagagag", "gagagagagagg", 12, "gga",  3, 100.0, 58.0, 100.0, True),
    ("GCA_000003025.7", "CM000812.6", 214513, "gagggagaga", "agagagggag", 10, "g",        1, 100.0, 60.0, 96.0, True),
    # pig — CM000813.6
    ("GCA_000003025.7", "CM000813.6",  50000, "aaaaaaaaaa", "aaaaaaaaaa", 10, None,       0, 50.0,  0.0, 91.0, False),
    ("GCA_000003025.7", "CM000813.6", 100000, "gtgtgtgtgt", "tgtgtgtgtg", 10, "g",        1, 50.0, 50.0, 93.0, False),
    # human — NC_000001.11
    ("GCA_000001405.29", "NC_000001.11", 5000, "gcgcgcgcgc", "cgcgcgcgcg", 10, "t",       1, 50.0, 50.0, 100.0, True),
    ("GCA_000001405.29", "NC_000001.11", 6000, "aaaaaaaaaa", "aaaaaaaaaa", 10, None,       0, 100.0, 0.0, 91.0, False),
    ("GCA_000001405.29", "NC_000001.11", 7000, "tttttttttt", "tttttttttt", 10, "a",        1,  0.0, 90.0, 92.0, False),
    ("GCA_000001405.29", "NC_000001.11", 8000, "gccccccccc", "gggggggggc", 10, None,       0, 10.0, 90.0, 100.0, True),
]


def _seed_db(conn: duckdb.DuckDBPyConnection) -> None:
    conn.execute("CREATE SEQUENCE hdna_sites_seq START 1")
    conn.execute("""
        CREATE TABLE hdna_sites (
            id              BIGINT PRIMARY KEY DEFAULT nextval('hdna_sites_seq'),
            assembly_acc    VARCHAR NOT NULL,
            seq_id          VARCHAR NOT NULL,
            start           INTEGER NOT NULL,
            "end"           INTEGER NOT NULL,
            left_arm        VARCHAR NOT NULL,
            right_arm       VARCHAR NOT NULL,
            arm_length      SMALLINT NOT NULL,
            spacer_sequence VARCHAR,
            spacer_length   TINYINT NOT NULL DEFAULT 0,
            full_sequence   VARCHAR NOT NULL,
            total_length    SMALLINT NOT NULL,
            ga_pct          FLOAT NOT NULL,
            ct_pct          FLOAT NOT NULL,
            mirror_identity FLOAT NOT NULL,
            is_perfect      BOOLEAN NOT NULL
        )
    """)

    conn.execute("""
        CREATE TABLE assembly_metadata (
            accession        VARCHAR PRIMARY KEY,
            refseq_accession VARCHAR,
            assembly_name    VARCHAR,
            organism_name    VARCHAR,
            common_name      VARCHAR,
            tax_id           INTEGER,
            species_tax_id   INTEGER,
            assembly_level   VARCHAR,
            assembly_status  VARCHAR,
            release_date     DATE,
            seq_rel_date     DATE,
            bioproject       VARCHAR,
            biosample        VARCHAR,
            infraspecific_name VARCHAR,
            total_length     BIGINT,
            ungapped_length  BIGINT,
            num_chromosomes  INTEGER,
            num_scaffolds    INTEGER,
            num_contigs      INTEGER,
            scaffold_n50     BIGINT,
            scaffold_l50     INTEGER,
            contig_n50       BIGINT,
            contig_l50       INTEGER,
            gc_percent       FLOAT,
            annotation_source VARCHAR,
            gene_count_total INTEGER,
            gene_count_protein INTEGER,
            fetched_at       DATE,
            domain   VARCHAR, kingdom VARCHAR, phylum VARCHAR, "class" VARCHAR,
            "order"  VARCHAR, family  VARCHAR, genus  VARCHAR, species VARCHAR
        )
    """)

    # FK target referenced by enrichment-progress count.
    conn.execute("CREATE TABLE assemblies (accession VARCHAR PRIMARY KEY)")

    conn.execute("""
        INSERT INTO assembly_metadata
            (accession, assembly_name, organism_name, common_name, tax_id,
             assembly_level, total_length, scaffold_n50, gc_percent)
        VALUES
            ('GCA_000003025.7', 'Sscrofa11.1', 'Sus scrofa', 'pig',
             9823, 'Chromosome', 2501912388, 68718059, 42.46),
            ('GCA_000001405.29', 'GRCh38.p14', 'Homo sapiens', 'human',
             9606, 'Chromosome', 3099441038, 67794873, 38.87)
    """)
    conn.execute("INSERT INTO assemblies VALUES ('GCA_000003025.7'), ('GCA_000001405.29')")

    # Orphan: metadata for an assembly that has NO sites in the current dataset
    # (as left behind after a dataset refresh). It must never be counted by the
    # taxonomy / coverage / levels aggregates — see TestOrphanMetadata.
    conn.execute("""
        INSERT INTO assembly_metadata
            (accession, organism_name, assembly_level, domain, kingdom, phylum,
             "class", "order", family, genus, species)
        VALUES
            ('GCA_999999999.1', 'Orphanus absentis', 'Scaffold', 'Archaea', 'Orphanota',
             'Orphanophyta', 'Orphanopsida', 'Orphanales', 'Orphanaceae', 'Orphanus',
             'Orphanus absentis')
    """)

    # Taxonomic lineage (matches the add_assembly_taxonomy migration output).
    conn.execute("""
        UPDATE assembly_metadata SET
            domain='Eukaryota', kingdom='Metazoa', phylum='Chordata', "class"='Mammalia',
            "order"='Artiodactyla', family='Suidae', genus='Sus', species='Sus scrofa'
        WHERE accession='GCA_000003025.7'
    """)
    conn.execute("""
        UPDATE assembly_metadata SET
            domain='Eukaryota', kingdom='Metazoa', phylum='Chordata', "class"='Mammalia',
            "order"='Primates', family='Hominidae', genus='Homo', species='Homo sapiens'
        WHERE accession='GCA_000001405.29'
    """)

    rows = []
    for (acc, seq_id, start, left, right, arm_len, spacer, sp_len, ga, ct, ident, perfect) in _SEED_ROWS:
        full = f"{left}{spacer or ''}{right}"
        total = len(full)
        end = start + total
        rows.append((acc, seq_id, start, end, left, right, arm_len,
                     spacer, sp_len, full, total, ga, ct, ident, perfect))

    conn.executemany("""
        INSERT INTO hdna_sites
            (assembly_acc, seq_id, start, "end", left_arm, right_arm, arm_length,
             spacer_sequence, spacer_length, full_sequence, total_length,
             ga_pct, ct_pct, mirror_identity, is_perfect)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
    """, rows)

    # Pre-aggregated per-assembly cache (matches production; powers the cached
    # list path + taxonomy summary join).
    conn.execute("""
        CREATE TABLE assembly_stats_cache AS
        SELECT assembly_acc,
               COUNT(*)::INTEGER AS total_sites,
               SUM(is_perfect::INT)::INTEGER AS perfect_sites,
               COUNT(DISTINCT seq_id)::INTEGER AS unique_chromosomes
        FROM hdna_sites GROUP BY assembly_acc
    """)


@pytest.fixture(autouse=True)
def patch_db_path(test_db_path, monkeypatch):
    """Point backend settings + the thread-local connection at the temp DB."""
    monkeypatch.setenv("DUCKDB_PATH", test_db_path)
    import backend.config as cfg_mod
    monkeypatch.setattr(cfg_mod.settings, "duckdb_path", test_db_path)
    import backend.db as db_mod
    if hasattr(db_mod._local, "conn") and db_mod._local.conn:
        db_mod._local.conn.close()
        db_mod._local.conn = None
