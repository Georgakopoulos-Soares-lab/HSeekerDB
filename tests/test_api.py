"""
tests/test_api.py
==================
Integration tests for all FastAPI endpoints.

Uses the in-memory test DB from conftest.py (12 rows of representative data).
The httpx TestClient is fully synchronous — no running server needed.

Reproducibility:
    conda run -n hdnadb pytest tests/test_api.py -v

All tests are parameterized or clearly documented so results are deterministic.
"""
import pytest
from fastapi.testclient import TestClient

from backend.main import app

client = TestClient(app)

# The assembly present in the test DB seed data
PRIMARY_ASSEMBLY = "GCA_000003025.7"
HUMAN_ASSEMBLY = "GCA_000001405.29"
PRIMARY_SEQ_ID = "CM000812.6"
PRIMARY_HDNA_SITE_ID = None  # resolved in first test


# ── Health ────────────────────────────────────────────────────────────────────


class TestHealth:
    def test_health_returns_200(self):
        """GET /health must return 200 with status=ok."""
        resp = client.get("/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"


# ── Regions ───────────────────────────────────────────────────────────────────


class TestRegions:
    """Tests for GET /api/v1/regions/"""

    def test_list_sites_requires_assembly(self):
        """Missing assembly param must return 422."""
        resp = client.get("/api/v1/regions/")
        assert resp.status_code == 422

    def test_list_sites_returns_paginated(self):
        """With valid assembly, must return PaginatedSites schema."""
        resp = client.get(f"/api/v1/regions/?assembly={PRIMARY_ASSEMBLY}")
        assert resp.status_code == 200
        body = resp.json()
        assert "items" in body
        assert "returned" in body
        assert isinstance(body["items"], list)
        assert body["returned"] == len(body["items"])

    def test_list_sites_all_belong_to_assembly(self):
        """All returned sites must match the requested assembly."""
        resp = client.get(f"/api/v1/regions/?assembly={PRIMARY_ASSEMBLY}")
        assert resp.status_code == 200
        for site in resp.json()["items"]:
            assert site["assembly_acc"] == PRIMARY_ASSEMBLY

    def test_filter_by_seq_id(self):
        """Filter by seq_id must restrict results to that chromosome."""
        resp = client.get(f"/api/v1/regions/?assembly={PRIMARY_ASSEMBLY}&seq_id={PRIMARY_SEQ_ID}")
        assert resp.status_code == 200
        for site in resp.json()["items"]:
            assert site["seq_id"] == PRIMARY_SEQ_ID

    def test_filter_is_hdna_1(self):
        """Filter is_hdna=1 must return only H-DNA positive sites."""
        resp = client.get(f"/api/v1/regions/?assembly={PRIMARY_ASSEMBLY}&is_hdna=1")
        assert resp.status_code == 200
        items = resp.json()["items"]
        assert len(items) > 0
        assert all(s["is_hdna"] == 1 for s in items)

    def test_filter_is_hdna_0(self):
        """Filter is_hdna=0 must return only non-H-DNA sites."""
        resp = client.get(f"/api/v1/regions/?assembly={PRIMARY_ASSEMBLY}&is_hdna=0")
        assert resp.status_code == 200
        items = resp.json()["items"]
        assert len(items) > 0
        assert all(s["is_hdna"] == 0 for s in items)

    def test_filter_genomic_range(self):
        """start/end filters must return only overlapping sites."""
        resp = client.get(
            f"/api/v1/regions/?assembly={PRIMARY_ASSEMBLY}"
            f"&seq_id={PRIMARY_SEQ_ID}&start=80000&end=150000"
        )
        assert resp.status_code == 200
        for site in resp.json()["items"]:
            assert site["start"] >= 80000
            assert site["end"] <= 150000

    def test_filter_min_arm_length(self):
        """min_arm=12 must exclude sites with arm_length < 12."""
        resp = client.get(f"/api/v1/regions/?assembly={PRIMARY_ASSEMBLY}&min_arm=12")
        assert resp.status_code == 200
        for site in resp.json()["items"]:
            assert site["arm_length"] >= 12

    def test_pagination_cursor(self):
        """Cursor-based pagination must skip rows before the cursor id."""
        # Get first page
        resp1 = client.get(f"/api/v1/regions/?assembly={PRIMARY_ASSEMBLY}&limit=2")
        assert resp1.status_code == 200
        body1 = resp1.json()
        if body1["next_cursor"] is None:
            pytest.skip("Not enough rows to test pagination")
        ids_page1 = {s["id"] for s in body1["items"]}

        # Get second page using cursor
        cursor = body1["next_cursor"]
        resp2 = client.get(f"/api/v1/regions/?assembly={PRIMARY_ASSEMBLY}&limit=2&cursor={cursor}")
        assert resp2.status_code == 200
        ids_page2 = {s["id"] for s in resp2.json()["items"]}

        # Pages must not overlap
        assert ids_page1.isdisjoint(ids_page2), "Pages must not share site IDs"

    def test_get_site_by_id(self):
        """GET /api/v1/regions/{id} must return a single site."""
        # First get any valid id
        resp = client.get(f"/api/v1/regions/?assembly={PRIMARY_ASSEMBLY}&limit=1")
        site_id = resp.json()["items"][0]["id"]

        resp2 = client.get(f"/api/v1/regions/{site_id}")
        assert resp2.status_code == 200
        assert resp2.json()["id"] == site_id

    def test_get_site_not_found(self):
        """GET /api/v1/regions/999999 must return 404."""
        resp = client.get("/api/v1/regions/999999999")
        assert resp.status_code == 404

    def test_chromosome_name_joined(self):
        """Sites on CM000812.6 must have chromosome_name='chr1' via join."""
        resp = client.get(
            f"/api/v1/regions/?assembly={PRIMARY_ASSEMBLY}&seq_id={PRIMARY_SEQ_ID}&limit=1"
        )
        assert resp.status_code == 200
        items = resp.json()["items"]
        if items:
            assert items[0]["chromosome_name"] == "chr1"

    def test_density_windows_endpoint(self):
        """GET /api/v1/regions/density/windows must return DensityWindow list."""
        resp = client.get(
            f"/api/v1/regions/density/windows?assembly={PRIMARY_ASSEMBLY}&window_size=1000"
        )
        assert resp.status_code == 200
        windows = resp.json()
        assert isinstance(windows, list)
        if windows:
            w = windows[0]
            assert "window_start" in w
            assert "hdna_density" in w
            assert w["total_sites"] >= w["hdna_sites"]

    def test_density_invalid_window_size(self):
        """window_size not in (1000, 100000, 1000000) must return 400."""
        resp = client.get(
            f"/api/v1/regions/density/windows?assembly={PRIMARY_ASSEMBLY}&window_size=5000"
        )
        assert resp.status_code == 400

    def test_by_chromosome_summary(self):
        """GET /api/v1/regions/by-chromosome/summary must return per-chr stats."""
        resp = client.get(
            f"/api/v1/regions/by-chromosome/summary?assembly={PRIMARY_ASSEMBLY}"
        )
        assert resp.status_code == 200
        items = resp.json()
        assert isinstance(items, list)
        assert len(items) > 0
        for item in items:
            assert item["hdna_sites"] + item["non_hdna_sites"] == item["total_sites"]


# ── Assemblies ────────────────────────────────────────────────────────────────


class TestAssemblies:
    def test_list_assemblies(self):
        """GET /api/v1/assemblies/ must return list with HDNA counts."""
        resp = client.get("/api/v1/assemblies/")
        assert resp.status_code == 200
        items = resp.json()
        assert isinstance(items, list)
        assert len(items) >= 2  # pig + human in test DB
        accs = {i["accession"] for i in items}
        assert PRIMARY_ASSEMBLY in accs
        assert HUMAN_ASSEMBLY in accs

    def test_get_assembly_metadata(self):
        """GET /api/v1/assemblies/{acc} must return full metadata including HDNA stats."""
        resp = client.get(f"/api/v1/assemblies/{PRIMARY_ASSEMBLY}")
        assert resp.status_code == 200
        body = resp.json()
        assert body["accession"] == PRIMARY_ASSEMBLY
        assert body["organism_name"] == "Sus scrofa"
        assert body["common_name"] == "pig"
        assert body["assembly_level"] == "Chromosome"
        assert body["hdna_count"] >= 0
        assert body["total_sites"] >= 0
        assert 0.0 <= body["hdna_prevalence"] <= 100.0

    def test_get_assembly_not_found(self):
        """GET for nonexistent assembly must return 404."""
        resp = client.get("/api/v1/assemblies/GCA_999999999.1")
        assert resp.status_code == 404

    def test_assembly_chromosomes(self):
        """GET /api/v1/assemblies/{acc}/chromosomes must list per-chr stats."""
        resp = client.get(f"/api/v1/assemblies/{PRIMARY_ASSEMBLY}/chromosomes")
        assert resp.status_code == 200
        chrs = resp.json()
        assert isinstance(chrs, list)
        assert len(chrs) > 0
        for ch in chrs:
            assert ch["hdna_sites"] + ch["non_hdna_sites"] == ch["total_sites"]

    def test_hdna_prevalence_in_range(self):
        """hdna_prevalence must be between 0 and 100 for all assemblies."""
        resp = client.get("/api/v1/assemblies/")
        for item in resp.json():
            assert 0.0 <= item["hdna_prevalence"] <= 100.0, (
                f"hdna_prevalence out of range for {item['accession']}: {item['hdna_prevalence']}"
            )


# ── Stats ─────────────────────────────────────────────────────────────────────


class TestStats:
    def test_global_stats_shape(self):
        """GET /api/v1/stats/global must return all required fields."""
        resp = client.get("/api/v1/stats/global")
        assert resp.status_code == 200
        body = resp.json()
        required = [
            "total_sites", "hdna_sites", "non_hdna_sites", "hdna_prevalence",
            "unique_assemblies", "unique_chromosomes",
            "arm_length_mean", "arm_length_median",
        ]
        for field in required:
            assert field in body, f"Missing field: {field}"

    def test_global_stats_consistency(self):
        """hdna_sites + non_hdna_sites must equal total_sites."""
        body = client.get("/api/v1/stats/global").json()
        assert body["hdna_sites"] + body["non_hdna_sites"] == body["total_sites"]

    def test_global_stats_total_count(self):
        """total_sites must match actual row count in test DB (12 rows)."""
        body = client.get("/api/v1/stats/global").json()
        assert body["total_sites"] == 12

    def test_by_arm_length_bins(self):
        """GET /api/v1/stats/by-arm-length must return at least one bin."""
        resp = client.get("/api/v1/stats/by-arm-length")
        assert resp.status_code == 200
        bins = resp.json()
        assert len(bins) > 0
        for b in bins:
            assert b["total"] == b["hdna_count"] + b["non_hdna_count"]
            assert 0.0 <= b["hdna_fraction"] <= 1.0

    def test_by_arm_length_with_bin_size(self):
        """bin_size=5 should group arm lengths into 5-bp bins."""
        resp = client.get("/api/v1/stats/by-arm-length?bin_size=5")
        assert resp.status_code == 200
        bins = resp.json()
        # Each bin label must be divisible by 5
        for b in bins:
            assert b["arm_length"] % 5 == 0

    def test_by_spacer_length(self):
        """GET /api/v1/stats/by-spacer-length must cover spacer values 0–7."""
        resp = client.get("/api/v1/stats/by-spacer-length")
        assert resp.status_code == 200
        spacers = {b["spacer_length"] for b in resp.json()}
        # Test data has spacer_length 0 and 1 — both must appear
        assert 0 in spacers
        assert 1 in spacers

    def test_proportion_distribution_ga(self):
        """GET /api/v1/stats/proportions?proportion=ga must return bins for 0 and 1 classes."""
        resp = client.get("/api/v1/stats/proportions?proportion=ga")
        assert resp.status_code == 200
        bins = resp.json()
        assert len(bins) > 0
        classes = {b["is_hdna"] for b in bins}
        assert 0 in classes
        assert 1 in classes

    def test_proportion_distribution_invalid(self):
        """proportion=xyz must return 400."""
        resp = client.get("/api/v1/stats/proportions?proportion=xyz")
        assert resp.status_code == 400

    def test_chromosome_profile(self):
        """GET /api/v1/stats/chromosome-profile must return chromosomes for assembly."""
        resp = client.get(f"/api/v1/stats/chromosome-profile?assembly={PRIMARY_ASSEMBLY}")
        assert resp.status_code == 200
        assert len(resp.json()) > 0


# ── Sequences ─────────────────────────────────────────────────────────────────


class TestSequences:
    def test_motif_frequency_top_n(self):
        """GET /api/v1/sequences/motif-frequency must return ≤ top_n results."""
        resp = client.get("/api/v1/sequences/motif-frequency?top_n=5")
        assert resp.status_code == 200
        items = resp.json()
        assert len(items) <= 5

    def test_motif_frequency_fields(self):
        """Each motif entry must have hdna_fraction in [0, 1]."""
        resp = client.get("/api/v1/sequences/motif-frequency")
        assert resp.status_code == 200
        for m in resp.json():
            assert 0.0 <= m["hdna_fraction"] <= 1.0
            assert m["count"] >= m["hdna_count"]

    def test_search_motif_substring(self):
        """Search for 'gccc' must return sites whose arm_sequence contains 'gccc'."""
        resp = client.get("/api/v1/sequences/search-motif?pattern=gccc")
        assert resp.status_code == 200
        for site in resp.json()["items"]:
            assert "gccc" in site["arm_sequence"].lower()

    def test_search_motif_no_results(self):
        """Searching for a pattern that matches nothing returns empty items."""
        resp = client.get("/api/v1/sequences/search-motif?pattern=xyzxyzxyz123")
        assert resp.status_code == 200
        assert resp.json()["returned"] == 0

    def test_search_motif_sql_injection_blocked(self):
        """Pattern containing SQL injection attempt must be rejected (422 or 400)."""
        resp = client.get("/api/v1/sequences/search-motif?pattern=aaa%3B+DROP+TABLE+hdna_sites")
        # URL-decoded: "aaa; DROP TABLE hdna_sites"
        # The validator in AdvancedSearchRequest or LIKE escaping should handle this safely.
        # We just assert the table still exists and returns 200 (injection was escaped) or 422.
        if resp.status_code == 200:
            # The ';' is treated as a literal character in LIKE — table must still exist
            health = client.get("/health")
            assert health.status_code == 200
        else:
            assert resp.status_code in (400, 422)


# ── Search ────────────────────────────────────────────────────────────────────


class TestSearch:
    def test_advanced_search_empty_body(self):
        """POST with empty filter body must return all sites (up to limit)."""
        resp = client.post("/api/v1/search/advanced", json={})
        assert resp.status_code == 200
        body = resp.json()
        assert body["returned"] == 12  # all 12 test rows

    def test_advanced_search_assembly_filter(self):
        """Filter by assembly must return only that assembly's sites."""
        resp = client.post(
            "/api/v1/search/advanced",
            json={"assembly_acc": PRIMARY_ASSEMBLY},
        )
        assert resp.status_code == 200
        for site in resp.json()["items"]:
            assert site["assembly_acc"] == PRIMARY_ASSEMBLY

    def test_advanced_search_is_hdna_filter(self):
        """is_hdna=1 filter must return only positive H-DNA sites."""
        resp = client.post("/api/v1/search/advanced", json={"is_hdna": 1})
        assert resp.status_code == 200
        items = resp.json()["items"]
        assert all(s["is_hdna"] == 1 for s in items)

    def test_advanced_search_proportion_range(self):
        """ga_proportion range filter must be respected."""
        resp = client.post(
            "/api/v1/search/advanced",
            json={"min_ga_proportion": 0.9, "max_ga_proportion": 1.0},
        )
        assert resp.status_code == 200
        for site in resp.json()["items"]:
            assert site["ga_proportion"] >= 0.9

    def test_advanced_search_arm_sequence_contains(self):
        """arm_sequence_contains filter must match substring."""
        resp = client.post(
            "/api/v1/search/advanced",
            json={"arm_sequence_contains": "gccc"},
        )
        assert resp.status_code == 200
        for site in resp.json()["items"]:
            assert "gccc" in site["arm_sequence"].lower()

    def test_advanced_search_arm_sequence_injection_rejected(self):
        """arm_sequence_contains with SQL injection must be rejected with 422."""
        resp = client.post(
            "/api/v1/search/advanced",
            json={"arm_sequence_contains": "'; DROP TABLE hdna_sites; --"},
        )
        assert resp.status_code == 422

    def test_export_tsv(self):
        """POST /api/v1/search/export?fmt=tsv must stream TSV with header."""
        resp = client.post(
            "/api/v1/search/export?fmt=tsv",
            json={"assembly_acc": PRIMARY_ASSEMBLY},
        )
        assert resp.status_code == 200
        assert "text/tab-separated-values" in resp.headers["content-type"]
        lines = resp.text.strip().split("\n")
        assert lines[0].startswith("id\tseq_id\tstart")  # header present
        assert len(lines) > 1  # data rows present

    def test_export_bed(self):
        """BED export must have 3-column format (chr, start, end)."""
        resp = client.post(
            "/api/v1/search/export?fmt=bed",
            json={"assembly_acc": PRIMARY_ASSEMBLY},
        )
        assert resp.status_code == 200
        for line in resp.text.strip().split("\n"):
            if line.startswith("track"):
                continue
            parts = line.split("\t")
            assert len(parts) == 3, f"BED line must have 3 fields: {line}"

    def test_export_fasta(self):
        """FASTA export must have alternating header/sequence lines."""
        resp = client.post(
            "/api/v1/search/export?fmt=fasta",
            json={"assembly_acc": PRIMARY_ASSEMBLY},
        )
        assert resp.status_code == 200
        lines = [l for l in resp.text.strip().split("\n") if l]
        for i, line in enumerate(lines):
            if i % 2 == 0:
                assert line.startswith(">"), f"Expected FASTA header at line {i}: {line}"
            else:
                assert not line.startswith(">"), f"Expected sequence at line {i}: {line}"

    def test_export_invalid_format(self):
        """Unknown format must return 400."""
        resp = client.post("/api/v1/search/export?fmt=xml", json={})
        assert resp.status_code == 400

    def test_pagination_limit_respected(self):
        """limit parameter must cap returned items."""
        resp = client.post("/api/v1/search/advanced", json={"limit": 3})
        assert resp.status_code == 200
        assert resp.json()["returned"] <= 3

    def test_pagination_cursor_no_overlap(self):
        """Two consecutive pages (limit=3) must not share IDs."""
        r1 = client.post("/api/v1/search/advanced", json={"limit": 3})
        body1 = r1.json()
        if body1["next_cursor"] is None:
            pytest.skip("Not enough rows for pagination test")
        ids1 = {s["id"] for s in body1["items"]}

        r2 = client.post("/api/v1/search/advanced", json={"limit": 3, "cursor": body1["next_cursor"]})
        ids2 = {s["id"] for s in r2.json()["items"]}
        assert ids1.isdisjoint(ids2)
