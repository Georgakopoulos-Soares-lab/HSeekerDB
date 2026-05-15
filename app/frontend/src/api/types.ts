// src/api/types.ts
export interface HDNASite {
  id: number
  assembly_acc: string
  seq_id: string
  start: number
  end: number
  arm_length: number
  spacer_length: number
  sequence_length: number
  arm_sequence: string
  is_run: boolean
  is_hdna: number
  ga_proportion: number
  gt_proportion: number
  at_proportion: number
  chromosome_name: string | null
}

export interface PaginatedSites {
  items: HDNASite[]
  returned: number
  next_cursor: number | null
}

export interface DensityWindow {
  seq_id: string
  window_start: number
  window_end: number
  window_size: number
  total_sites: number
  hdna_sites: number
  hdna_density: number
}

export interface ChromosomeSummary {
  seq_id: string
  chromosome_name: string | null
  total_sites: number
  hdna_sites: number
  non_hdna_sites: number
  hdna_pct: number
}

export interface GlobalStats {
  total_sites: number
  hdna_sites: number
  non_hdna_sites: number
  hdna_prevalence: number
  unique_assemblies: number
  unique_chromosomes: number
  arm_length_mean: number
  arm_length_median: number
  arm_length_min: number
  arm_length_max: number
  spacer_length_mean: number
}

export interface ArmLengthBin {
  arm_length: number
  total: number
  hdna_count: number
  non_hdna_count: number
  hdna_fraction: number
}

export interface SpacerLengthBin {
  spacer_length: number
  total: number
  hdna_count: number
}

export interface ProportionBin {
  bin_label: number
  proportion_type: string
  is_hdna: number
  count: number
}

export interface MotifFrequency {
  arm_sequence: string
  count: number
  hdna_count: number
  hdna_fraction: number
}

export interface AssemblyListItem {
  accession: string
  organism_name: string | null
  common_name: string | null
  assembly_level: string | null
  total_sites: number
  hdna_count: number
  hdna_prevalence: number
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
}

export interface ChromosomeDetail {
  seq_id: string
  chromosome_name: string | null
  ucsc_name: string | null
  length: number | null
  chromosome_role: string | null
  total_sites: number
  hdna_sites: number
  non_hdna_sites: number
  hdna_density_per_mb: number | null
}

export interface AdvancedSearchRequest {
  assembly_acc?: string
  seq_id?: string
  start?: number
  end?: number
  is_hdna?: number
  min_arm_length?: number
  max_arm_length?: number
  min_spacer_length?: number
  max_spacer_length?: number
  min_ga_proportion?: number
  max_ga_proportion?: number
  min_gt_proportion?: number
  max_gt_proportion?: number
  min_at_proportion?: number
  max_at_proportion?: number
  arm_sequence_contains?: string
  limit?: number
  cursor?: number
}

export interface PWMPosition {
  pos: number
  a: number
  c: number
  g: number
  t: number
  bits: number
}
