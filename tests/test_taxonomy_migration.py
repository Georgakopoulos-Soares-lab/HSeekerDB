"""
tests/test_taxonomy_migration.py
================================
Verifies pipeline/migrations/add_assembly_taxonomy.py against a synthetic mini
taxdump + mini DuckDB — no 400 MB download, no real DB touched.

Covers: tax_id lineage resolution, organism_name fallback, unresolved → NULL,
idempotent column add + re-run, and accession-only insertion for assemblies
missing from assembly_metadata.
"""
import duckdb
import pytest

from pipeline.migrations.add_assembly_taxonomy import (
    parse_nodes, parse_names, lineage_ranks, resolve_tax_id,
    run_migration, COLUMN_NAMES,
)

# (tax_id, parent, rank) — two lineages: Bacteria→E.coli and Eukaryota→Sus scrofa.
_NODES = [
    (1, 1, "no rank"),
    (2, 1, "superkingdom"),        # Bacteria  (maps to `domain`)
    (1224, 2, "phylum"),           # Proteobacteria
    (1236, 1224, "class"),         # Gammaproteobacteria
    (91347, 1236, "order"),        # Enterobacterales
    (543, 91347, "family"),        # Enterobacteriaceae
    (561, 543, "genus"),           # Escherichia
    (562, 561, "species"),         # Escherichia coli
    (2759, 1, "superkingdom"),     # Eukaryota
    (33208, 2759, "kingdom"),      # Metazoa
    (7711, 33208, "phylum"),       # Chordata
    (40674, 7711, "class"),        # Mammalia
    (91561, 40674, "order"),       # Artiodactyla
    (9821, 91561, "family"),       # Suidae
    (9822, 9821, "genus"),         # Sus
    (9823, 9822, "species"),       # Sus scrofa
]
_NAMES = {
    1: "root", 2: "Bacteria", 1224: "Proteobacteria", 1236: "Gammaproteobacteria",
    91347: "Enterobacterales", 543: "Enterobacteriaceae", 561: "Escherichia",
    562: "Escherichia coli", 2759: "Eukaryota", 33208: "Metazoa", 7711: "Chordata",
    40674: "Mammalia", 91561: "Artiodactyla", 9821: "Suidae", 9822: "Sus",
    9823: "Sus scrofa",
}


def _write_taxdump(d):
    """Write minimal NCBI-format nodes.dmp + names.dmp into directory d."""
    d.mkdir(parents=True, exist_ok=True)
    nodes = d / "nodes.dmp"
    names = d / "names.dmp"
    with open(nodes, "w") as fh:
        for tid, parent, rank in _NODES:
            fh.write(f"{tid}\t|\t{parent}\t|\t{rank}\t|\t-\t|\n")
    with open(names, "w") as fh:
        for tid, name in _NAMES.items():
            fh.write(f"{tid}\t|\t{name}\t|\t\t|\tscientific name\t|\n")
    return str(d)


def _make_db(path):
    conn = duckdb.connect(str(path))
    conn.execute("""
        CREATE TABLE assembly_metadata (
            accession VARCHAR PRIMARY KEY,
            tax_id INTEGER,
            organism_name VARCHAR
        )
    """)
    conn.execute("CREATE TABLE assemblies (accession VARCHAR PRIMARY KEY)")
    conn.executemany("INSERT INTO assembly_metadata VALUES (?,?,?)", [
        ("ACC1", 562, "Escherichia coli"),            # via tax_id
        ("ACC2", None, "Sus scrofa"),                 # via name fallback
        ("ACC3", None, "Nonexistent organism xyz"),   # unresolved
        ("ACC4", 9823, "Sus scrofa isolate Duroc"),   # via tax_id (strain in name)
    ])
    conn.executemany("INSERT INTO assemblies VALUES (?)",
                     [("ACC1",), ("ACC2",), ("ACC3",), ("ACC4",), ("ACC5",)])  # ACC5 missing from metadata
    conn.close()


@pytest.fixture()
def taxdump_dir(tmp_path):
    return _write_taxdump(tmp_path / "taxdump")


@pytest.fixture()
def db_path(tmp_path):
    p = tmp_path / "mini.duckdb"
    _make_db(p)
    return str(p)


