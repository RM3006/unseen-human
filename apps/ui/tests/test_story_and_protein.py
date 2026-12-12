"""Value-checking tests for Story (Page 1), Explore a Protein (Page 2), and Body Map."""

from collections.abc import Iterator
from typing import Any, cast

import duckdb
import pytest

from apps.ui import data, theme
from apps.ui.components import body_map, primitives, structure_3d
from apps.ui.views import protein, story

_STORY_FIXTURE_SQL = """
CREATE TABLE dim_protein (
    uniprot_accession VARCHAR, gene_symbol VARCHAR, protein_name VARCHAR,
    tagline VARCHAR, function_friendly VARCHAR, family_group VARCHAR
);
INSERT INTO dim_protein VALUES
('P00533','EGFR','Epidermal growth factor receptor','cell growth switch',
 'EGFR controls cell division signals.','Enzymes'),
('P51587','BRCA2','Breast cancer type 2 susceptibility protein','DNA repair crew',
 'BRCA2 repairs broken DNA strands.','Intracellular'),
('P04637','TP53','Cellular tumor antigen p53','guardian of the genome',
 'TP53 stops damaged cells from dividing.','Transcription factors'),
('Q99999','NOVEL1','Novel breast protein','emerging target',
 'NOVEL1 is an experimental target.','Enzymes');

CREATE TABLE dim_drug (
    chembl_id VARCHAR, drug_name VARCHAR, max_phase SMALLINT,
    modality VARCHAR, has_been_withdrawn BOOLEAN, has_black_box_warning BOOLEAN
);
INSERT INTO dim_drug VALUES
('CHEMBL939','Gefitinib',4,'Small molecule',FALSE,FALSE),
('CHEMBL222','EarlyInhib',2,'Small molecule',FALSE,FALSE);

CREATE TABLE fact_drug_target_disease (
    chembl_id VARCHAR, uniprot_accession VARCHAR, efo_id VARCHAR,
    target_max_phase SMALLINT, mechanism_of_action VARCHAR, action_type VARCHAR
);
INSERT INTO fact_drug_target_disease VALUES
('CHEMBL939','P00533','EFO_0000305',4,'EGFR inhibitor','INHIBITOR'),
('CHEMBL222','Q99999','EFO_0000305',2,'Novel inhibitor','INHIBITOR');

CREATE TABLE mart_target_prioritization (
    uniprot_accession VARCHAR, gene_symbol VARCHAR, protein_name VARCHAR,
    family_group VARCHAR, efo_id VARCHAR, disease_name VARCHAR,
    therapeutic_area VARCHAR, overall_score DECIMAL(10, 6),
    genetic_score DECIMAL(10, 6), somatic_score DECIMAL(10, 6),
    total_drugs_phase3plus INTEGER, total_drugs_any_phase INTEGER,
    max_drug_phase SMALLINT, top_action_type VARCHAR, top_tissue VARCHAR
);
INSERT INTO mart_target_prioritization VALUES
('P00533','EGFR','Epidermal growth factor receptor','Enzymes','EFO_0000305',
 'breast carcinoma','cancer or benign tumor',0.88,0.25,0.72,1,1,4,'INHIBITOR','placenta'),
('P51587','BRCA2','Breast cancer type 2 susceptibility protein','Intracellular','EFO_0000305',
 'breast carcinoma','cancer or benign tumor',0.95,0.90,0.40,0,0,NULL,NULL,'testis'),
('P04637','TP53','Cellular tumor antigen p53','Transcription factors','EFO_0000305',
 'breast carcinoma','cancer or benign tumor',0.91,0.50,0.95,0,0,NULL,NULL,'bone marrow'),
('Q99999','NOVEL1','Novel breast protein','Enzymes','EFO_0000305',
 'breast carcinoma','cancer or benign tumor',0.60,0.50,0.10,0,1,2,'INHIBITOR','liver');

CREATE TABLE mart_map_points (
    uniprot_accession VARCHAR, gene_symbol VARCHAR, protein_name VARCHAR,
    family_group VARCHAR, umap_x DOUBLE, umap_y DOUBLE, total_drugs_phase3plus INTEGER
);
INSERT INTO mart_map_points VALUES
('P00533','EGFR','Epidermal growth factor receptor','Enzymes',1.0,2.0,1),
('P51587','BRCA2','Breast cancer type 2 susceptibility protein','Intracellular',-1.0,0.5,0),
('P04637','TP53','Cellular tumor antigen p53','Transcription factors',0.5,-1.5,0),
('Q99999','NOVEL1','Novel breast protein','Enzymes',1.2,2.1,0);

CREATE TABLE mart_release_diff (
    diff_type VARCHAR, release_from VARCHAR, release_to VARCHAR, schema_epoch VARCHAR,
    uniprot_accession VARCHAR, chembl_id VARCHAR, drug_name VARCHAR,
    phase_old SMALLINT, phase_new SMALLINT, change_label VARCHAR
);
INSERT INTO mart_release_diff VALUES
('drug_phase_change','25.03','25.09','known_drug','P00533','CHEMBL939',
 'Gefitinib',3,4,'Phase Advanced');
"""


