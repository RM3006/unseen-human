{{ config(materialized='table') }}

-- Drug dimension: one row per ChEMBL molecule that appears in clinical_target.
-- drug_name and modality come from ot_drug_molecules; max_phase is the highest
-- clinical stage across all drug-target relationships in clinical_target.

-- Map OT v26.03 string phase categories to numeric max_phase (0-4).
-- Raw categories use underscores (PHASE_3, not PHASE3) and include combined-phase
-- and pre-trial statuses. Combined-phase trials (PHASE_2_3, PHASE_1_2) floor to
-- the lower, definitively-completed phase, while PREAPPROVAL (post-Phase 3
-- NDA/BLA/MAA regulatory submission) maps to 3 because Phase 3 is complete.
-- UNKNOWN maps to NULL, not a guessed number (AGENTS.md invariant 6: no invented
-- data). No ELSE branch: an unrecognised category becomes NULL and the
-- accepted_values test on stg_ot_drugs.max_clinical_stage_raw fails loudly.
WITH drugs_agg AS (
    SELECT
        chembl_id,
        MAX(
            CASE max_clinical_stage_raw
                WHEN 'APPROVAL'      THEN 4
                WHEN 'PREAPPROVAL'   THEN 3
                WHEN 'PHASE_3'       THEN 3
                WHEN 'PHASE_2_3'     THEN 2
                WHEN 'PHASE_2'       THEN 2
                WHEN 'PHASE_1_2'     THEN 1
                WHEN 'PHASE_1'       THEN 1
                WHEN 'EARLY_PHASE_1' THEN 0
                WHEN 'IND'           THEN 0
                WHEN 'PRECLINICAL'   THEN 0
                WHEN 'UNKNOWN'       THEN NULL
            END
        ) AS max_phase
    FROM {{ ref('stg_ot_drugs') }}
    GROUP BY chembl_id
),
molecules AS (
    SELECT * FROM {{ ref('stg_ot_drug_molecules') }}
)

SELECT
    d.chembl_id,
    m.drug_name,
    CAST(d.max_phase AS SMALLINT)             AS max_phase,
    m.modality,
    COALESCE(m.has_been_withdrawn, FALSE)     AS has_been_withdrawn,
    COALESCE(m.has_black_box_warning, FALSE)  AS has_black_box_warning
FROM drugs_agg d
LEFT JOIN molecules m ON d.chembl_id = m.chembl_id
