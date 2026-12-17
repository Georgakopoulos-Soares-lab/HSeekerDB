// src/components/About.tsx
import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { ExternalLink, Dna, Database, Users, BookOpen, Sparkles, FolderTree, Download, BarChart3 } from 'lucide-react'
import { fetchGlobalStats, fetchTaxonomySummary, fetchCoverage, exportAdvanced } from '../api/queries'
import { downloadBlob } from '../api/download'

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
  const { data: coverage } = useQuery({ queryKey: ['coverage'], queryFn: fetchCoverage })

  // Per-domain bulk download — streams a gzipped TSV filtered to one domain.
  const [downloading, setDownloading] = useState<string | null>(null)
  const downloadDomain = async (domain: string) => {
    setDownloading(domain)
    try {
      const blob = await exportAdvanced(
        { taxonomy: [{ rank: 'domain', value: domain, negate: false }] },
        'tsv',
        true,
      )
      downloadBlob(blob, `hseekerdb_${domain.toLowerCase()}.tsv.gz`)
    } finally {
      setDownloading(null)
    }
  }

  const totalAssemblies = (domains ?? []).reduce((s, d) => s + d.assembly_count, 0)

  return (
    <div className="max-w-3xl mx-auto space-y-10 text-gray-700">

      {/* Hero */}
      <div className="flex items-start gap-4 bg-indigo-50 rounded-xl p-6 border border-indigo-100">
        <div className="bg-indigo-100 rounded-lg p-2.5 mt-0.5 shrink-0">
          <Dna size={28} className="text-indigo-600" />
        </div>
        <div>
          <h2 className="text-xl font-bold text-indigo-900 mb-1">HSeekerDB — H-DNA Sequence Database</h2>
          <p className="text-sm leading-relaxed">
            HSeekerDB is an open-access resource cataloguing H-DNA-forming homopurine/homopyrimidine
            mirror-repeat sequences detected genome-wide across all domains of life. It is one of the
            largest curated repositories of non-B DNA loci to date — over 600 million candidate sites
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
          Sites that are exact mirror repeats (100% identity) and entirely purine or pyrimidine are flagged as{' '}
          <strong>perfect repeats</strong>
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

      {/* Coverage statistics table (per-domain) */}
      {coverage && coverage.length > 0 && (
        <section>
          <div className="flex items-center gap-2 mb-3">
            <BarChart3 size={18} className="text-indigo-500" />
            <h3 className="text-lg font-semibold text-gray-800">Coverage statistics</h3>
          </div>
          <p className="text-sm leading-relaxed mb-3">
            Database content by domain of life — assemblies, mirror-repeat sites, perfect repeats
            (exact mirror, 100% purine or pyrimidine), and mean arm length.
          </p>
          <div className="overflow-x-auto rounded-xl border border-gray-200">
            <table className="w-full text-sm">
              <thead className="bg-slate-50 text-gray-500 text-xs uppercase tracking-wide">
                <tr>
                  <th className="text-left font-semibold px-3 py-2">Domain</th>
                  <th className="text-right font-semibold px-3 py-2">Assemblies</th>
                  <th className="text-right font-semibold px-3 py-2">Sites</th>
                  <th className="text-right font-semibold px-3 py-2">Perfect</th>
                  <th className="text-right font-semibold px-3 py-2">Perfect %</th>
                  <th className="text-right font-semibold px-3 py-2">Mean arm (bp)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {coverage.map((c) => (
                  <tr key={c.domain} className="hover:bg-indigo-50/30">
                    <td className="px-3 py-2 font-medium text-gray-700">
                      <span className="inline-flex items-center gap-2">
                        <span className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: DOMAIN_COLORS[c.domain] ?? '#6366f1' }} />
                        {c.domain}
                      </span>
                    </td>
                    <td className="px-3 py-2 text-right tabular-nums text-gray-600">{nf(c.assembly_count)}</td>
                    <td className="px-3 py-2 text-right tabular-nums text-gray-600">{nf(c.total_sites)}</td>
                    <td className="px-3 py-2 text-right tabular-nums text-gray-600">{nf(c.perfect_sites)}</td>
                    <td className="px-3 py-2 text-right tabular-nums text-gray-600">{c.perfect_pct.toFixed(2)}%</td>
                    <td className="px-3 py-2 text-right tabular-nums text-gray-600">{c.arm_length_mean != null ? c.arm_length_mean.toFixed(1) : '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* Bulk downloads (per-domain, streamed) */}
      {coverage && coverage.length > 0 && (
        <section>
          <div className="flex items-center gap-2 mb-3">
            <Download size={18} className="text-indigo-500" />
            <h3 className="text-lg font-semibold text-gray-800">Bulk downloads</h3>
          </div>
          <p className="text-sm leading-relaxed mb-3">
            Download all sites for a domain as a gzipped TSV (16 columns: coordinates, arms,
            spacer, composition, mirror identity, perfect flag). Files stream on demand — no
            pre-packaged dumps. For custom filters, use the Advanced Search → Export tab.
          </p>
          <div className="flex flex-wrap gap-2">
            {coverage.map((c) => (
              <button
                key={c.domain}
                type="button"
                onClick={() => downloadDomain(c.domain)}
                disabled={downloading !== null}
                className="inline-flex items-center gap-2 rounded-lg border border-indigo-200 bg-indigo-50 px-3 py-2 text-sm font-medium text-indigo-700 hover:bg-indigo-100 disabled:opacity-50"
              >
                <Download size={14} className={downloading === c.domain ? 'animate-pulse' : ''} />
                {c.domain}
                <span className="text-xs text-indigo-400">{nf(c.total_sites)} sites</span>
              </button>
            ))}
          </div>
          {downloading && (
            <p className="text-xs text-gray-400 mt-2">Preparing {downloading} export… large domains may take a while.</p>
          )}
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

      {/* Programmatic access */}
      <section>
        <div className="flex items-center gap-2 mb-3">
          <Database size={18} className="text-indigo-500" />
          <h3 className="text-lg font-semibold text-gray-800">Programmatic access</h3>
        </div>
        <p className="text-sm leading-relaxed mb-3">
          Everything in HSeekerDB is available through a documented REST API with
          cursor pagination and streaming bulk export. Browse the interactive{' '}
          <a href="/docs" target="_blank" rel="noopener noreferrer" className="text-indigo-600 hover:underline inline-flex items-center gap-1">
            OpenAPI / Swagger docs <ExternalLink size={12} />
          </a>{' '}
          or copy a request to get started:
        </p>
        <pre className="bg-gray-900 text-gray-100 text-xs rounded-xl p-4 overflow-x-auto">
{`# Per-domain coverage
curl https://hdnadb.com/api/v1/stats/coverage

# Perfect repeats (arm ≥ 20 bp) in a mouse assembly
curl "https://hdnadb.com/api/v1/regions/?assembly=GCA_050437135.1&is_perfect=true&min_arm=20"

# Stream a gzipped BED of every Archaea site
curl -X POST "https://hdnadb.com/api/v1/search/export?fmt=bed&gz=true" \\
  -H "Content-Type: application/json" \\
  -d '{"taxonomy":[{"rank":"domain","value":"Archaea","negate":false}]}'`}
        </pre>
        <p className="text-xs text-gray-400 mt-2">
          More examples (curl, Python client, and a reproducible notebook) are in the{' '}
          <a href="https://github.com/Georgakopoulos-Soares-lab/HSeekerDB/tree/main/examples" target="_blank" rel="noopener noreferrer" className="text-indigo-600 hover:underline inline-flex items-center gap-1">
            examples/ folder <ExternalLink size={11} />
          </a>.
        </p>
      </section>

      {/* HSeeker ecosystem */}
      <section>
        <div className="flex items-center gap-2 mb-3">
          <Sparkles size={18} className="text-indigo-500" />
          <h3 className="text-lg font-semibold text-gray-800">The HSeeker ecosystem</h3>
        </div>
        <p className="text-sm leading-relaxed mb-4">
          HSeekerDB is part of a family of tools for H-DNA discovery. Detect H-DNA in your
          own sequences with the HSeeker web app or Python package, or explore the source.
        </p>
        <div className="grid sm:grid-cols-2 gap-3">
          {[
            { title: 'HSeeker — web app', desc: 'Interactive H-DNA detection on your own sequences', href: 'https://hseeker-production.up.railway.app/' },
            { title: 'hseeker — Python package', desc: 'pip install hseeker — run detection in code', href: 'https://pypi.org/project/hseeker/' },
            { title: 'HSeeker — GitHub', desc: 'The H-DNA / mirror-repeat detection engine', href: 'https://github.com/Georgakopoulos-Soares-lab/HSeeker' },
            { title: 'HSeekerDB — GitHub', desc: 'This database, web app, and REST API', href: 'https://github.com/Georgakopoulos-Soares-lab/HSeekerDB' },
          ].map((l) => (
            <a
              key={l.href}
              href={l.href}
              target="_blank"
              rel="noopener noreferrer"
              className="group flex items-start gap-2 rounded-xl border border-indigo-100 bg-white px-4 py-3 hover:border-indigo-300 hover:bg-indigo-50/40 transition-colors"
            >
              <div className="min-w-0">
                <div className="text-sm font-semibold text-indigo-700 inline-flex items-center gap-1">
                  {l.title} <ExternalLink size={12} className="opacity-60 group-hover:opacity-100" />
                </div>
                <div className="text-xs text-gray-500 mt-0.5">{l.desc}</div>
              </div>
            </a>
          ))}
        </div>
      </section>

      {/* Team */}
      <section>
        <div className="flex items-center gap-2 mb-3">
          <Users size={18} className="text-indigo-500" />
          <h3 className="text-lg font-semibold text-gray-800">Our Team</h3>
        </div>
        <p className="text-sm leading-relaxed mb-4">
          HSeekerDB is developed and maintained by the{' '}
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
          If you use HSeekerDB in your research, please cite:&nbsp;
          <span className="italic">Georgakopoulos-Soares Lab, University of Texas at Austin (2026). HSeekerDB — a database of H-DNA sequences across organismal genomes.</span>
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