@pytest.fixture
def story_conn() -> Iterator[duckdb.DuckDBPyConnection]:
    connection = duckdb.connect(":memory:")
    connection.execute(_STORY_FIXTURE_SQL)
    yield connection
    connection.close()


def test_story_queries_spotlights_and_real_umap_landmarks(
    story_conn: duckdb.DuckDBPyConnection,
) -> None:
    # 1. Verify proteome drug breakdown counts treated, early-trial, and untapped cleanly.
    bd = data.fetch_proteome_drug_breakdown(story_conn)
    assert bd == {"total_proteins": 4, "treated_ph3plus": 1, "early_trials": 1, "untapped": 2}

    # 2. Verify disease snapshot and landmark selection always include preferred linked protein.
    snap = data.fetch_story_disease_snapshot(story_conn, "EFO_0000305")
    assert snap["total_linked"] == 4
    assert snap["treated_ph3plus"] == 1
    assert snap["early_trials"] == 1
    assert snap["untapped"] == 2

    spots = story.select_disease_spotlights(snap["top_proteins"], preferred_accession="P04637")
    assert len(spots) == 3
    assert "P04637" in {s["uniprot_accession"] for s in spots}
    assert "P00533" in {s["uniprot_accession"] for s in spots}

    # 3. Verify Story Chapter 3 map renders 3 traces obeying editorial Plotly grammar.
    umap_pts = data.fetch_story_umap_points(story_conn)
    fig = story.build_story_map_chart(umap_pts, spots, disease_label="Breast Cancer")
    fig_dict = cast(dict[str, Any], fig.to_dict())  # pyright: ignore[reportUnknownMemberType]
    assert fig_dict["layout"]["paper_bgcolor"] == "rgba(0,0,0,0)"
    assert fig_dict["layout"]["hoverlabel"]["bgcolor"] == theme.CHROME.canvas_bg
    for trace in fig_dict["data"]:
        assert "<extra></extra>" in trace["hovertemplate"]


