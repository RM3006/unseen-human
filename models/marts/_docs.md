{% docs __overview__ %}
# Unseen Human — dbt project

Interactive multi-omics warehouse of ~20,400 reviewed human proteins, joined from UniProt, STRING-DB,
the Human Protein Atlas, Open Targets, ChEMBL, gnomAD, Reactome, and ClinVar on a single key:
`uniprot_accession`. This project transforms Bronze Iceberg/Parquet (landed in Cloudflare R2 by a
Dagster pipeline) into the Gold star schema that powers the
[live Streamlit app](https://unseen-human-cxdt7afhsqpf6ydmkjdezb.streamlit.app/).

**Layout**

- `staging/` — one view per source, 1:1 with the Bronze Parquet/Iceberg table it reads.
- `marts/` — the Gold star schema: 3 dimensions (`dim_protein`, `dim_disease`, `dim_drug`), 10 fact tables, and 7 pre-joined serving marts (20 Gold tables total).
- `snapshots/` — SCD Type 2 history tables across Open Targets releases (`snap_drug_target_phase`, `snap_disease_evidence`).
- `seeds/` — the 100-protein editorial CSV, the amino-acid glossary, and the HPA family-group lookup.
- `analyses/` — the canonical story-card query, mirrored in the Streamlit app (`apps/ui/data.py`).

**Where to start**: `dim_protein` is the anchor table every fact table joins to. Open
its page and follow the lineage graph to see how the eight sources fan into it.

Source-by-source detail (URLs, license, refresh cadence, gotchas) lives in
[`docs/data_source_manifest.md`](https://github.com/RM3006/unseen-human/blob/main/docs/data_source_manifest.md);
design rationale lives in
[`ARCHITECTURE.md`](https://github.com/RM3006/unseen-human/blob/main/ARCHITECTURE.md).

**Scope & non-clinical boundary**: Unseen Human is strictly a preclinical target-discovery
and educational research workbench built on public databases; it is not intended for
clinical diagnosis, patient variant interpretation, or medical advice.

**About the numbers on this site**: this site is generated from CI's zero-row Bronze
fixtures, not the production warehouse, so no MotherDuck credentials are ever loaded
into the workflow that publishes it. Column names, types, descriptions, and lineage
are accurate; row counts and the catalog's sample data are not — production holds
20,429 reviewed human proteins, not 0.
{% enddocs %}

{% docs uniprot_accession %}
UniProt primary accession (e.g. `P01308`) — the single join key across every source
in Unseen Human. Never gene symbol: symbols are many-to-many with accessions and drift
across releases, while accessions are stable (AGENTS.md invariant 2).
{% enddocs %}

{% docs efo_id %}
Experimental Factor Ontology (EFO) disease/phenotype ID from Open Targets (e.g.
`EFO_0001359`) — primary key of `dim_disease` and the join key for every disease
association in Unseen Human.
{% enddocs %}

{% docs chembl_id %}
ChEMBL molecule ID (e.g. `CHEMBL1201631`) — primary key of `dim_drug` and the join
key for every drug association in Unseen Human.
{% enddocs %}

{% docs ensembl_gene_id %}
Ensembl human gene ID (e.g. `ENSG00000254647`) — Open Targets' native target key.
Resolved to `uniprot_accession` via `stg_ot_targets.proteinIds` before joining
anything else in Unseen Human; not used as a cross-mart join key itself, since a small
number of UniProt accessions (paralog families such as histones and HLA) map to
multiple Ensembl gene IDs.
{% enddocs %}

{% docs precursor_sequence %}
UniProt canonical sequence represents the unprocessed precursor polypeptide (including
signal peptides and propeptides; e.g., `P01308` Insulin is the 110 aa preproinsulin, not
the 51 aa mature hormone). Sequence lengths, amino-acid compositions, and `protein_pos`
variant coordinates are all in canonical precursor coordinates.
{% enddocs %}

{% docs loeuf_score %}
gnomAD v4.1 Loss-of-function Observed/Expected Upper bound Fraction (LOEUF). **Lower values
indicate stronger evolutionary intolerance to heterozygous loss-of-function** (gnomAD v4.1
`< 0.6` marks strong constraint). Useful as a systemic safety risk flag, not a binary veto;
high LOEUF does not guarantee clinical safety (misses paralog compensation, late-onset
effects, and acute physiological liabilities).
{% enddocs %}

{% docs pli_score %}
gnomAD v4.1 probability of loss-of-function intolerance (pLI) in `[0, 1]`. **Higher values
indicate stronger evolutionary constraint** against heterozygous LoF variants.
{% enddocs %}

{% docs mis_z_score %}
gnomAD v4.1 missense constraint Z-score. **Higher positive values indicate stronger
depletion of missense variants** relative to neutral expectation.
{% enddocs %}

{% docs esm2_llr %}
Zero-shot ESM-2 masked-marginal log-likelihood ratio (`log P(alt) - log P(ref)`). **More
negative values predict stronger evolutionary deleteriousness.** Because evolutionary
conservation primarily tracks loss-of-function intolerance, zero-shot LLR detects LoF
pathogenicity substantially better than gain-of-function / activating mutations.
{% enddocs %}

{% docs median_pchembl %}
Median ChEMBL pChEMBL (`-log10(molar potency)` across `IC50`, `Ki`, `Kd`, or `EC50`).
**Higher values indicate stronger potency** (`6.0 = 1 uM`, `7.0 = 100 nM`, `9.0 = 1 nM`).
Never compare `median_pchembl` directly across different `standard_type` or `assay_type`
(`B` biochemical vs `F` cellular) strata.
{% enddocs %}

{% docs string_combined_score %}
STRING-DB functional association confidence score (`0-1000`, pre-filtered to `>= 700`).
Aggregates co-expression, text-mining, pathways, and experiments — **functional association
does not imply direct physical binding** unless `is_physical_interaction = TRUE`.
{% enddocs %}

{% docs chembl_scope %}
Scoped strictly to human `SINGLE PROTEIN` targets in ChEMBL (excludes heteromeric complexes
such as GABA-A receptors, integrins, proteasome, and multi-subunit ion channels), filtered
upstream to `standard_relation = '='`, `confidence_score >= 8`,
`data_validity_comment IS NULL`, and `potential_duplicate = 0`.
{% enddocs %}

{% docs homology_transfer_caveat %}
Homology-based hypothesis generation only — **not** pocket-level druggability or direct
ligand transfer. Global ESM-2 similarity plus a shared Pfam domain cannot guarantee a
conserved binding site (paralogs diverge at pocket residues and include catalytically
inactive pseudokinases; `was_truncated` flags 1,022-aa N-terminal truncation), and genetic
disease association alone does not establish Gain-of-Function vs. Loss-of-Function
therapeutic directionality.
{% enddocs %}
