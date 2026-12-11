# Unseen Human

[![CI](https://github.com/RM3006/unseen-human/actions/workflows/ci.yml/badge.svg)](https://github.com/RM3006/unseen-human/actions/workflows/ci.yml)
[![dbt docs](https://github.com/RM3006/unseen-human/actions/workflows/dbt-docs.yml/badge.svg)](https://github.com/RM3006/unseen-human/actions/workflows/dbt-docs.yml)

**Mapping the ~20,400 proteins that build the human body: what they do, where they work, which diseases they drive, and which ones have medicines.**

[Architecture](./ARCHITECTURE.md) · [v2 Plan](./docs/v2_revamp_plan.md) · [Setup](./SETUP.md) · [dbt docs](https://rm3006.github.io/unseen-human/) · **Status**: v1 + v2 complete (Production)

Live dashboard: **[Unseen Human (Streamlit Cloud)](https://unseen-human-cxdt7afhsqpf6ydmkjdezb.streamlit.app/)** — runs on a \$0/month free-tier stack.

---

## About the project

Unseen Human turns public biomedical records into an interactive guide to every known human protein. It shows what each protein does in plain English, its 3D shape, which organs and tissues it works in, which diseases it is linked to, and whether approved medicines or clinical trials already target it.

The data comes from eight open scientific databases — including UniProt, Human Protein Atlas, Open Targets, ChEMBL, gnomAD, Reactome, STRING, and ClinVar — joined cleanly by protein identifier. An automated pipeline checks the records, runs protein AI models to map similarities and score genetic variants, and publishes compact files to the hosted app at zero ongoing hosting cost.

The app is built for two audiences. Anyone curious about human biology and medicine can start with the guided story and plain-English protein profiles. Researchers and engineers can jump into the full 20,400-protein map, target prioritization tools, AI benchmarks, and column-level data lineage.

## What the dashboard shows

| Page | Content |
|---|---|
| **Story** | Plain-English introduction to the human proteome, the gap between disease-linked proteins and existing medicines, and spotlight proteins on the full map |
| **Explore a Protein** | 5-step profile for any of the ~20,400 human proteins: plain-English role, interactive 3D AlphaFold shape, organ activity on a body silhouette, linked diseases, and medicines or clinical trials |
| **Proteome Map** | Interactive 2D map of all ~20,400 proteins grouped by sequence similarity, with color overlays (drug readiness, clinical phase, protein family, organ focus, cell location) and a neighborhood inspector |
| **Expert Lab** | Technical workspace for researchers: weighted target prioritizer, AI druggability transfer and ClinVar variant benchmarks, and an Open Targets release tracker |

## Tech stack

| Layer | Tool |
|---|---|
| Language | Python 3.11+ |
| Package manager | `uv` |
| Linter / type checker | `ruff` / `pyright` (strict) |
| Orchestration | Dagster (`dagster-dbt`, sensors, `AssetChecks`) |
| Bronze Lakehouse | Apache Iceberg (`PyIceberg` on Cloudflare R2 Data Catalog) |
| Warehouse & Snapshots | MotherDuck (cloud DuckDB `1.5.2`) + `dbt-duckdb` |
| Public UI Serving | Cloudflare R2 Gold Parquet (`v2/`) + in-process DuckDB (`400MB` cap) |
| ML compute | Modal (serverless GPU, A10G) |
| Protein language model | ESM-2 `t33_650M` (Hugging Face) |
| UI | Streamlit (Community Cloud; `DATA_BACKEND=motherduck` dev toggle) |
| Infrastructure-as-Code | OpenTofu (`aws` + `cloudflare` providers) |
| LLM batch rewrites & eval | Claude Haiku 5.5 (`claude-haiku-5-5`, Anthropic Batch API + Tool Use) |

## Architecture

```mermaid
flowchart LR
    subgraph Sources["Public data sources (8)"]
        UP[UniProt & HPA]
        ST[STRING-DB v12]
        OT[Open Targets 25.03–26.03]
        CH[ChEMBL 37]
        GN[gnomAD v4.1, Reactome & ClinVar]
    end
    subgraph Bronze["Bronze Lakehouse"]
        ICE[(Cloudflare R2 Data Catalog<br/>Apache Iceberg)]
    end
    subgraph Transform["Warehouse & Compute (Dagster + dbt)"]
        SYNC[Local DuckDB bridge<br/>bronze_sync]
        STG[dbt Staging Views]
        ESM[Modal ESM-2 + UMAP,<br/>Neighbors & ClinVar LLR]
        LLM[Claude Haiku 5.5 Batch<br/>+ 200-Protein Eval]
        MD[(MotherDuck Gold<br/>Star Schema & SCD2)]
    end
    subgraph Serve["$0 Public Serving"]
        R2S[(Cloudflare R2<br/>atlas-serving/v2 Parquet)]
        DUCK[In-Process DuckDB<br/>400 MB cap]
        UI[Streamlit UI]
    end

    Sources -->|PyIceberg| ICE --> SYNC --> MD
    MD --> STG
    STG --> ESM --> MD
    STG --> LLM --> MD
    STG --> MD
    MD -->|export_serving_marts| R2S --> DUCK --> UI
```

See [ARCHITECTURE.md](./ARCHITECTURE.md) for design decisions, trade-offs, and verified storage/row metrics.

## Data sources

All eight active sources are public, permissively licensed, and joined strictly on `uniprot_accession`.

| Source | Provides | License |
|---|---|---|
| [UniProt](https://www.uniprot.org/) (`2026_01`) | Reviewed human proteins, sequences, function text, cross-references | CC-BY 4.0 |
| [STRING-DB](https://string-db.org/) (`v12.0`) | High-confidence protein-protein interactions (`combined_score >= 700`) | CC-BY 4.0 |
| [Human Protein Atlas](https://www.proteinatlas.org/) (`v24`) | Subcellular localization, protein classes, consensus RNA expression (`nTPM` & Tau) | CC-BY-SA 3.0 |
| [Open Targets](https://platform.opentargets.org/) (`25.03`–`26.03`) | Disease EFO hierarchy, multi-channel evidence, clinical drugs, MoA, tractability, safety | CC0 |
| [ChEMBL](https://www.ebi.ac.uk/chembl/) (`v37`) | Quantitative human single-protein bioactivity (`pchembl_value`, `IC50`/`Ki`) & target IDs | CC-BY-SA 3.0 |
| [gnomAD](https://gnomad.broadinstitute.org/) (`v4.1`) | Gene constraint metrics (`LOEUF`, `pLI`, `mis_z`) preferring MANE Select transcripts | ODbL / CC-BY 4.0 |
| [Reactome](https://reactome.org/) | Human protein-to-pathway memberships (`UniProt2Reactome_All_Levels`) | CC0 |
| [ClinVar](https://www.ncbi.nlm.nih.gov/clinvar/) (`2026-11-30`) | Coordinate-verified GRCh38 missense pathogenic/benign variants (`201,916` rows) | Public domain |

See [docs/data_source_manifest.md](./docs/data_source_manifest.md) for schemas, join keys, gotchas, and refresh instructions, or the [dbt docs site](https://rm3006.github.io/unseen-human/) for column-level lineage.

## Project structure

```
.
├── AGENTS.md                                # AI agent invariants and dev conventions
├── README.md                                # this file
├── ARCHITECTURE.md                          # technical design, ADRs, verified boundaries
├── SETUP.md                                 # prerequisites, accounts, env vars
├── LICENSE                                  # MIT (code)
├── docs/
│   ├── v2_revamp_plan.md                    # active v2 roadmap (Phases 1–5 complete)
│   ├── curation_list.md                     # 100 hand-curated proteins
│   └── data_source_manifest.md              # sources, fields, joins, schemas, refresh
├── infra/                                   # OpenTofu modules (R2 + R2 Data Catalog buckets)
├── pipelines/                               # Dagster project
│   └── unseen_human/                        # importable package (`import unseen_human`)
│       ├── definitions.py                   # Dagster Definitions (assets, checks, sensor)
│       ├── sensors.py                       # upstream UniProt + Open Targets release sensor
│       ├── release_check.py                 # lightweight HTTP release detector & CLI
│       ├── logging.py                       # project logger
│       ├── assets/ingest/                   # Iceberg ingest modules (8 biological sources)
│       ├── assets/warehouse/                # bronze_sync.py, dbt_assets.py, serving_export.py
│       ├── assets/checks.py                 # Iceberg snapshot & Gold quality AssetChecks
│       ├── assets/llm/                      # Claude Haiku 5.5 batch rewrites & 200-protein eval
│       ├── assets/ml/                       # ESM-2 Modal inference, UMAP, neighbors, ClinVar LLR
│       ├── resources/                       # IcebergResource, R2Resource, IterBytesIO
│       └── tests/                           # 165-test unit/integration pytest suite across pipelines & UI
├── models/                                  # dbt project (sources, staging, snapshots, marts, tests)
├── apps/
│   └── ui/                                  # Streamlit app + R2 Parquet/MotherDuck serving adapter
├── scripts/                                 # check.py verification gate & Windows dbt_cli.cmd wrapper
├── .github/workflows/                       # CI, dbt-docs GitHub Pages, monthly release check, keep-alive, heartbeat
├── pyproject.toml
└── .env.example
```

## Quickstart

Prerequisites (accounts, tokens, local tools) are listed in [SETUP.md](./SETUP.md). Copy `.env.example` to `.env.local`, fill in your secrets, then:

```bash
uv sync                         # create the venv + install locked deps
uv run python scripts/check.py  # full gate: ruff, pyright, pytest (165 tests), dbt ci (329 checks)

# Provision R2 buckets and R2 Data Catalog (reads creds via TF_VAR_* / Cloudflare env)
tofu -chdir=infra init
tofu -chdir=infra apply

# Materialize an ingest + sync asset into R2 Iceberg & MotherDuck
uv run dagster asset materialize --select uniprot_human_reviewed_raw,bronze/uniprot -m unseen_human.definitions

# Launch the local Dagster UI
uv run dagster dev -m unseen_human.definitions
```

## Status

**v1 + v2 complete (Production)** — [live demo](https://unseen-human-cxdt7afhsqpf6ydmkjdezb.streamlit.app/) · **20,429** live reviewed proteins · **1,377,513** ChEMBL bioactivity aggregates · **201,916** ClinVar missense variants (`0.9101` ESM-2 AUROC) · **730.0 MiB** MotherDuck + **280.49 MiB** R2 (**1,010.49 MiB** / **0.99 GiB** total, < 3 GB budget).

- [x] v1 Parts 1–9 — Foundation, core sources, dbt warehouse, ESM-2 + UMAP + neighbors, LLM rewrites, Streamlit UI, AA composition, deploy
- [x] v2 Phase 1 — DE Foundation: R2 Data Catalog (Apache Iceberg Bronze), unified `dagster-dbt`, `bronze_sync`, R2 Gold Parquet serving export + adapter
- [x] v2 Phase 2 — Life Science Expansion: HPA quantitative RNA tissues + Tau, gnomAD v4.1, Reactome, ChEMBL 37, Open Targets MoA/datasource/tractability/safety + 3-release SCD2 snapshots, `mart_target_prioritization`, `mart_map_points`
- [x] v2 Phase 3 — Applied AI & Bioinformatics (ClinVar missense + ESM-2 zero-shot `0.9101` ROC-AUC, `mart_druggability_transfer`, `claude-haiku-5-5` Tool Use + 200-protein eval) + Phase 3.5 scientific remediation
- [x] v2 Phase 4 — Streamlit Multi-Page Workbench Overhaul (`st.navigation` across Story, Explore a Protein with 3D AlphaFold & organ body map, Proteome Map, and Expert Lab)
- [x] v2 Phase 5 — Operational Polish & Portfolio Packaging (monthly release-check GitHub issue workflow, live Streamlit & dbt docs verification, final docs refresh)

## License

Code: [MIT](./LICENSE).

Data attribution to UniProt, STRING-DB, Human Protein Atlas, Open Targets, ChEMBL, gnomAD, Reactome, and ClinVar under their respective licenses.
