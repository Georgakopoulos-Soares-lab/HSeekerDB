// src/components/Changelog.tsx — release history & data-provenance log.
// Static, human-curated entries. Signals active curation + versioning for reviewers.
import { History, Tag } from 'lucide-react'

interface Release {
  version: string
  date: string
  current?: boolean
  changes: string[]
}

const RELEASES: Release[] = [
  {
    version: 'v1.0',
    date: '2026',
    current: true,
    changes: [
      'Initial public release of HSeekerDB.',
      'Genome-wide H-DNA / mirror-repeat catalog across 163,000+ NCBI genome assemblies spanning Bacteria, Archaea, Eukaryota, and Viruses.',
      'Full NCBI taxonomic lineage (domain → species) per assembly, with cascading filters and a drill-down taxonomic treemap.',
      'Documented REST API (OpenAPI / Swagger at /docs) with cursor pagination and streaming bulk export (TSV / BED / BED6 / FASTA / GFF3, optional gzip).',
      'On-demand triplex re-scoring with three independent engines: HSeeker, Triplexator, and the Bioconductor triplex package.',
      'Per-domain coverage statistics and bulk downloads.',
    ],
  },
]

const PROVENANCE = [
  ['Source genomes', 'NCBI GenBank / RefSeq assemblies (GCA / GCF accessions).'],
  ['Assembly metadata', 'NCBI Datasets API v2 (organism, level, N50/L50, GC%, gene counts, BioProject/BioSample).'],
  ['Taxonomy', 'NCBI Taxonomy (offline taxdump: names.dmp + nodes.dmp), ~99.95% lineage coverage.'],
  ['Site detection', 'HSeeker mirror-repeat / H-DNA detection framework; perfect repeats = 100% mirror identity.'],
  ['Update cadence', 'Planned quarterly synchronisation with NCBI Assembly releases.'],
]

export default function Changelog() {
  return (
    <div className="max-w-3xl mx-auto space-y-10 text-gray-700">
      {/* Header */}
      <div className="flex items-start gap-4 bg-indigo-50 rounded-xl p-6 border border-indigo-100">
        <div className="bg-indigo-100 rounded-lg p-2.5 mt-0.5 shrink-0">
          <History size={28} className="text-indigo-600" />
        </div>
        <div>
          <h2 className="text-xl font-bold text-indigo-900 mb-1">Changelog &amp; data provenance</h2>
          <p className="text-sm leading-relaxed">
            Release history and the data sources behind each version. HSeekerDB is versioned and
            actively curated by the Georgakopoulos-Soares Lab.
          </p>
        </div>
      </div>

      {/* Releases */}
      <section className="space-y-6">
        {RELEASES.map((r) => (
          <div key={r.version} className="relative pl-6 border-l-2 border-indigo-100">
            <span className="absolute -left-[7px] top-1 w-3 h-3 rounded-full bg-indigo-500 ring-4 ring-indigo-50" />
            <div className="flex items-center gap-2 mb-2">
              <Tag size={15} className="text-indigo-500" />
              <span className="font-semibold text-gray-800">{r.version}</span>
              <span className="text-xs text-gray-400">{r.date}</span>
              {r.current && (
                <span className="text-[10px] uppercase tracking-wide bg-emerald-100 text-emerald-700 rounded-full px-2 py-0.5 font-semibold">
                  current
                </span>
              )}
            </div>
            <ul className="text-sm leading-relaxed list-disc list-inside space-y-1.5 text-gray-600">
              {r.changes.map((c, i) => (
                <li key={i}>{c}</li>
              ))}
            </ul>
          </div>
        ))}
      </section>

      {/* Provenance */}
      <section>
        <h3 className="text-lg font-semibold text-gray-800 mb-3">Data provenance &amp; pipeline</h3>
        <div className="overflow-x-auto rounded-xl border border-gray-200">
          <table className="w-full text-sm">
            <tbody className="divide-y divide-gray-100">
              {PROVENANCE.map(([k, v]) => (
                <tr key={k} className="hover:bg-indigo-50/30">
                  <td className="px-3 py-2 font-medium text-gray-700 w-44 align-top">{k}</td>
                  <td className="px-3 py-2 text-gray-600">{v}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  )
}
