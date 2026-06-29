// src/components/About.tsx
import { useQuery } from '@tanstack/react-query'
import { ExternalLink, Dna, Database, Users, BookOpen, Sparkles, FolderTree } from 'lucide-react'
import { fetchGlobalStats, fetchTaxonomySummary } from '../api/queries'

const DOMAIN_COLORS: Record<string, string> = {
  Bacteria: '#4f46e5', Viruses: '#ef4444', Eukaryota: '#10b981', Archaea: '#f59e0b',
}
const nf = (n: number | undefined) => (n ?? 0).toLocaleString()

function Stat({ value, label }: { value: string; label: string }) {
  return (
    <div className="bg-white rounded-xl border border-indigo-100 px-4 py-3 text-center">
      <div className="text-xl font-bold text-indigo-700">{value}</div>
      <div className="text-[11px] uppercase tracking-wide text-gray-400 mt-0.5">{label}</div>
    </div>
  )
}

export default function About() {
  const { data: stats } = useQuery({ queryKey: ['globalStats'], queryFn: fetchGlobalStats })
  const { data: domains } = useQuery({
    queryKey: ['taxSummary', 'domain', {}, 10],
    queryFn: () => fetchTaxonomySummary('domain', {}, 10),
  })

  const totalAssemblies = (domains ?? []).reduce((s, d) => s + d.assembly_count, 0)

  return (
    <div className="max-w-3xl mx-auto space-y-10 text-gray-700">

      {/* Hero */}
      <div className="flex items-start gap-4 bg-indigo-50 rounded-xl p-6 border border-indigo-100">
        <div className="bg-indigo-100 rounded-lg p-2.5 mt-0.5 shrink-0">
          <Dna size={28} className="text-indigo-600" />
        </div>
        <div>
          <h2 className="text-xl font-bold text-indigo-900 mb-1">H-DNA Mirror Repeat Database (HDNAdb)</h2>
          <p className="text-sm leading-relaxed">
            HDNAdb is an open-access resource cataloguing H-DNA-forming homopurine/homopyrimidine
            mirror-repeat sequences detected genome-wide across all domains of life. It is one of the
            largest curated repositories of non-B DNA loci to date — over a billion candidate sites
            with full taxonomic context, sequence-level search, and built-in triplex scoring.
          </p>
        </div>
      </div>

      {/* Live stat cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <Stat value={nf(stats?.total_sites)} label="Mirror-repeat sites" />
        <Stat value={nf(stats?.perfect_sites)} label="Perfect repeats" />
        <Stat value={nf(stats?.unique_assemblies)} label="Assemblies" />
        <Stat value={nf(stats?.unique_chromosomes)} label="Sequences" />
      </div>

      {/* What is H-DNA */}
      <section>
        <div className="flex items-center gap-2 mb-3">
          <BookOpen size={18} className="text-indigo-500" />
          <h3 className="text-lg font-semibold text-gray-800">What is H-DNA?</h3>
        </div>
        <p className="text-sm leading-relaxed mb-3">
          H-DNA (intramolecular triplex DNA) is a non-canonical structure that forms at
          mirror-symmetric homopurine/homopyrimidine tracts under superhelical stress. One arm of the
          mirror repeat folds back and pairs into the major groove of the adjacent duplex via Hoogsteen
          bonds, creating a three-stranded region flanked by a single-stranded loop (the spacer).
        </p>
        <p className="text-sm leading-relaxed">
          H-DNA-forming sequences are linked to genomic instability, transcriptional regulation, and
          disease-associated mutations, and are enriched near promoters and fragile sites — pointing to
          functional roles beyond structural curiosity.
        </p>
      </section>

      {/* Database content */}
      <section>
        <div className="flex items-center gap-2 mb-3">
          <Database size={18} className="text-indigo-500" />
          <h3 className="text-lg font-semibold text-gray-800">What's in the database</h3>
        </div>
        <p className="text-sm leading-relaxed mb-3">
          Every site is a homopurine/homopyrimidine mirror repeat described by its{' '}
          <strong>left and right arms</strong>, an optional <strong>spacer</strong>, the full site
          sequence, arm/total lengths, base composition (<strong>GA%</strong> purine and{' '}
          <strong>CT%</strong> pyrimidine), and a <strong>mirror identity</strong> score (90–100%).
          Sites with 100% identity are flagged as <strong>perfect repeats</strong>
          {stats && <> — {nf(stats.perfect_sites)} of {nf(stats.total_sites)} sites.</>}
        </p>
        <ul className="text-sm leading-relaxed list-disc list-inside space-y-1.5">
          <li>
            Mean arm length {stats ? `${stats.arm_length_mean.toFixed(1)} bp (median ${stats.arm_length_median.toFixed(0)}, up to ${nf(stats.arm_length_max)} bp)` : '—'};
            mean spacer {stats ? `${stats.spacer_length_mean.toFixed(2)} bp` : '—'};
            mean mirror identity {stats ? `${stats.mirror_identity_mean.toFixed(2)}%` : '—'}.
          </li>
          <li>Full taxonomic lineage (domain → species) per assembly, resolved from the NCBI taxonomy (~99.9% coverage), with taxonomic filtering and a drill-down treemap.</li>
          <li>Assembly metadata (organism, level, N50/L50, GC%, gene counts, BioProject/BioSample) from NCBI Datasets.</li>
          <li>Sequence-level scoring with three engines — <strong>HSeeker</strong> (thermodynamic H-DNA stability), <strong>Triplexator</strong> (triplex-forming oligos), and the Bioconductor <strong>Triplex</strong> search.</li>
          <li>Advanced multi-field search with include/exclude filters, curated motif presets (functional elements + restriction sites), sequence-logo / motif-frequency analysis, and export to TSV, BED, BED6, FASTA, and GFF3.</li>
        </ul>
      </section>

      {/* Taxonomic composition (live) */}
      {domains && domains.length > 0 && (
        <section>
          <div className="flex items-center gap-2 mb-3">
            <FolderTree size={18} className="text-indigo-500" />
            <h3 className="text-lg font-semibold text-gray-800">Taxonomic composition</h3>
          </div>
          <p className="text-sm leading-relaxed mb-3">
            Assemblies span all domains of life. Distribution by domain:
          </p>
          <div className="space-y-2">
            {domains.filter((d) => d.taxon).map((d) => {
              const pct = totalAssemblies ? (d.assembly_count / totalAssemblies) * 100 : 0
              return (
                <div key={d.taxon} className="flex items-center gap-3 text-xs">
                  <span className="w-24 text-gray-600 font-medium">{d.taxon}</span>
                  <div className="flex-1 bg-gray-100 rounded-full h-3 overflow-hidden">
                    <div className="h-3 rounded-full" style={{ width: `${Math.max(pct, 0.5)}%`, backgroundColor: DOMAIN_COLORS[d.taxon] ?? '#6366f1' }} />
                  </div>
                  <span className="w-32 text-right text-gray-400">{nf(d.assembly_count)} ({pct.toFixed(1)}%)</span>
                </div>
              )
            })}
          </div>
        </section>
      )}

      {/* Triplex scoring callout */}
      <section className="bg-indigo-50/60 rounded-xl p-5 border border-indigo-100">
        <div className="flex items-center gap-2 mb-2">
          <Sparkles size={16} className="text-indigo-600" />
          <h3 className="text-base font-semibold text-gray-800">Annotate any result set with triplex scores</h3>
        </div>
        <p className="text-sm leading-relaxed text-gray-600">
          In the Sequence Analyzer and Advanced Search result tables, the <strong>Annotate</strong> panel
          re-scores the displayed sites on demand with HSeeker, Triplexator, or Bioconductor Triplex —
          adding stability/score columns and live distribution charts so you can compare predicted
          triplex potential across hits.
        </p>
      </section>

      {/* Team */}
      <section>
        <div className="flex items-center gap-2 mb-3">
          <Users size={18} className="text-indigo-500" />
          <h3 className="text-lg font-semibold text-gray-800">Our Team</h3>
        </div>
        <p className="text-sm leading-relaxed mb-4">
          HDNAdb is developed and maintained by the{' '}
          <strong>Georgakopoulos-Soares Lab</strong> at the{' '}
          <strong>University of Texas at Austin</strong>. Our group studies non-B DNA structures,
          repetitive elements, and genome instability — how sequence context shapes chromatin
          architecture and drives mutational processes in health and disease.
        </p>
        <a
          href="https://www.georgakopoulos-soares-lab.com/"
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex items-center gap-2 bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-medium px-4 py-2 rounded-lg transition-colors"
        >
          <ExternalLink size={15} />
          Visit our lab website
        </a>
      </section>

      {/* Citation */}
      <section className="border-t pt-6">
        <h3 className="text-base font-semibold text-gray-800 mb-2">How to cite</h3>
        <p className="text-sm leading-relaxed text-gray-600">
          If you use HDNAdb in your research, please cite:&nbsp;
          <span className="italic">Georgakopoulos-Soares Lab, University of Texas at Austin (2026). HDNAdb — H-DNA Mirror Repeat Database.</span>
        </p>
      </section>

      {/* Contact */}
      <section className="bg-gray-50 rounded-xl p-5 border border-gray-200 text-sm">
        <p className="font-semibold text-gray-700 mb-1">Contact</p>
        <p className="text-gray-600 leading-relaxed">
          For questions, data requests, or collaborations, please reach out via the contact form on our{' '}
          <a
            href="https://www.georgakopoulos-soares-lab.com/"
            target="_blank"
            rel="noopener noreferrer"
            className="text-indigo-600 hover:underline inline-flex items-center gap-1"
          >
            lab website <ExternalLink size={12} />
          </a>
          .
        </p>
      </section>
    </div>
  )
}
