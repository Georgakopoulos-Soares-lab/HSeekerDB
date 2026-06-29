// src/api/queries.ts
import api from './client'
import type {
  PaginatedSites,
  ChromosomeSummary,
  GlobalStats,
  ArmLengthBin,
  DomainCoverage,
  SpacerLengthBin,
  ProportionBin,
  MotifFrequency,
  AssemblyListItem,
  TaxonSummary,
  TaxonHierarchyRow,
  TaxNode,
  TaxRank,
  AssemblyLevel,
  AssemblyMetadata,
  ChromosomeDetail,
  HDNASite,
  AdvancedSearchRequest,
  MotifSearchParams,
  AssemblyHint,
  PWMPosition,
  AssemblyLevelStat,
  ScoringTool,
  AnnotateRequest,
  AnnotateResponse,
} from './types'

// Drop undefined/null/'' params so they never hit the query string.
const cleanParams = (p: object): Record<string, unknown> =>
  Object.fromEntries(Object.entries(p).filter(([, v]) => v !== undefined && v !== null && v !== ''))

// ── Assemblies ────────────────────────────────────────────────────────────────
export const fetchAssemblies = (
  search = '', limit = 100, offset = 0, tax: Partial<Record<TaxRank, string>> = {},
) =>
  api
    .get<AssemblyListItem[]>('/assemblies/', { params: { search, limit, offset, ...cleanParams(tax) } })
    .then((r) => r.data)

// Distinct taxon values at a rank, scoped by higher-rank selections (filter dropdowns).
export const fetchTaxonomyValues = (
  rank: TaxRank, q = '', scope: Partial<Record<TaxRank, string>> = {}, limit = 1000,
) =>
  api
    .get<string[]>('/assemblies/taxonomy/values', { params: { rank, q, limit, ...cleanParams(scope) } })
    .then((r) => r.data)

// Per-taxon assembly + site totals at a rank (taxonomy viz), scoped by filters.
export const fetchTaxonomySummary = (
  rank: TaxRank, scope: Partial<Record<TaxRank, string>> = {}, limit = 30,
) =>
  api
    .get<TaxonSummary[]>('/assemblies/taxonomy/summary', { params: { rank, limit, ...cleanParams(scope) } })
    .then((r) => r.data)

// Parent→child taxon aggregates for hierarchical plots (treemap, sunburst).
export const fetchTaxonomyHierarchy = (parent: TaxRank, child: TaxRank, limit = 120) =>
  api
    .get<TaxonHierarchyRow[]>('/assemblies/taxonomy/hierarchy', { params: { parent, child, limit } })
    .then((r) => r.data)

// Full nested taxonomy tree (domain→genus) for the drill-down treemap.
export const fetchTaxonomyTree = () =>
  api.get<TaxNode>('/assemblies/taxonomy/tree').then((r) => r.data)

export const fetchAssemblyLevels = () =>
  api.get<AssemblyLevel[]>('/assemblies/levels').then((r) => r.data)

// Typeahead: matches accession OR organism name.
export const autocompleteAssemblies = (q: string, limit = 20) =>
  api.get<AssemblyHint[]>('/assemblies/autocomplete', { params: { q, limit } }).then((r) => r.data)

// Typeahead for chromosomes (seq_ids) scoped to the given assemblies. Returns []
// when no assemblies are provided (a global distinct scan would be slow).
export const autocompleteChromosomes = (assemblies: string[], q = '', limit = 30) =>
  assemblies.length === 0
    ? Promise.resolve([] as string[])
    : api
        .get<string[]>('/assemblies/chromosomes-autocomplete', {
          params: { assembly: assemblies, q, limit },
          // Repeat the param (assembly=a&assembly=b) so FastAPI parses a list.
          paramsSerializer: { indexes: null },
        })
        .then((r) => r.data)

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
  is_perfect?: boolean
  min_arm?: number
  max_arm?: number
  min_spacer?: number
  max_spacer?: number
  min_ga?: number
  max_ga?: number
  min_ct?: number
  max_ct?: number
  min_identity?: number
  max_identity?: number
  limit?: number
  cursor?: number
}) => api.get<PaginatedSites>('/regions/', { params }).then((r) => r.data)

