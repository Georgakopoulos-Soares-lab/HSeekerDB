// src/components/About.tsx
import { ExternalLink, Dna, Database, Users, BookOpen } from 'lucide-react'

export default function About() {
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
            HDNAdb is a comprehensive, open-access resource cataloguing H-DNA-forming mirror repeat sequences
            detected across a large collection of eukaryotic genomes. The database currently hosts{' '}
            <strong>~89 million genomic sites</strong> spanning <strong>~144,000 assemblies</strong>,
            making it one of the largest curated repositories of non-B DNA loci to date.
          </p>
        </div>
      </div>

      {/* What is H-DNA */}
      <section>
        <div className="flex items-center gap-2 mb-3">
          <BookOpen size={18} className="text-indigo-500" />
          <h3 className="text-lg font-semibold text-gray-800">What is H-DNA?</h3>
        </div>
        <p className="text-sm leading-relaxed mb-3">
          H-DNA (also called intramolecular triplex DNA) is a non-canonical nucleic acid structure that forms
          at mirror-symmetric purine/pyrimidine sequences under superhelical stress. One strand of the mirror
          repeat folds back and pairs with the major groove of the adjacent duplex, creating a triplex region
          flanked by a single-stranded loop.
        </p>
        <p className="text-sm leading-relaxed">
          H-DNA-forming sequences are associated with genomic instability, transcriptional regulation, and
          disease-related mutations. They are particularly enriched near gene promoters and fragile sites,
          suggesting functional roles beyond structural curiosity.
        </p>
      </section>

      {/* Database content */}
      <section>
        <div className="flex items-center gap-2 mb-3">
          <Database size={18} className="text-indigo-500" />
          <h3 className="text-lg font-semibold text-gray-800">Database Content &amp; Features</h3>
        </div>
        <ul className="text-sm leading-relaxed list-disc list-inside space-y-1.5">
          <li>Mirror repeat arm sequences, spacer sequences, and full sequence context for every locus</li>
          <li>Per-site H-DNA classification label derived from GA, GT, and AT dinucleotide composition</li>
          <li>Assembly-level metadata (organism, taxonomy, assembly quality metrics) sourced from NCBI Datasets</li>
          <li>Pre-computed density windows at 1 kb, 100 kb, and 1 Mb resolution for heatmap visualisation</li>
          <li>Advanced multi-field search, motif frequency analysis, and flexible data export (TSV, BED, FASTA)</li>
        </ul>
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
          <strong>University of Texas at Austin</strong>. Our group focuses on non-B DNA structures,
          repetitive elements, and genome instability, studying how sequence context shapes chromatin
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
