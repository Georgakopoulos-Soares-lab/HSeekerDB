// src/api/types.ts
export interface HDNASite {
  id: number
  assembly_acc: string
  seq_id: string
  start: number
  end: number
  left_arm: string | null
  right_arm: string | null
  arm_length: number
  spacer_sequence: string | null
  spacer_length: number
  full_sequence: string | null
  total_length: number
  ga_pct: number
  ct_pct: number
  mirror_identity: number
  is_perfect: boolean
}

export interface PaginatedSites {
  items: HDNASite[]
  returned: number
  next_cursor: number | null
}

export interface ChromosomeSummary {
  seq_id: string
  chromosome_name: string | null
  total_sites: number
  perfect_sites: number
}

export interface AssemblyLevelStat {
  assembly_level: string
  assembly_count: number
  total_sites: number
  perfect_sites: number
  perfect_pct: number
}

export interface GlobalStats {
  total_sites: number
  unique_assemblies: number
  unique_chromosomes: number
  perfect_sites: number
  arm_length_mean: number
  arm_length_median: number
  arm_length_min: number
  arm_length_max: number
  spacer_length_mean: number
  total_length_mean: number
  mirror_identity_mean: number
}

export interface DomainCoverage {
  domain: string
  assembly_count: number
  total_sites: number
  perfect_sites: number
  perfect_pct: number
  arm_length_mean: number | null
}

export interface ArmLengthBin {
  arm_length: number
  total: number
  perfect_count: number
}

export interface SpacerLengthBin {
  spacer_length: number
  total: number
}

export interface ProportionBin {
  bin_label: number
  proportion_type: string // "ga" | "ct"
  count: number
}

export interface MotifFrequency {
  arm_sequence: string
  count: number
  perfect_count: number
  avg_ga_pct: number
  avg_ct_pct: number
}

export interface AssemblyLevel {
  level: string | null
  count: number
}

// 8 taxonomic rank fields (domain → species). Shared by list + metadata.
export interface Taxonomy {
  domain: string | null
  kingdom: string | null
  phylum: string | null
  class: string | null
  order: string | null
  family: string | null
  genus: string | null
  species: string | null
}

export const TAX_RANKS = [
  'domain', 'kingdom', 'phylum', 'class', 'order', 'family', 'genus', 'species',
] as const
export type TaxRank = (typeof TAX_RANKS)[number]

export interface AssemblyListItem extends Taxonomy {
  accession: string
  organism_name: string | null
  common_name: string | null
  assembly_level: string | null
  total_sites: number
  perfect_sites: number
}

export interface TaxonSummary {
  taxon: string
  assembly_count: number
  total_sites: number
  perfect_sites: number
}

export interface TaxNode {
  name: string
  rank: string
  total_sites: number
  perfect_sites: number
  assembly_count: number
  children?: TaxNode[]
}

export interface TaxonHierarchyRow {
  parent: string
  child: string
  assembly_count: number
  total_sites: number
  perfect_sites: number
}

export interface AssemblyMetadata extends AssemblyListItem {
  refseq_accession: string | null
  assembly_name: string | null
  release_date: string | null
  seq_rel_date: string | null
  total_length: number | null
  ungapped_length: number | null
  num_chromosomes: number | null
  num_scaffolds: number | null
  num_contigs: number | null
  scaffold_n50: number | null
  scaffold_l50: number | null
  contig_n50: number | null
  contig_l50: number | null
  gc_percent: number | null
  annotation_source: string | null
  gene_count_total: number | null
  gene_count_protein: number | null
  bioproject: string | null
  biosample: string | null
  tax_id: number | null
  species_tax_id: number | null
  infraspecific_name: string | null
  assembly_status: string | null
  fetched_at: string | null
  unique_chromosomes: number | null
}

export interface ChromosomeDetail {
  seq_id: string
  chromosome_name: string | null
  ucsc_name: string | null
  length: number | null
  chromosome_role: string | null
  total_sites: number
  perfect_sites: number
}

export interface AdvancedSearchRequest {
  assembly_acc?: string
  seq_id?: string
  assembly_accs?: string[]       // OR-chained (include)
  seq_ids?: string[]             // OR-chained (include)
  assembly_accs_not?: string[]   // NOT IN (exclude)
  seq_ids_not?: string[]         // NOT IN (exclude)
  arm_contains_not?: boolean     // negate arm_contains
  start?: number
  end?: number
  is_perfect?: boolean
  min_arm_length?: number
  max_arm_length?: number
  min_spacer_length?: number
  max_spacer_length?: number
  min_ga_pct?: number
  max_ga_pct?: number
  min_ct_pct?: number
  max_ct_pct?: number
  min_mirror_identity?: number
  max_mirror_identity?: number
  min_total_length?: number
  max_total_length?: number
  arm_contains?: string
  spacer_contains?: string
  spacer_contains_not?: boolean
  sequence_contains?: string       // full_sequence
  sequence_contains_not?: boolean
  taxonomy?: TaxonomyFilter[]      // include/exclude per rank (joins assembly_metadata)
  limit?: number
  cursor?: number
}

export interface TaxonomyFilter {
  rank: TaxRank
  value: string
  negate: boolean
}

export interface AssemblyHint {
  accession: string
  organism_name: string | null
}

export type MatchMode = 'contains' | 'starts_with' | 'ends_with' | 'regex'

// Per-field sequence search (Sequence Analyzer). Every field optional; the
// backend AND-chains whatever is provided and requires at least one filter.
export interface MotifSearchParams {
  left_arm?: string
  left_arm_mode?: MatchMode
  left_arm_not?: boolean
  right_arm?: string
  right_arm_mode?: MatchMode
  right_arm_not?: boolean
  spacer?: string
  spacer_mode?: MatchMode
  spacer_not?: boolean
  sequence?: string
  sequence_mode?: MatchMode
  sequence_not?: boolean
  // legacy: match either arm
  pattern?: string
  mode?: MatchMode
  assembly?: string
  min_arm?: number
  max_arm?: number
  min_spacer?: number
  max_spacer?: number
  min_total?: number
  max_total?: number
  min_gc?: number
  max_gc?: number
  cursor?: number
  limit?: number
}

export interface PWMPosition {
  pos: number
  a: number
  c: number
  g: number
  t: number
  bits: number
}

// ── Sequence scoring / annotation ───────────────────────────────────────────
export type ScoringParamType = 'number' | 'int' | 'bool' | 'select' | 'multiselect'

export interface ScoringParamSpec {
  key: string
  label: string
  type: ScoringParamType
  default: number | string | boolean | string[]
  min?: number
  max?: number
  step?: number
  options?: string[]
  help?: string
}

export type ScoringFieldKind = 'number' | 'int' | 'bool' | 'category' | 'str'

export interface ScoringResultField {
  key: string
  label: string
  kind: ScoringFieldKind
  help?: string
}

export interface ScoringTool {
  name: string
  label: string
  description: string
  available: boolean
  reason: string
  param_specs: ScoringParamSpec[]
  result_fields: ScoringResultField[]
}

export interface ScoringSeqInput {
  id: number
  left_arm?: string
  right_arm?: string
  spacer?: string | null
  arm_length?: number
  full_sequence?: string | null
}

export interface AnnotateRequest {
  tool: string
  params: Record<string, unknown>
  sequences: ScoringSeqInput[]
}

export interface AnnotateResponse {
  tool: string
  scored: number
  requested: number
  result_fields: ScoringResultField[]
  results: Record<string, Record<string, unknown>>
}
