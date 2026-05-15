// src/App.tsx
import { useState } from 'react'
import { QueryClient, QueryClientProvider, useQuery } from '@tanstack/react-query'
import { Database, BarChart2, Dna, Search, FlaskConical, Download, Globe, ChevronRight, RefreshCw, Info, ExternalLink } from 'lucide-react'

import StatsDashboard from './components/StatsDashboard'
import AssemblyProfile from './components/AssemblyProfile'
import DensityHeatmap from './components/DensityHeatmap'
import ProportionExplorer from './components/ProportionExplorer'
import SequenceAnalyzer from './components/SequenceAnalyzer'
import AdvancedSearch from './components/AdvancedSearch'
import DataExport from './components/DataExport'
import About from './components/About'
import PrivacyPolicy from './components/PrivacyPolicy'
import { fetchEnrichmentProgress } from './api/queries'

const queryClient = new QueryClient({
  defaultOptions: { queries: { staleTime: 1000 * 60 * 5, retry: 1 } },
})

type Tab = {
  id: string
  label: string
  shortLabel: string
  icon: React.ReactNode
  description: string
  component: React.ReactNode
}

const TABS: Tab[] = [
  { id: 'stats',      label: 'Global Dashboard',    shortLabel: 'Dashboard',   icon: <BarChart2 size={16} />,    description: 'Overview statistics and distributions across all 89M sites',  component: <StatsDashboard /> },
  { id: 'assembly',   label: 'Assembly Browser',    shortLabel: 'Assemblies',  icon: <Globe size={16} />,        description: 'Browse assembly metadata, summaries, and H-DNA site rows',    component: <AssemblyProfile /> },
  { id: 'heatmap',    label: 'Density Heatmap',     shortLabel: 'Heatmap',     icon: <Database size={16} />,     description: 'Chromosome-level H-DNA density in configurable windows',      component: <DensityHeatmap /> },
  { id: 'proportion', label: 'Proportion Explorer', shortLabel: 'Proportions', icon: <FlaskConical size={16} />, description: 'GA / GT / AT base composition distributions',                 component: <ProportionExplorer /> },
  { id: 'sequences',  label: 'Sequence Analyzer',   shortLabel: 'Sequences',   icon: <Dna size={16} />,          description: 'Top motifs by H-DNA fraction and substring search',          component: <SequenceAnalyzer /> },
  { id: 'search',     label: 'Advanced Search',     shortLabel: 'Search',      icon: <Search size={16} />,       description: 'Multi-field search with arm length, spacer, and proportion filters', component: <AdvancedSearch /> },
  { id: 'export',     label: 'Data Export',         shortLabel: 'Export',      icon: <Download size={16} />,     description: 'Stream results to TSV, BED, BED6, or FASTA',                 component: <DataExport /> },
  { id: 'about',      label: 'About',               shortLabel: 'About',       icon: <Info size={16} />,         description: 'About the HDNAdb project and the Georgakopoulos-Soares Lab',  component: <About /> },
  { id: 'policy',     label: 'Privacy Policy',      shortLabel: 'Privacy',     icon: <ExternalLink size={16} />, description: 'Privacy policy, data license, and disclaimer',                component: <PrivacyPolicy /> },
]

function EnrichmentBanner() {
  const { data, refetch, isFetching } = useQuery({
    queryKey: ['enrichmentProgress'],
    queryFn: fetchEnrichmentProgress,
    staleTime: 30_000,
    refetchInterval: 30_000,
  })
  if (!data || data.pct >= 100) return null
  const done = data.enriched.toLocaleString()
  const total = data.total.toLocaleString()
  const pct = data.pct
  return (
    <div className="bg-amber-50 border-b border-amber-200 px-6 py-2 flex items-center gap-3 text-sm text-amber-800">
      <RefreshCw size={14} className={isFetching ? 'animate-spin' : ''} />
      <span>
        Fetching organism metadata from NCBI… {done} / {total} assemblies enriched ({pct}%)
      </span>
      <div className="flex-1 bg-amber-200 rounded-full h-1.5 max-w-xs">
        <div className="bg-amber-500 h-1.5 rounded-full transition-all" style={{ width: `${pct}%` }} />
      </div>
      <button onClick={() => refetch()} className="text-amber-600 hover:underline text-xs">Refresh</button>
    </div>
  )
}

function App() {
  const [activeTab, setActiveTab] = useState('stats')
  const active = TABS.find((t) => t.id === activeTab)!

  return (
    <QueryClientProvider client={queryClient}>
      <div className="min-h-screen bg-slate-50 flex flex-col">
        {/* Top header */}
        <header className="bg-gradient-to-r from-indigo-800 to-indigo-600 text-white px-6 py-3.5 shadow-md" role="banner">
          <div className="max-w-7xl mx-auto flex items-center gap-3">
            <div className="bg-white/20 rounded-lg p-1.5">
              <Dna size={22} />
            </div>
            <div>
              <h1 className="text-base font-bold tracking-tight">H-DNA Mirror Repeat Database</h1>
              <p className="text-indigo-200 text-xs">89 M genomic sites across 144 k assemblies</p>
            </div>
          </div>
        </header>

        {/* Enrichment progress banner */}
        <EnrichmentBanner />

        <div className="flex flex-1 max-w-7xl w-full mx-auto">
          {/* Side nav */}
          <nav className="w-52 shrink-0 bg-white border-r shadow-sm pt-5 pb-6">
            <p className="text-[10px] font-semibold uppercase tracking-widest text-gray-400 px-4 mb-2">Features</p>
            <ul className="space-y-0.5 px-2">
              {TABS.map((tab) => (
                <li key={tab.id}>
                  <button
                    className={
                      'w-full flex items-center gap-2.5 px-3 py-2 rounded-lg text-sm transition-all ' +
                      (activeTab === tab.id
                        ? 'bg-indigo-50 text-indigo-700 font-semibold shadow-sm'
                        : 'text-gray-600 hover:bg-gray-50 hover:text-gray-900')
                    }
                    onClick={() => setActiveTab(tab.id)}
                  >
                    <span className={activeTab === tab.id ? 'text-indigo-600' : 'text-gray-400'}>{tab.icon}</span>
                    {tab.shortLabel}
                    {activeTab === tab.id && <ChevronRight size={12} className="ml-auto text-indigo-400" />}
                  </button>
                </li>
              ))}
            </ul>
          </nav>

          {/* Main content */}
          <main className="flex-1 overflow-auto">
            {/* Page header bar */}
            <div className="bg-white border-b px-6 py-3 flex items-center gap-2">
              <span className={activeTab === active.id ? 'text-indigo-600' : 'text-gray-400'}>{active.icon}</span>
              <h2 className="font-semibold text-gray-800">{active.label}</h2>
              <span className="text-gray-300 mx-1">·</span>
              <span className="text-xs text-gray-500">{active.description}</span>
            </div>
            <div className="p-6">
              {active.component}
            </div>
          </main>
        </div>
      </div>

      {/* Footer */}
      <footer className="bg-white border-t py-3 px-6 text-center text-xs text-gray-400">
        © 2026 – 2027&nbsp;&nbsp;The Georgakopoulos-Soares Lab&nbsp;&nbsp;|&nbsp;&nbsp;
        <button
          onClick={() => setActiveTab('policy')}
          className="hover:text-indigo-600 hover:underline transition-colors"
        >
          Privacy Policy &amp; License
        </button>
      </footer>
    </QueryClientProvider>
  )
}

export default App