# ── unit: parsing + lineage ──────────────────────────────────────────────────
def test_parse_and_lineage(taxdump_dir):
    parent, rank = parse_nodes(f"{taxdump_dir}/nodes.dmp")
    sci, name2tax = parse_names(f"{taxdump_dir}/names.dmp")
    assert rank[562] == "species" and parent[562] == 561
    assert name2tax["escherichia coli"] == 562

    lin = lineage_ranks(562, parent, rank, sci)
    assert lin["domain"] == "Bacteria"
    assert lin["kingdom"] is None          # prokaryotes have no kingdom node
    assert lin["phylum"] == "Proteobacteria"
    assert lin["class"] == "Gammaproteobacteria"
    assert lin["order"] == "Enterobacterales"
    assert lin["family"] == "Enterobacteriaceae"
    assert lin["genus"] == "Escherichia"
    assert lin["species"] == "Escherichia coli"

    pig = lineage_ranks(9823, parent, rank, sci)
    assert pig["domain"] == "Eukaryota" and pig["kingdom"] == "Metazoa"
    assert pig["class"] == "Mammalia" and pig["genus"] == "Sus"
    assert pig["species"] == "Sus scrofa"


def test_resolve_name_fallback(taxdump_dir):
    _, name2tax = parse_names(f"{taxdump_dir}/names.dmp")
    assert resolve_tax_id(562, None, name2tax) == (562, "taxid")
    assert resolve_tax_id(None, "Sus scrofa", name2tax) == (9823, "name")
    # strain suffix → trims to binomial
    assert resolve_tax_id(None, "Sus scrofa isolate Duroc", name2tax) == (9823, "name")
    assert resolve_tax_id(None, "Nonexistent organism xyz", name2tax) == (None, "none")


# ── integration: apply migration to mini DB ───────────────────────────────────
def test_dry_run_writes_nothing(db_path, taxdump_dir):
    rep = run_migration(db_path, taxdump_dir, apply=False)
    assert rep.total == 4
    conn = duckdb.connect(db_path, read_only=True)
    cols = {r[1] for r in conn.execute("PRAGMA table_info('assembly_metadata')").fetchall()}
    conn.close()
    # Dry run must not add columns or rows.
    assert "domain" not in cols


def test_apply_populates_all_ranks(db_path, taxdump_dir):
    rep = run_migration(db_path, taxdump_dir, apply=True)

    # ACC5 inserted (was only in `assemblies`), so total grows 4 → 5.
    assert rep.inserted_missing == 1
    assert rep.total == 5
    assert rep.via_taxid == 2          # ACC1, ACC4
    assert rep.via_name == 1           # ACC2
    assert rep.unresolved == 2         # ACC3, ACC5

    conn = duckdb.connect(db_path, read_only=True)
    cols = {r[1] for r in conn.execute("PRAGMA table_info('assembly_metadata')").fetchall()}
    assert set(COLUMN_NAMES) <= cols

    def row(acc):
        sel = ", ".join(f'"{c}"' if c in ("order", "class") else c for c in COLUMN_NAMES)
        return conn.execute(
            f"SELECT {sel} FROM assembly_metadata WHERE accession=?", [acc]
        ).fetchone()

    d = dict(zip(COLUMN_NAMES, row("ACC1")))
    assert d["domain"] == "Bacteria" and d["kingdom"] is None
    assert d["species"] == "Escherichia coli" and d["genus"] == "Escherichia"

    d = dict(zip(COLUMN_NAMES, row("ACC2")))
    assert d["domain"] == "Eukaryota" and d["kingdom"] == "Metazoa"
    assert d["species"] == "Sus scrofa"

    d = dict(zip(COLUMN_NAMES, row("ACC3")))
    assert all(v is None for v in d.values())     # unresolved → all NULL

    d = dict(zip(COLUMN_NAMES, row("ACC4")))
    assert d["family"] == "Suidae" and d["class"] == "Mammalia"

    d = dict(zip(COLUMN_NAMES, row("ACC5")))
    assert all(v is None for v in d.values())     # inserted, no metadata → NULL
    conn.close()


def test_idempotent_rerun(db_path, taxdump_dir):
    run_migration(db_path, taxdump_dir, apply=True)
    rep2 = run_migration(db_path, taxdump_dir, apply=True)   # second run
    assert rep2.inserted_missing == 0                        # ACC5 already present
    assert rep2.total == 5
    conn = duckdb.connect(db_path, read_only=True)
    n = conn.execute("SELECT COUNT(*) FROM assembly_metadata").fetchone()[0]
    sp = conn.execute("SELECT species FROM assembly_metadata WHERE accession='ACC1'").fetchone()[0]
    conn.close()
    assert n == 5 and sp == "Escherichia coli"