def test_body_map_aggregation_and_clinical_pipeline(
    story_conn: duckdb.DuckDBPyConnection,
) -> None:
    # 1. Verify HPA tissues map cleanly to organs and systemic regions with < 1 nTPM gated.
    tissues = [
        {"tissue_name": "pancreas", "ntpm": 12500.0},
        {"tissue_name": "cerebral cortex", "ntpm": 45.0},
        {"tissue_name": "skin", "ntpm": 12.0},
        {"tissue_name": "liver", "ntpm": 0.4},
    ]
    regions = body_map.aggregate_body_regions(tissues)
    assert regions["pancreas"].is_primary is True
    assert regions["pancreas"].intensity == 1.0
    assert regions["brain"].max_ntpm == 45.0
    assert regions["skin"].max_ntpm == 12.0
    assert regions["liver"].intensity == 0.0

    svg_html = body_map.build_body_map_html(tissues)
    assert "Pancreas" in svg_html
    assert "Human organ expression map" in svg_html
    assert "Systemic &amp; Surface Tissues" not in svg_html

    # 2. Verify clinical pipeline query, 4-stage ladder, and top-organs chart.
    pipe = data.fetch_disease_clinical_pipeline(story_conn, "P00533", "EFO_0000305")
    assert len(pipe["drugs"]) == 1
    assert pipe["drugs"][0]["matches_disease"] is True
    assert pipe["top_disease_proteins"][0]["uniprot_accession"] == "P51587"
    assert len(pipe["phase_history"]) == 1

    stages = protein.build_clinical_pipeline_stages(pipe["drugs"])
    assert len(stages) == 4
    assert stages[3].stage_label == "Phase 4 (Approved)"
    assert stages[3].is_active is True
    assert stages[3].drug_names == ("Gefitinib",)
    assert protein.phase_display_label(4) == "Phase 4 (Approved)"
    assert protein.phase_display_label(3) == "Phase 3 (Large Trials)"
    assert protein.phase_display_label(2) == "Phase 2 (Proof of Concept)"
    assert protein.phase_display_label(1) == "Phase 1 (Safety)"
    assert protein.phase_display_label(None) == "Untapped (No drug)"

    org_fig = protein.build_top_organs_chart(tissues)
    org_dict = cast(dict[str, Any], org_fig.to_dict())  # pyright: ignore[reportUnknownMemberType]
    assert org_dict["layout"]["xaxis"]["rangemode"] == "tozero"

    # 3. Verify new editorial primitives escape HTML safely.
    payload = "<script>x()</script>"
    for markup in (
        primitives.render_lead_text_html(payload),
        primitives.render_proportional_bar_html(
            payload, [primitives.BarSegment(payload, 1, 100.0, theme.SEMANTIC.drug)]
        ),
        primitives.render_spotlight_grid_html(
            [primitives.SpotlightCard(payload, payload, payload, payload)]
        ),
        primitives.render_clinical_pipeline_html(
            [primitives.PipelineStage(payload, 1, (payload,), True)]
        ),
    ):
        assert "<script>" not in markup
        assert "&lt;script&gt;" in markup

    # 4. Verify 3D AlphaFold viewer uses border-box framing, white canvas, and real pLDDT swatches.
    viewer_html = structure_3d.build_structure_viewer_html("P14735", color_mode="plddt")
    assert "box-sizing: border-box" in viewer_html
    assert f"background: {theme.CHROME.canvas_bg};" in viewer_html
    for swatch_hex in (
        theme.SEMANTIC.plddt_very_high,
        theme.SEMANTIC.plddt_confident,
        theme.SEMANTIC.plddt_low,
        theme.SEMANTIC.plddt_very_low,
    ):
        assert f"background:{swatch_hex}" in viewer_html
    assert "Very high (&gt;90)" in viewer_html
    assert "Very low (&lt;50)" in viewer_html
    assert "does not guarantee a drug pocket" in viewer_html
    assert "intrinsically disordered in isolation" in viewer_html
    assert "best for drug pockets" not in viewer_html

    # 5. Verify graphical Step 2 drill-down builders and HTML escaping.
    med_cards = protein.build_medicine_cards(
        [
            {
                "drug_name": "Gefitinib",
                "target_max_phase": 4,
                "modality": "Small molecule",
                "action_type": "INHIBITOR",
                "has_been_withdrawn": False,
                "has_black_box_warning": True,
            }
        ]
    )
    assert len(med_cards) == 1
    assert med_cards[0].phase == 4
    assert med_cards[0].safety_label == "Black-Box Warning"
    med_html = primitives.render_medicine_grid_html(med_cards)
    assert "Gefitinib" in med_html
    assert "Black-Box Warning" in med_html

    dis_fig = protein.build_disease_area_chart(
        [
            {
                "disease_name": "breast carcinoma",
                "overall_score": 0.88,
                "therapeutic_area": "cancer",
            },
            {
                "disease_name": "lung disease",
                "overall_score": 0.55,
                "therapeutic_area": "respiratory",
            },
        ]
    )
    dis_dict = cast(dict[str, Any], dis_fig.to_dict())  # pyright: ignore[reportUnknownMemberType]
    assert dis_dict["layout"]["paper_bgcolor"] == "rgba(0,0,0,0)"
    assert dis_dict["data"][0]["marker"]["color"] == theme.SEMANTIC.disease
    assert dis_dict["data"][1]["marker"]["color"] == theme.SEMANTIC.scale_risk_mid
    assert "<extra></extra>" in dis_dict["data"][0]["hovertemplate"]

    organ_rows = protein.build_organ_meter_rows(tissues, selected_tissue="pancreas")
    assert organ_rows[0].tag_label == "High"
    assert organ_rows[0].fill_pct == pytest.approx(100.0)
    assert organ_rows[0].is_highlighted is True
    assert organ_rows[1].is_highlighted is False
    assert organ_rows[-1].tag_label == "Not detected"
    meter_html = primitives.render_meter_grid_html(organ_rows, columns=3)
    assert "Pancreas" in meter_html
    assert "<script>" not in primitives.render_meter_grid_html(
        [primitives.MeterRow(payload, payload, 50.0, theme.SEMANTIC.disease, payload)]
    )

    # 6. Verify body silhouette highlight dims other organs and uses matching tier color.
    hl_svg = body_map.build_body_map_html(tissues, selected_tissue="pancreas")
    assert "Highlighted: Pancreas" in hl_svg
    assert 'opacity="0.32"' in hl_svg
    assert theme.SEMANTIC.protein in hl_svg

    hl_chart = protein.build_top_organs_chart(tissues, selected_tissue="pancreas")
    hl_dict = cast(dict[str, Any], hl_chart.to_dict())  # pyright: ignore[reportUnknownMemberType]
    assert 1.0 in hl_dict["data"][0]["marker"]["opacity"]
    assert 0.35 in hl_dict["data"][0]["marker"]["opacity"]
