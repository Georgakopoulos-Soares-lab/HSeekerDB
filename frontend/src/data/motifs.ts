// src/data/motifs.ts
// Curated DNA motif catalog for one-click "contains" filters in the search UIs.
// Each entry: { name, seq }. Grouped for the preset picker.

export interface MotifPreset {
  name: string
  seq: string
}

export interface MotifGroup {
  label: string
  motifs: MotifPreset[]
}

// Promoter / regulatory / processing motifs (functional elements).
const FUNCTIONAL: MotifPreset[] = [
  { name: 'TATA_box', seq: 'TATAAA' },
  { name: 'GC_box', seq: 'GGGCGG' },
  { name: 'CCAAT_box', seq: 'CCAAT' },
  { name: 'CRE', seq: 'TGACGTCA' },
  { name: 'E_box_canonical', seq: 'CACGTG' },
  { name: 'AP1_site', seq: 'TGACTCA' },
  { name: 'NFkB_site', seq: 'GGGACTTTCC' },
  { name: 'STAT3_site', seq: 'TTCCGGGAA' },
  { name: 'OCT4_site', seq: 'ATGCAAAT' },
  { name: 'E2F_site', seq: 'TTTCCCGC' },
  { name: 'Ets_binding_core', seq: 'CCGGAAGT' },
  { name: 'polyA_signal', seq: 'AATAAA' },
  { name: 'alt_polyA_signal', seq: 'ATTAAA' },
  { name: 'polyA_variant_AATACA', seq: 'AATACA' },
  { name: 'polyA_variant_GATAAA', seq: 'GATAAA' },
  { name: 'polyA_variant_AATAGA', seq: 'AATAGA' },
  { name: 'polyA_variant_AATGAA', seq: 'AATGAA' },
  { name: 'ARE_mRNA_stability', seq: 'ATTTAT' },
  { name: 'splice_donor_like', seq: 'GTAGT' },
  { name: 'splice_acceptor_like', seq: 'CAGG' },
  { name: 'Kozak_like_core', seq: 'ACCATGG' },
  { name: 'Shine_Dalgarno', seq: 'AGGAGG' },
  { name: 'Pribnow_box', seq: 'TATAAT' },
  { name: 'minus35_sigma70', seq: 'TTGACA' },
  { name: 'CpG', seq: 'CG' },
]

// Type-II restriction endonuclease recognition sites.
const RESTRICTION: MotifPreset[] = [
  { name: 'EcoRI', seq: 'GAATTC' },
  { name: 'BamHI', seq: 'GGATCC' },
  { name: 'HindIII', seq: 'AAGCTT' },
  { name: 'NotI', seq: 'GCGGCCGC' },
  { name: 'XhoI', seq: 'CTCGAG' },
  { name: 'XbaI', seq: 'TCTAGA' },
  { name: 'SpeI', seq: 'ACTAGT' },
  { name: 'NheI', seq: 'GCTAGC' },
  { name: 'PstI', seq: 'CTGCAG' },
  { name: 'KpnI', seq: 'GGTACC' },
  { name: 'SacI', seq: 'GAGCTC' },
  { name: 'SalI', seq: 'GTCGAC' },
  { name: 'SmaI', seq: 'CCCGGG' },
  { name: 'MluI', seq: 'ACGCGT' },
  { name: 'AgeI', seq: 'ACCGGT' },
  { name: 'BglII', seq: 'AGATCT' },
  { name: 'AatII', seq: 'GACGTC' },
  { name: 'AccI', seq: 'GTATAC' },
  { name: 'AflII', seq: 'CTTAAG' },
  { name: 'AscI', seq: 'GGCGCGCC' },
  { name: 'AvrII', seq: 'CCTAGG' },
  { name: 'BclI', seq: 'TGATCA' },
  { name: 'BsiWI', seq: 'CGTACG' },
  { name: 'BspHI', seq: 'TCATGA' },
  { name: 'BsrGI', seq: 'TGTACA' },
  { name: 'BssHII', seq: 'GCGCGC' },
  { name: 'ClaI', seq: 'ATCGAT' },
  { name: 'DraI', seq: 'TTTAAA' },
  { name: 'EcoRV', seq: 'GATATC' },
  { name: 'FseI', seq: 'GGCCGGCC' },
  { name: 'HpaI', seq: 'GTTAAC' },
  { name: 'MfeI', seq: 'CAATTG' },
  { name: 'NcoI', seq: 'CCATGG' },
  { name: 'NdeI', seq: 'CATATG' },
  { name: 'NruI', seq: 'TCGCGA' },
  { name: 'PacI', seq: 'TTAATTAA' },
  { name: 'PmeI', seq: 'GTTTAAAC' },
  { name: 'PvuII', seq: 'CAGCTG' },
  { name: 'SbfI', seq: 'CCTGCAGG' },
  { name: 'ScaI', seq: 'AGTACT' },
  { name: 'SnaBI', seq: 'TACGTA' },
  { name: 'SspI', seq: 'AATATT' },
  { name: 'StuI', seq: 'AGGCCT' },
  { name: 'SwaI', seq: 'ATTTAAAT' },
  { name: 'AluI', seq: 'AGCT' },
  { name: 'HaeIII', seq: 'GGCC' },
  { name: 'MseI', seq: 'TTAA' },
  { name: 'MspI', seq: 'CCGG' },
  { name: 'RsaI', seq: 'GTAC' },
  { name: 'TaqI', seq: 'TCGA' },
]

export const MOTIF_GROUPS: MotifGroup[] = [
  { label: 'Common functional motifs', motifs: FUNCTIONAL },
  { label: 'Common restriction sites', motifs: RESTRICTION },
]
