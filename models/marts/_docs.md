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
