#!/usr/bin/env python3
"""
HSeekerDB REST API — minimal Python client.

    pip install requests
    python examples/python_client.py
    # local server:
    HSEEKERDB_API=http://127.0.0.1:8000/api/v1 python examples/python_client.py

Shows: global stats, per-domain coverage, cursor pagination over site rows,
an advanced (POST) search, and a streaming gzipped export to disk.
"""
from __future__ import annotations

import os
import sys
from typing import Iterator

import requests

API = os.environ.get("HSEEKERDB_API", "https://hdnadb.com/api/v1")
TIMEOUT = 60


def get(path: str, **params) -> dict | list:
    r = requests.get(f"{API}{path}", params=params, timeout=TIMEOUT)
    r.raise_for_status()
    return r.json()


def iter_sites(assembly: str, page_size: int = 1000, **filters) -> Iterator[dict]:
    """Yield every site for an assembly using cursor (keyset) pagination."""
    cursor = None
    while True:
        page = get("/regions/", assembly=assembly, limit=page_size,
                   **({"cursor": cursor} if cursor else {}), **filters)
        for site in page["items"]:
            yield site
        cursor = page.get("next_cursor")
        if not cursor:
            break


def advanced_search(body: dict) -> dict:
    r = requests.post(f"{API}/search/advanced", json=body, timeout=TIMEOUT)
    r.raise_for_status()
    return r.json()


def export_to_file(body: dict, path: str, fmt: str = "tsv", gz: bool = True) -> None:
    """Stream a filtered export straight to disk (no full buffering)."""
    with requests.post(f"{API}/search/export", params={"fmt": fmt, "gz": gz},
                       json=body, stream=True, timeout=None) as r:
        r.raise_for_status()
        with open(path, "wb") as fh:
            for chunk in r.iter_content(chunk_size=1 << 16):
                fh.write(chunk)


def main() -> int:
    print(f"API: {API}\n")

    stats = get("/stats/global")
    print(f"Total sites      : {stats['total_sites']:,}")
    print(f"Perfect repeats  : {stats['perfect_sites']:,}")
    print(f"Assemblies       : {stats['unique_assemblies']:,}")
    print(f"Mean arm length  : {stats['arm_length_mean']} bp\n")

    print("Per-domain coverage:")
    for d in get("/stats/coverage"):
        arm = d["arm_length_mean"]
        print(f"  {d['domain']:<10} {d['assembly_count']:>7,} assemblies  "
              f"{d['total_sites']:>14,} sites  mean arm {arm} bp")
    print()

    # Pick the top assembly, count its perfect repeats via cursor pagination.
    top = get("/assemblies/", limit=1)[0]
    acc = top["accession"]
    print(f"Counting perfect repeats in {acc} ({top.get('organism_name')}) …")
    n = sum(1 for _ in iter_sites(acc, is_perfect=True))
    print(f"  → {n:,} perfect repeats\n")

    # Advanced search: long perfect repeats in Eukaryota.
    res = advanced_search({
        "is_perfect": True,
        "min_arm_length": 40,
        "taxonomy": [{"rank": "domain", "value": "Eukaryota", "negate": False}],
        "limit": 5,
    })
    print(f"Long (≥40 bp) perfect eukaryotic repeats — {res['returned']} shown:")
    for s in res["items"]:
        print(f"  {s['assembly_acc']} {s['seq_id']}:{s['start']}-{s['end']} arm={s['arm_length']}")
    print()

    # Streaming export of a small domain.
    out = "archaea_hdna.tsv.gz"
    print(f"Exporting all Archaea sites → {out} …")
    export_to_file({"taxonomy": [{"rank": "domain", "value": "Archaea", "negate": False}]},
                   out, fmt="tsv", gz=True)
    print(f"  → wrote {out} ({os.path.getsize(out):,} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
