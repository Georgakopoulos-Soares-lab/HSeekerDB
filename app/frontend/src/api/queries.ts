// src/api/queries.ts
import api from './client'
import type {
  PaginatedSites,
  DensityWindow,
  ChromosomeSummary,
  GlobalStats,
  ArmLengthBin,
  SpacerLengthBin,
  ProportionBin,
  MotifFrequency,
  AssemblyListItem,
  AssemblyMetadata,
  ChromosomeDetail,
  HDNASite,
  AdvancedSearchRequest,
  PWMPosition,
} from './types'

// ── Assemblies ────────────────────────────────────────────────────────────────
export const fetchAssemblies = (search = '', limit = 100, offset = 0) =>
  api.get<AssemblyListItem[]>('/assemblies/', { params: { search, limit, offset } }).then((r) => r.data)

export const fetchAssembly = (accession: string) =>
  api.get<AssemblyMetadata>(`/assemblies/${accession}`).then((r) => r.data)

export const fetchAssemblyChromosomes = (accession: string) =>
  api.get<ChromosomeDetail[]>(`/assemblies/${accession}/chromosomes`).then((r) => r.data)

// ── Regions ──────────────────────────────────────────────────────────────────
export const fetchRegions = (params: {
  assembly: string
  seq_id?: string
  start?: number
  end?: number
  is_hdna?: number
  min_arm?: number
  limit?: number
  cursor?: number
}) => api.get<PaginatedSites>('/regions/', { params }).then((r) => r.data)

export const fetchSite = (id: number) =>
  api.get<HDNASite>(`/regions/${id}`).then((r) => r.data)

export const fetchDensityWindows = (params: {
  assembly: string
  seq_id?: string
  window_size?: number
}) => api.get<DensityWindow[]>('/regions/density/windows', { params }).then((r) => r.data)

export const fetchChromosomeSummary = (assembly: string) =>
  api.get<ChromosomeSummary[]>('/regions/by-chromosome/summary', { params: { assembly } }).then((r) => r.data)

// ── Stats ─────────────────────────────────────────────────────────────────────
export const fetchGlobalStats = () =>
  api.get<GlobalStats>('/stats/global').then((r) => r.data)

export const fetchEnrichmentProgress = () =>
  api.get<{ total: number; enriched: number; pct: number }>('/stats/enrichment-progress').then((r) => r.data)

export const fetchArmLengthBins = (bin_size = 1) =>
  api.get<ArmLengthBin[]>('/stats/by-arm-length', { params: { bin_size } }).then((r) => r.data)

export const fetchSpacerLengthBins = () =>
  api.get<SpacerLengthBin[]>('/stats/by-spacer-length').then((r) => r.data)

export const fetchProportionBins = (proportion: 'ga' | 'gt' | 'at') =>
  api.get<ProportionBin[]>('/stats/proportions', { params: { proportion } }).then((r) => r.data)

export const fetchChromosomeProfile = (assembly: string) =>
  api.get<ChromosomeSummary[]>('/stats/chromosome-profile', { params: { assembly } }).then((r) => r.data)

// ── Sequences ─────────────────────────────────────────────────────────────────
export const fetchMotifFrequency = (top_n = 20) =>
  api.get<MotifFrequency[]>('/sequences/motif-frequency', { params: { top_n } }).then((r) => r.data)

export const fetchMotifLogo = (arm_length: number, hdna_only = true, max_seqs = 10_000) =>
  api
    .get<PWMPosition[]>('/sequences/motif-logo', { params: { arm_length, hdna_only, max_seqs } })
    .then((r) => r.data)

export const searchMotif = (pattern: string, cursor?: number, limit = 100) =>
  api
    .get<PaginatedSites>('/sequences/search-motif', { params: { pattern, cursor, limit } })
    .then((r) => r.data)

// ── Search ────────────────────────────────────────────────────────────────────
export const advancedSearch = (body: AdvancedSearchRequest) =>
  api.post<PaginatedSites>('/search/advanced', body).then((r) => r.data)

export const buildExportUrl = (fmt: 'tsv' | 'bed' | 'bed6' | 'fasta') =>
  `/api/v1/search/export?fmt=${fmt}`