export const fetchSite = (id: number) =>
  api.get<HDNASite>(`/regions/${id}`).then((r) => r.data)

// Density windows are unavailable for the current dataset (endpoint returns []).
export const fetchDensityWindows = (_params: {
  assembly: string
  seq_id?: string
  window_size?: number
}) => api.get<unknown[]>('/regions/density/windows').then((r) => r.data)

export const fetchChromosomeSummary = (assembly: string) =>
  api.get<ChromosomeSummary[]>('/regions/by-chromosome/summary', { params: { assembly } }).then((r) => r.data)

// ── Stats ─────────────────────────────────────────────────────────────────────
export const fetchGlobalStats = () =>
  api.get<GlobalStats>('/stats/global').then((r) => r.data)

export const fetchAssemblyLevelStats = () =>
  api.get<AssemblyLevelStat[]>('/stats/by-assembly-level').then(r => r.data)

export const fetchEnrichmentProgress = () =>
  api.get<{ total: number; enriched: number; pct: number }>('/stats/enrichment-progress').then((r) => r.data)

// Per-domain coverage table (assemblies, sites, perfect repeats, mean arm length).
export const fetchCoverage = () =>
  api.get<DomainCoverage[]>('/stats/coverage').then((r) => r.data)

export const fetchArmLengthBins = (bin_size = 1) =>
  api.get<ArmLengthBin[]>('/stats/by-arm-length', { params: { bin_size } }).then((r) => r.data)

export const fetchSpacerLengthBins = () =>
  api.get<SpacerLengthBin[]>('/stats/by-spacer-length').then((r) => r.data)

export const fetchProportionBins = (proportion: 'ga' | 'ct') =>
  api.get<ProportionBin[]>('/stats/proportions', { params: { proportion } }).then((r) => r.data)

export const fetchChromosomeProfile = (assembly: string) =>
  api.get<ChromosomeSummary[]>('/stats/chromosome-profile', { params: { assembly } }).then((r) => r.data)

// ── Sequences ─────────────────────────────────────────────────────────────────
export const fetchMotifFrequency = (top_n = 20) =>
  api.get<MotifFrequency[]>('/sequences/motif-frequency', { params: { top_n } }).then((r) => r.data)

export const fetchMotifLogo = (arm_length: number, perfect_only = false, max_seqs = 10_000) =>
  api
    .get<PWMPosition[]>('/sequences/motif-logo', { params: { arm_length, perfect_only, max_seqs } })
    .then((r) => r.data)

export const searchMotif = (params: MotifSearchParams) =>
  api
    .get<PaginatedSites>('/sequences/search-motif', { params: cleanParams(params) })
    .then((r) => r.data)

// ── Search ────────────────────────────────────────────────────────────────────
export const advancedSearch = (body: AdvancedSearchRequest) =>
  api.post<PaginatedSites>('/search/advanced', body).then((r) => r.data)

// ── Exports (stream the full filtered result set as a downloadable Blob) ─────────
export type ExportFormat = 'tsv' | 'bed' | 'bed6' | 'fasta' | 'gff3'

export const exportAdvanced = (body: AdvancedSearchRequest, fmt: ExportFormat, gz: boolean) =>
  api
    .post('/search/export', body, { params: { fmt, gz }, responseType: 'blob', timeout: 0 })
    .then((r) => r.data as Blob)

export const exportMotif = (params: MotifSearchParams, fmt: ExportFormat, gz: boolean) =>
  api
    .get('/sequences/search-motif/export', {
      params: { ...cleanParams(params), fmt, gz },
      responseType: 'blob',
      timeout: 0,
    })
    .then((r) => r.data as Blob)

// ── Sequence scoring / annotation ───────────────────────────────────────────
export const fetchScoringTools = () =>
  api.get<ScoringTool[]>('/scoring/tools').then((r) => r.data)

export const annotateSequences = (body: AnnotateRequest) =>
  api.post<AnnotateResponse>('/scoring/annotate', body, { timeout: 0 }).then((r) => r.data)
