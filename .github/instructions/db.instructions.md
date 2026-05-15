---
applyTo: "app/backend/**"
---

# Database Schema & Query Conventions

## Tables

### `hdna_sites` — core table (89M rows)
The main dataset. Each row is one mirror-repeat genomic site.

| Column | Type | Notes |
|---|---|---|
| `id` | BIGINT | row identifier |
| `seq_id` | VARCHAR | NCBI sequence accession, e.g. `CM000812.6`, `CP031830.1` |
| `start` | INTEGER | 0-based start coordinate — **reserved word, always quote: `"start"`** |
| `end` | INTEGER | end coordinate — **reserved word, always quote: `"end"`** |
| `arm_sequence` | VARCHAR | sequence of one arm of the mirror repeat |
| `arm_length` | SMALLINT | range 10–13216, avg ≈ 14.6 |
| `spacer_sequence` | VARCHAR | sequence between the two arms |
| `spacer_length` | TINYINT | range 0–7 |
| `full_sequence` | VARCHAR | complete site sequence |
| `sequence_length` | SMALLINT | total length of the site |
| `assembly_acc` | VARCHAR | FK → `assemblies.accession`, e.g. `GCA_000003025.7` |
| `is_run` | BOOLEAN | whether the arm is a homopolymer run |
| `ga_proportion` | FLOAT | fraction of G+A bases in the arm (0.0–1.0) |
| `gt_proportion` | FLOAT | fraction of G+T bases |
| `at_proportion` | FLOAT | fraction of A+T bases |
| `is_hdna` | TINYINT | **1 = H-DNA forming site, 0 = non-H-DNA**; ~13.6M of 89M rows are 1 |

### `assemblies` — genome assembly metadata (144k assemblies)

| Column | Type | Notes |
|---|---|---|
| `accession` | VARCHAR PK | e.g. `GCA_000003025.7` |
| `refseq_accession` | VARCHAR | |
| `assembly_name` | VARCHAR | |
| `organism_name` | VARCHAR | e.g. `Moorena producens JHB` |
| `common_name` | VARCHAR | often NULL |
| `tax_id` | INTEGER | |
| `assembly_level` | VARCHAR | `'Complete Genome'` or NULL |
| `assembly_status` | VARCHAR | e.g. `'current'` |
| `total_length` | BIGINT | genome size in bp |
| `gc_percent` | FLOAT | |
| `gene_count_total` | INTEGER | |
| `gene_count_protein` | INTEGER | |

### `hdna_density_windows` — pre-aggregated density

| Column | Type | Notes |
|---|---|---|
| `assembly_acc` | VARCHAR PK | FK → `assemblies` |
| `seq_id` | VARCHAR PK | FK → `chromosomes.seq_id` |
| `window_start` | INTEGER PK | |
| `window_end` | INTEGER | |
| `window_size` | INTEGER PK | one of **1000, 100000, 1000000** |
| `total_sites` | INTEGER | all mirror-repeat sites in window |
| `hdna_sites` | INTEGER | H-DNA sites in window |
| `hdna_density` | FLOAT | hdna_sites / window_size |
| `avg_ga_prop` | FLOAT | |
| `avg_gt_prop` | FLOAT | |
| `avg_at_prop` | FLOAT | |

### `chromosomes` — sequence metadata
Currently sparsely populated. Columns: `seq_id` (PK), `assembly_acc` (PK), `ucsc_name`, `ensembl_name`, `chromosome_role`, `length`.

---

## Key Query Patterns

**`start` and `end` are reserved words — always double-quote them:**
```sql
SELECT id, seq_id, "start", "end" FROM hdna_sites WHERE assembly_acc = ?
```

**Filtering H-DNA sites only:**
```sql
WHERE is_hdna = 1
```

**Joining sites → assemblies:**
```sql
FROM hdna_sites h
LEFT JOIN assemblies a ON h.assembly_acc = a.accession
```

**Aggregating per assembly:**
```sql
SELECT
    h.assembly_acc,
    SUM(h.is_hdna)::INTEGER AS hdna_count,
    COUNT(*) AS total_sites,
    ROUND(SUM(h.is_hdna) * 100.0 / COUNT(*), 4) AS hdna_prevalence
FROM hdna_sites h
GROUP BY h.assembly_acc
```

**Density windows — always filter by window_size:**
```sql
WHERE assembly_acc = ? AND window_size = 1000
```

**Case-insensitive text search:**
```sql
WHERE organism_name ILIKE ? -- use '%term%' placeholder, never f-string
```

**Always use `?` placeholders for parameters — never interpolate user input into SQL.**
