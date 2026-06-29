// src/App.tsx
import { Component } from 'react'
import { useState } from 'react'
import { QueryClient, QueryClientProvider, useQuery } from '@tanstack/react-query'
import { BarChart2, Dna, Search, Globe, RefreshCw, Info, ExternalLink, History } from 'lucide-react'

import StatsDashboard from './components/StatsDashboard'
import AssemblyProfile from './components/AssemblyProfile'
import SequenceAnalyzer from './components/SequenceAnalyzer'
import AdvancedSearch from './components/AdvancedSearch'
import About from './components/About'
import Changelog from './components/Changelog'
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
  { id: 'stats',      label: 'Visualizations',      shortLabel: 'Visualizations', icon: <BarChart2 size={16} />,    description: 'Overview statistics, distributions, and base composition across all sites', component: <StatsDashboard /> },
  { id: 'assembly',   label: 'Assembly Browser',    shortLabel: 'Assemblies',  icon: <Globe size={16} />,        description: 'Browse assembly metadata, summaries, H-DNA site rows, and chromosome-level density heatmaps', component: <AssemblyProfile /> },
  { id: 'sequences',  label: 'Sequence Analyzer',   shortLabel: 'Sequences',   icon: <Dna size={16} />,          description: 'Top motifs by H-DNA fraction and substring search',          component: <SequenceAnalyzer /> },
  { id: 'search',     label: 'Advanced Search',     shortLabel: 'Search',      icon: <Search size={16} />,       description: 'Multi-field search with arm length, spacer, and proportion filters, plus full-result export', component: <AdvancedSearch /> },
  { id: 'about',      label: 'About',               shortLabel: 'About',       icon: <Info size={16} />,         description: 'About the HSeekerDB project and the Georgakopoulos-Soares Lab',  component: <About /> },
  { id: 'changelog',  label: 'Changelog',           shortLabel: 'Changelog',   icon: <History size={16} />,      description: 'Release history and data provenance',                        component: <Changelog /> },
  { id: 'policy',     label: 'Privacy Policy',      shortLabel: 'Privacy',     icon: <ExternalLink size={16} />, description: 'Privacy policy, data license, and disclaimer',                component: <PrivacyPolicy /> },
]

function EnrichmentBanner() {
  const { data, refetch, isFetching } = useQuery({
    queryKey: ['enrichmentProgress'],
    queryFn: fetchEnrichmentProgress,
    staleTime: 30_000,
    refetchInterval: 30_000,
  })
  // Hide when complete, or when enrichment isn't applicable to this dataset
  // (assemblies table holds only accessions — nothing is ever enriched).
  if (!data || data.enriched === 0 || data.pct >= 100) return null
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

class TabErrorBoundary extends Component<
  { children: React.ReactNode },
  { error: Error | null }
> {
  state = { error: null }
  static getDerivedStateFromError(error: Error) { return { error } }
  render() {
    if (this.state.error) {
      return (
        <div className="p-6 bg-amber-50 border border-amber-200 rounded-xl max-w-2xl">
          <h3 className="font-semibold text-amber-700 mb-1">Something went wrong loading this view</h3>
          <p className="text-sm text-amber-600">Try refreshing the page or restarting the API server.</p>
        </div>
      )
    }
    return this.props.children
  }
}

function App() {
  const [activeTab, setActiveTab] = useState('stats')
  const active = TABS.find((t) => t.id === activeTab)!

  return (
    <QueryClientProvider client={queryClient}>
      <div className="min-h-screen bg-slate-50 flex flex-col">
        {/* Header with horizontal nav */}
        <header className="bg-gradient-to-r from-indigo-800 via-indigo-700 to-indigo-600 text-white shadow-md" role="banner">
          <div className="max-w-7xl mx-auto px-6">
            <div className="flex items-center gap-3 pt-4 pb-3">
              <div className="bg-white/15 ring-1 ring-white/25 rounded-xl p-2">
                <Dna size={24} />
              </div>
              <div className="leading-tight">
                <h1 className="text-lg font-bold tracking-tight">HSeekerDB</h1>
                <p className="text-[11px] text-indigo-200">Genome-wide H-DNA &amp; mirror-repeat database</p>
              </div>
            </div>
            <nav className="flex gap-1 overflow-x-auto" aria-label="Main navigation">
              {TABS.map((tab) => (
                <button
                  key={tab.id}
                  onClick={() => setActiveTab(tab.id)}
                  aria-current={activeTab === tab.id ? 'page' : undefined}
                  className={
                    'flex items-center gap-1.5 px-3.5 py-2 text-sm font-medium rounded-t-lg border-b-2 transition-all whitespace-nowrap ' +
                    (activeTab === tab.id
                      ? 'border-white text-white bg-white/10'
                      : 'border-transparent text-indigo-200 hover:text-white hover:bg-white/5')
                  }
                >
                  <span className="opacity-90">{tab.icon}</span>
                  {tab.shortLabel}
                </button>
              ))}
            </nav>
          </div>
        </header>

        {/* Enrichment progress banner */}
        <EnrichmentBanner />

        {/* Page title band — surfaces the active tab's purpose */}
        <div className="bg-white border-b border-gray-200">
          <div className="max-w-7xl mx-auto px-6 py-4 flex items-start gap-3">
            <div className="bg-indigo-50 text-indigo-600 rounded-lg p-2.5 mt-0.5 shrink-0">
              {active.icon}
            </div>
            <div className="min-w-0">
              <h2 className="text-lg font-semibold text-gray-800 leading-tight">{active.label}</h2>
              <p className="text-sm text-gray-500 mt-0.5">{active.description}</p>
            </div>
          </div>
        </div>

        {/* Main content */}
        <main className="flex-1 w-full max-w-7xl mx-auto p-6">
          <TabErrorBoundary key={activeTab}>{active.component}</TabErrorBoundary>
        </main>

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
      </div>
    </QueryClientProvider>
  )
}

export default App
