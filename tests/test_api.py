"""
tests/test_api.py
==================
Integration tests for all FastAPI endpoints, against the current
(June 2026 migration) schema: every site is a mirror repeat described by
`is_perfect` + `mirror_identity`, arms are `left_arm`/`right_arm`, and
composition is `ga_pct`/`ct_pct`. There is no `is_hdna`/`arm_sequence`.

Seed data (tests/conftest.py): 12 rows · pig (8) + human (4) · 6 perfect.

    conda run -n hdnadb pytest tests/test_api.py -v
"""
import pytest
from fastapi.testclient import TestClient

from backend.main import app

client = TestClient(app)

PRIMARY_ASSEMBLY = "GCA_000003025.7"      # pig — 8 sites
HUMAN_ASSEMBLY = "GCA_000001405.29"       # human — 4 sites
PRIMARY_SEQ_ID = "CM000812.6"             # 6 sites


# ── Health ────────────────────────────────────────────────────────────────────
class TestHealth:
    def test_health_returns_200(self):
        resp = client.get("/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"


# ── Regions ─────────────────────────────────────────────────────────────────────
class TestRegions:
    def test_list_sites_requires_assembly(self):
        assert client.get("/api/v1/regions/").status_code == 422

    def test_list_sites_returns_paginated(self):
        resp = client.get(f"/api/v1/regions/?assembly={PRIMARY_ASSEMBLY}")
        assert resp.status_code == 200
        body = resp.json()
        assert set(["items", "returned", "next_cursor"]).issubset(body)
        assert body["returned"] == len(body["items"]) == 8

    def test_list_sites_all_belong_to_assembly(self):
        resp = client.get(f"/api/v1/regions/?assembly={PRIMARY_ASSEMBLY}")
        for site in resp.json()["items"]:
            assert site["assembly_acc"] == PRIMARY_ASSEMBLY

    def test_site_shape_new_schema(self):
        site = client.get(f"/api/v1/regions/?assembly={PRIMARY_ASSEMBLY}&limit=1").json()["items"][0]
        for f in ("left_arm", "right_arm", "arm_length", "spacer_length",
                  "full_sequence", "total_length", "ga_pct", "ct_pct",
                  "mirror_identity", "is_perfect"):
            assert f in site
        assert "is_hdna" not in site and "arm_sequence" not in site

    def test_filter_by_seq_id(self):
        resp = client.get(f"/api/v1/regions/?assembly={PRIMARY_ASSEMBLY}&seq_id={PRIMARY_SEQ_ID}")
        items = resp.json()["items"]
        assert len(items) == 6
        assert all(s["seq_id"] == PRIMARY_SEQ_ID for s in items)

    def test_filter_is_perfect_true(self):
        resp = client.get(f"/api/v1/regions/?assembly={PRIMARY_ASSEMBLY}&is_perfect=true")
        items = resp.json()["items"]
        assert len(items) == 4
        assert all(s["is_perfect"] is True for s in items)

    def test_filter_is_perfect_false(self):
        items = client.get(f"/api/v1/regions/?assembly={PRIMARY_ASSEMBLY}&is_perfect=false").json()["items"]
        assert len(items) == 4
        assert all(s["is_perfect"] is False for s in items)

    def test_filter_genomic_range(self):
        resp = client.get(
            f"/api/v1/regions/?assembly={PRIMARY_ASSEMBLY}"
            f"&seq_id={PRIMARY_SEQ_ID}&start=80000&end=150000"
        )
        for site in resp.json()["items"]:
            assert site["start"] >= 80000 and site["end"] <= 150000

    def test_filter_min_arm_length(self):
        resp = client.get(f"/api/v1/regions/?assembly={PRIMARY_ASSEMBLY}&min_arm=12")
        items = resp.json()["items"]
        assert len(items) > 0
        assert all(s["arm_length"] >= 12 for s in items)

    def test_filter_min_ga(self):
        resp = client.get(f"/api/v1/regions/?assembly={PRIMARY_ASSEMBLY}&min_ga=90")
        for s in resp.json()["items"]:
            assert s["ga_pct"] >= 90.0

    def test_filter_min_identity(self):
        resp = client.get(f"/api/v1/regions/?assembly={PRIMARY_ASSEMBLY}&min_identity=100")
        for s in resp.json()["items"]:
            assert s["mirror_identity"] >= 100.0

    def test_pagination_cursor(self):
        b1 = client.get(f"/api/v1/regions/?assembly={PRIMARY_ASSEMBLY}&limit=2").json()
        if b1["next_cursor"] is None:
            pytest.skip("not enough rows")
        ids1 = {s["id"] for s in b1["items"]}
        b2 = client.get(
            f"/api/v1/regions/?assembly={PRIMARY_ASSEMBLY}&limit=2&cursor={b1['next_cursor']}"
        ).json()
        ids2 = {s["id"] for s in b2["items"]}
        assert ids1.isdisjoint(ids2)

    def test_get_site_by_id(self):
        sid = client.get(f"/api/v1/regions/?assembly={PRIMARY_ASSEMBLY}&limit=1").json()["items"][0]["id"]
        resp = client.get(f"/api/v1/regions/{sid}")
        assert resp.status_code == 200 and resp.json()["id"] == sid

    def test_get_site_not_found(self):
        assert client.get("/api/v1/regions/999999999").status_code == 404

    def test_density_windows_empty(self):
        # No density-window table in the current dataset → endpoint returns [].
        resp = client.get(f"/api/v1/regions/density/windows?assembly={PRIMARY_ASSEMBLY}&window_size=1000")
        assert resp.status_code == 200 and resp.json() == []

    def test_by_chromosome_summary(self):
        resp = client.get(f"/api/v1/regions/by-chromosome/summary?assembly={PRIMARY_ASSEMBLY}")
        assert resp.status_code == 200
        items = resp.json()
        assert len(items) == 2  # CM000812.6 + CM000813.6
        for item in items:
            assert item["perfect_sites"] <= item["total_sites"]
        assert sum(i["total_sites"] for i in items) == 8


# ── Assemblies ────────────────────────────────────────────────────────────────
class TestAssemblies:
    def test_list_assemblies(self):
        items = client.get("/api/v1/assemblies/").json()
        assert isinstance(items, list) and len(items) >= 2
        accs = {i["accession"] for i in items}
        assert PRIMARY_ASSEMBLY in accs and HUMAN_ASSEMBLY in accs
        for i in items:
            assert "total_sites" in i and "perfect_sites" in i
            assert i["perfect_sites"] <= i["total_sites"]

    def test_get_assembly_metadata(self):
        body = client.get(f"/api/v1/assemblies/{PRIMARY_ASSEMBLY}").json()
        assert body["accession"] == PRIMARY_ASSEMBLY
        assert body["organism_name"] == "Sus scrofa"
        assert body["common_name"] == "pig"
        assert body["assembly_level"] == "Chromosome"
        assert body["total_sites"] == 8
        assert body["perfect_sites"] == 4
        assert body["unique_chromosomes"] == 2

    def test_get_assembly_not_found(self):
        assert client.get("/api/v1/assemblies/GCA_999999999.1").status_code == 404

    def test_assembly_chromosomes(self):
        chrs = client.get(f"/api/v1/assemblies/{PRIMARY_ASSEMBLY}/chromosomes").json()
        assert len(chrs) == 2
        for ch in chrs:
            assert ch["perfect_sites"] <= ch["total_sites"]

    def test_list_projects_taxonomy(self):
        items = {i["accession"]: i for i in client.get("/api/v1/assemblies/").json()}
        pig = items[PRIMARY_ASSEMBLY]
        assert pig["domain"] == "Eukaryota" and pig["class"] == "Mammalia"
        assert pig["order"] == "Artiodactyla" and pig["genus"] == "Sus"

    def test_metadata_has_lineage(self):
        body = client.get(f"/api/v1/assemblies/{HUMAN_ASSEMBLY}").json()
        assert body["domain"] == "Eukaryota" and body["order"] == "Primates"
        assert body["species"] == "Homo sapiens"


class TestTaxonomy:
    def test_filter_by_genus(self):
        items = client.get("/api/v1/assemblies/?genus=Sus").json()
        assert len(items) == 1 and items[0]["accession"] == PRIMARY_ASSEMBLY

    def test_filter_by_order_excludes(self):
        items = client.get("/api/v1/assemblies/?order=Primates").json()
        assert all(i["accession"] == HUMAN_ASSEMBLY for i in items)
        assert PRIMARY_ASSEMBLY not in {i["accession"] for i in items}

    def test_values_distinct_scoped(self):
        # All classes under Eukaryota → Mammalia present.
        vals = client.get("/api/v1/assemblies/taxonomy/values?rank=class&domain=Eukaryota").json()
        assert "Mammalia" in vals

    def test_values_invalid_rank(self):
        assert client.get("/api/v1/assemblies/taxonomy/values?rank=nope").status_code == 400

    def test_summary_by_order(self):
        rows = client.get("/api/v1/assemblies/taxonomy/summary?rank=order").json()
        orders = {r["taxon"]: r for r in rows}
        assert "Primates" in orders and "Artiodactyla" in orders
        for r in rows:
            assert r["assembly_count"] >= 1
            assert r["perfect_sites"] <= r["total_sites"]

    def test_summary_scoped_filter(self):
        rows = client.get("/api/v1/assemblies/taxonomy/summary?rank=genus&order=Primates").json()
        assert {r["taxon"] for r in rows} == {"Homo"}

    def test_hierarchy_domain_phylum(self):
        rows = client.get("/api/v1/assemblies/taxonomy/hierarchy?parent=domain&child=phylum").json()
        pairs = {(r["parent"], r["child"]) for r in rows}
        assert ("Eukaryota", "Chordata") in pairs
        for r in rows:
            assert r["perfect_sites"] <= r["total_sites"] and r["assembly_count"] >= 1

    def test_hierarchy_bad_order(self):
        # child must be a lower rank than parent
        resp = client.get("/api/v1/assemblies/taxonomy/hierarchy?parent=phylum&child=domain")
        assert resp.status_code == 400

    def test_taxonomy_tree(self):
        tree = client.get("/api/v1/assemblies/taxonomy/tree?rebuild=1").json()
        assert tree["name"] == "Life" and tree["rank"] == "root"
        assert tree["total_sites"] >= tree["perfect_sites"]
        domains = {c["name"] for c in tree.get("children", [])}
        assert "Eukaryota" in domains
        # drill: Eukaryota → Chordata → … nested
        euk = next(c for c in tree["children"] if c["name"] == "Eukaryota")
        phyla = {c["name"] for c in euk.get("children", [])}
        assert "Chordata" in phyla


# ── Stats ─────────────────────────────────────────────────────────────────────
class TestStats:
    def test_global_stats_shape(self):
        body = client.get("/api/v1/stats/global").json()
        for field in ("total_sites", "perfect_sites", "unique_assemblies",
                      "unique_chromosomes", "arm_length_mean", "arm_length_median",
                      "spacer_length_mean", "total_length_mean", "mirror_identity_mean"):
            assert field in body
        assert "is_hdna" not in body and "hdna_sites" not in body

    def test_global_stats_counts(self):
        body = client.get("/api/v1/stats/global").json()
        assert body["total_sites"] == 12
        assert body["perfect_sites"] == 6
        assert body["unique_assemblies"] == 2
        assert body["unique_chromosomes"] == 3

    def test_by_arm_length_bins(self):
        bins = client.get("/api/v1/stats/by-arm-length").json()
        assert len(bins) > 0
        for b in bins:
            assert b["perfect_count"] <= b["total"]
        assert sum(b["total"] for b in bins) == 12

    def test_by_arm_length_bin_size(self):
        bins = client.get("/api/v1/stats/by-arm-length?bin_size=5").json()
        for b in bins:
            assert b["arm_length"] % 5 == 0

    def test_by_spacer_length(self):
        spacers = {b["spacer_length"] for b in client.get("/api/v1/stats/by-spacer-length").json()}
        assert 0 in spacers and 1 in spacers

    def test_proportions_ga(self):
        bins = client.get("/api/v1/stats/proportions?proportion=ga").json()
        assert len(bins) > 0
        for b in bins:
            assert b["proportion_type"] == "ga"
            assert "bin_label" in b and "count" in b

    def test_proportions_ct(self):
        bins = client.get("/api/v1/stats/proportions?proportion=ct").json()
        assert all(b["proportion_type"] == "ct" for b in bins)

    def test_proportions_invalid(self):
        assert client.get("/api/v1/stats/proportions?proportion=xyz").status_code == 400

    def test_by_assembly_level(self):
        rows = client.get("/api/v1/stats/by-assembly-level").json()
        assert isinstance(rows, list) and len(rows) > 0
        for r in rows:
            assert {"assembly_level", "assembly_count", "total_sites",
                    "perfect_sites", "perfect_pct"}.issubset(r)
        assert sum(r["total_sites"] for r in rows) == 12

    def test_chromosome_profile(self):
        rows = client.get(f"/api/v1/stats/chromosome-profile?assembly={PRIMARY_ASSEMBLY}").json()
        assert len(rows) == 2

    def test_enrichment_progress(self):
        body = client.get("/api/v1/stats/enrichment-progress").json()
        assert {"total", "enriched", "pct"}.issubset(body)
        assert body["total"] == 2


# ── Sequences ─────────────────────────────────────────────────────────────────
class TestSequences:
    def test_motif_frequency_top_n(self):
        items = client.get("/api/v1/sequences/motif-frequency?top_n=5").json()
        assert len(items) <= 5

    def test_motif_frequency_fields(self):
        for m in client.get("/api/v1/sequences/motif-frequency").json():
            assert {"arm_sequence", "count", "perfect_count",
                    "avg_ga_pct", "avg_ct_pct"}.issubset(m)
            assert m["perfect_count"] <= m["count"]

    def test_search_motif_left_arm(self):
        resp = client.get("/api/v1/sequences/search-motif?left_arm=gccc&left_arm_mode=contains")
        assert resp.status_code == 200
        items = resp.json()["items"]
        assert len(items) > 0
        for s in items:
            assert "gccc" in s["left_arm"].lower()

    def test_search_motif_legacy_pattern(self):
        resp = client.get("/api/v1/sequences/search-motif?pattern=gccc")
        assert resp.status_code == 200
        for s in resp.json()["items"]:
            assert "gccc" in (s["left_arm"] + s["right_arm"]).lower()

    def test_search_motif_no_results(self):
        resp = client.get("/api/v1/sequences/search-motif?pattern=xyzxyzxyz123")
        assert resp.status_code == 200 and resp.json()["returned"] == 0

    def test_search_motif_requires_a_filter(self):
        # No field supplied → 400 (the endpoint requires ≥1 filter).
        assert client.get("/api/v1/sequences/search-motif").status_code in (400, 422)


# ── Search ────────────────────────────────────────────────────────────────────
class TestSearch:
    def test_advanced_search_empty_body_rejected(self):
        # advanced_search requires ≥1 filter — an empty body is a 400.
        assert client.post("/api/v1/search/advanced", json={}).status_code == 400

    def test_advanced_search_matches_all(self):
        # A permissive filter (arm ≥ 1) matches every seed row.
        body = client.post("/api/v1/search/advanced", json={"min_arm_length": 1}).json()
        assert body["returned"] == 12

    def test_advanced_search_assembly_filter(self):
        resp = client.post("/api/v1/search/advanced", json={"assembly_acc": PRIMARY_ASSEMBLY})
        items = resp.json()["items"]
        assert len(items) == 8
        assert all(s["assembly_acc"] == PRIMARY_ASSEMBLY for s in items)

    def test_advanced_search_is_perfect(self):
        items = client.post("/api/v1/search/advanced", json={"is_perfect": True}).json()["items"]
        assert len(items) == 6
        assert all(s["is_perfect"] is True for s in items)

    def test_advanced_search_ga_pct_range(self):
        resp = client.post("/api/v1/search/advanced",
                           json={"min_ga_pct": 90.0, "max_ga_pct": 100.0})
        for s in resp.json()["items"]:
            assert 90.0 <= s["ga_pct"] <= 100.0

    def test_advanced_search_arm_contains(self):
        resp = client.post("/api/v1/search/advanced", json={"arm_contains": "gccc"})
        assert resp.status_code == 200
        for s in resp.json()["items"]:
            assert "gccc" in (s["left_arm"] + s["right_arm"]).lower()

    def test_advanced_search_total_length_range(self):
        resp = client.post("/api/v1/search/advanced", json={"min_total_length": 1, "max_total_length": 1000})
        assert resp.json()["returned"] == 12

    def test_advanced_search_sequence_contains(self):
        resp = client.post("/api/v1/search/advanced", json={"sequence_contains": "gccc"})
        assert resp.status_code == 200
        items = resp.json()["items"]
        assert len(items) > 0
        for s in items:
            assert "gccc" in (s["full_sequence"] or "").lower()

    def test_advanced_search_spacer_contains_not(self):
        # Exclude sites whose spacer contains 'g' (row 5 'gga', row 6 'g', row 8 'g').
        resp = client.post("/api/v1/search/advanced",
                           json={"min_arm_length": 1, "spacer_contains": "g", "spacer_contains_not": True})
        for s in resp.json()["items"]:
            assert "g" not in (s["spacer_sequence"] or "").lower()

    def test_advanced_search_taxonomy_include(self):
        resp = client.post("/api/v1/search/advanced",
                           json={"taxonomy": [{"rank": "genus", "value": "Sus", "negate": False}]})
        items = resp.json()["items"]
        assert len(items) == 8
        assert all(s["assembly_acc"] == PRIMARY_ASSEMBLY for s in items)

    def test_advanced_search_taxonomy_exclude(self):
        # Exclude order=Primates (human) → only the pig's 8 sites remain.
        resp = client.post("/api/v1/search/advanced",
                           json={"taxonomy": [{"rank": "order", "value": "Primates", "negate": True}]})
        accs = {s["assembly_acc"] for s in resp.json()["items"]}
        assert HUMAN_ASSEMBLY not in accs and PRIMARY_ASSEMBLY in accs

    def test_advanced_search_taxonomy_bad_rank(self):
        resp = client.post("/api/v1/search/advanced",
                           json={"taxonomy": [{"rank": "nope", "value": "x", "negate": False}]})
        assert resp.status_code == 422

    def test_advanced_search_arm_contains_injection_rejected(self):
        resp = client.post("/api/v1/search/advanced",
                           json={"arm_contains": "'; DROP TABLE hdna_sites; --"})
        assert resp.status_code == 422

    def test_export_tsv(self):
        resp = client.post("/api/v1/search/export?fmt=tsv", json={"assembly_acc": PRIMARY_ASSEMBLY})
        assert resp.status_code == 200
        assert "text/tab-separated-values" in resp.headers["content-type"]
        lines = resp.text.strip().split("\n")
        assert lines[0].startswith("id\tassembly_acc\tseq_id\tstart\tend\tleft_arm")
        assert len(lines) == 9  # header + 8 pig rows

    def test_export_bed(self):
        resp = client.post("/api/v1/search/export?fmt=bed", json={"assembly_acc": PRIMARY_ASSEMBLY})
        assert resp.status_code == 200
        for line in resp.text.strip().split("\n"):
            if not line or line.startswith("track"):
                continue
            assert len(line.split("\t")) == 3

    def test_export_fasta(self):
        resp = client.post("/api/v1/search/export?fmt=fasta", json={"assembly_acc": PRIMARY_ASSEMBLY})
        assert resp.status_code == 200
        lines = [l for l in resp.text.strip().split("\n") if l]
        for i, line in enumerate(lines):
            if i % 2 == 0:
                assert line.startswith(">")
            else:
                assert not line.startswith(">")

    def test_export_invalid_format(self):
        assert client.post("/api/v1/search/export?fmt=xml", json={}).status_code == 400

    def test_pagination_limit(self):
        body = client.post("/api/v1/search/advanced", json={"min_arm_length": 1, "limit": 3}).json()
        assert body["returned"] <= 3

    def test_pagination_cursor_no_overlap(self):
        b1 = client.post("/api/v1/search/advanced", json={"min_arm_length": 1, "limit": 3}).json()
        if b1["next_cursor"] is None:
            pytest.skip("not enough rows")
        ids1 = {s["id"] for s in b1["items"]}
        b2 = client.post("/api/v1/search/advanced",
                         json={"min_arm_length": 1, "limit": 3, "cursor": b1["next_cursor"]}).json()
        assert ids1.isdisjoint({s["id"] for s in b2["items"]})


# ── Scoring (annotation) ────────────────────────────────────────────────────────
def _sample_sequences(n: int = 6) -> list[dict]:
    items = client.get(f"/api/v1/regions/?assembly={PRIMARY_ASSEMBLY}&limit={n}").json()["items"]
    return [{
        "id": s["id"], "left_arm": s["left_arm"], "right_arm": s["right_arm"],
        "spacer": s["spacer_sequence"], "arm_length": s["arm_length"],
        "full_sequence": s["full_sequence"],
    } for s in items]


class TestScoring:
    def test_tools_listed(self):
        tools = client.get("/api/v1/scoring/tools").json()
        names = {t["name"] for t in tools}
        assert {"hseeker", "triplexator", "triplex"} <= names
        for t in tools:
            assert {"label", "available", "param_specs", "result_fields"}.issubset(t)

    def test_hseeker_available(self):
        tools = {t["name"]: t for t in client.get("/api/v1/scoring/tools").json()}
        assert tools["hseeker"]["available"] is True

    def test_annotate_hseeker(self):
        seqs = _sample_sequences()
        resp = client.post("/api/v1/scoring/annotate",
                           json={"tool": "hseeker", "params": {}, "sequences": seqs})
        assert resp.status_code == 200
        body = resp.json()
        assert body["requested"] == len(seqs)
        assert body["scored"] > 0
        keys = {f["key"] for f in body["result_fields"]}
        assert {"total_score", "stacking_score", "pairing_score", "triplex_favourable"} <= keys
        for fields in body["results"].values():
            assert isinstance(fields["total_score"], (int, float))

    def test_annotate_unknown_tool(self):
        resp = client.post("/api/v1/scoring/annotate",
                           json={"tool": "nope", "params": {}, "sequences": _sample_sequences(1)})
        assert resp.status_code == 404

    def test_annotate_empty_sequences(self):
        resp = client.post("/api/v1/scoring/annotate",
                           json={"tool": "hseeker", "params": {}, "sequences": []})
        assert resp.status_code == 400

    @pytest.mark.parametrize("tool", ["triplexator", "triplex"])
    def test_annotate_heavy_tool(self, tool):
        """Subprocess engines: when the runtime is present they score; otherwise 503."""
        tools = {t["name"]: t for t in client.get("/api/v1/scoring/tools").json()}
        seqs = _sample_sequences(4)
        resp = client.post("/api/v1/scoring/annotate",
                           json={"tool": tool, "params": {}, "sequences": seqs})
        if tools[tool]["available"]:
            assert resp.status_code == 200
            body = resp.json()
            assert body["requested"] == 4
            keys = {f["key"] for f in body["result_fields"]}
            assert len(keys) > 0
        else:
            assert resp.status_code == 503
