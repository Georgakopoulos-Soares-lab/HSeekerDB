# HSeekerDB API examples

Runnable examples for the HSeekerDB REST API.

- **Base URL:** `https://hdnadb.com/api/v1` (or `http://127.0.0.1:8000/api/v1` for a local server)
- **Interactive docs:** [`/docs`](https://hdnadb.com/docs) (Swagger) · [`/redoc`](https://hdnadb.com/redoc)
- All endpoints are read-only `GET`, except `POST /search/advanced`, `POST /search/export`, and `POST /scoring/annotate`.

| File | What it shows |
|---|---|
| [`curl_examples.sh`](curl_examples.sh) | Every common query as a copy-paste `curl` command |
| [`python_client.py`](python_client.py) | A small `requests` client: stats, cursor pagination, advanced search, streaming export |
| [`quickstart.ipynb`](quickstart.ipynb) | Reproducible notebook: fetch → filter → export → plot an arm-length distribution |

## Run

```bash
# curl cookbook (uses the public API by default)
bash examples/curl_examples.sh

# Python client (pip install requests)
python examples/python_client.py

# point either at a local server:
HSEEKERDB_API=http://127.0.0.1:8000/api/v1 python examples/python_client.py
```

## Key concepts

- **Cursor pagination** — site rows use keyset pagination, not `OFFSET`. Pass the last
  `id` you saw as `cursor` to get the next page; stop when `next_cursor` is `null`.
- **Taxonomy filters** — `/assemblies/` accepts exact-match `domain`, `kingdom`, `phylum`,
  `class`, `order`, `family`, `genus`, `species`. Advanced search/export take a structured
  `taxonomy` list with optional `negate`.
- **Export formats** — `tsv`, `bed`, `bed6`, `fasta`, `gff3`; add `gz=true` to stream gzip.
