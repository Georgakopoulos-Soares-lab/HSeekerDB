#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────────
# HSeekerDB REST API — curl cookbook.
# Override the base URL for a local server:
#   HSEEKERDB_API=http://127.0.0.1:8000/api/v1 bash examples/curl_examples.sh
# ─────────────────────────────────────────────────────────────────────────────
set -euo pipefail
API="${HSEEKERDB_API:-https://hdnadb.com/api/v1}"
JQ() { if command -v jq >/dev/null; then jq "$@"; else cat; fi; }

echo "── Health ──────────────────────────────────────────────"
curl -s "$API/health" | JQ .

echo "── Dataset-wide stats ──────────────────────────────────"
curl -s "$API/stats/global" | JQ .

echo "── Per-domain coverage (assemblies, sites, perfect, mean arm) ──"
curl -s "$API/stats/coverage" | JQ .

echo "── Search assemblies: top 5 Bacteria by site count ─────"
curl -s "$API/assemblies/?domain=Bacteria&limit=5" | JQ '.[] | {accession, organism_name, total_sites}'

echo "── Autocomplete: organisms matching 'coli' ─────────────"
curl -s "$API/assemblies/autocomplete?q=coli&limit=5" | JQ .

echo "── Full metadata for one assembly ──────────────────────"
curl -s "$API/assemblies/GCA_050437135.1" | JQ '{accession, organism_name, domain, total_sites, perfect_sites, bioproject}'

echo "── Taxonomic tree (top of domain→genus tree) ───────────"
curl -s "$API/assemblies/taxonomy/tree" | JQ '{name, children: [.children[]? | {name, total_sites}]}'

echo "── Sites: perfect repeats, arm ≥ 20 bp, in a mouse assembly ──"
curl -s "$API/regions/?assembly=GCA_050437135.1&is_perfect=true&min_arm=20&limit=5" \
  | JQ '.items[] | {seq_id, start, end, arm_length, mirror_identity}'

echo "── Motif search: arms containing 'GAGAGA' ──────────────"
curl -s "$API/sequences/search-motif?pattern=gagaga&mode=contains&limit=5" \
  | JQ '.items[] | {left_arm, right_arm, arm_length}'

echo "── Advanced search (POST): long perfect repeats in Eukaryota ──"
curl -s -X POST "$API/search/advanced" \
  -H "Content-Type: application/json" \
  -d '{"is_perfect":true,"min_arm_length":30,"taxonomy":[{"rank":"domain","value":"Eukaryota","negate":false}],"limit":5}' \
  | JQ '.items[] | {assembly_acc, seq_id, arm_length}'

echo "── Streaming export (POST): gzipped BED of all Archaea sites ──"
curl -s -X POST "$API/search/export?fmt=bed&gz=true" \
  -H "Content-Type: application/json" \
  -d '{"taxonomy":[{"rank":"domain","value":"Archaea","negate":false}]}' \
  -o archaea_hdna.bed.gz
echo "wrote archaea_hdna.bed.gz ($(du -h archaea_hdna.bed.gz | cut -f1))"

echo "── Triplex-scoring engines available ───────────────────"
curl -s "$API/scoring/tools" | JQ '.[] | {name, available}'
