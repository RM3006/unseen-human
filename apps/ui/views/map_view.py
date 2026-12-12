"""Page 3: Proteome Map (20,429-protein ESM-2 UMAP Explorer).

Visual-first editorial layout:
1 clean control tray (tinted surface with white inputs) -> 4 white-outlined KPI cards ->
Borderless WebGL UMAP beside a unified Legend and Plain-English Guide side panel ->
Approachable Neighborhood Inspector (lasso/box, 10 presets, or protein-centered
k-nearest neighbors with user-controlled neighborhood size and full-width Slate Blue
bar chart with inline labels) -> Protein table with Associated Diseases, Active
Organs, hover tooltips, and column glossary.
"""

import math
from collections import Counter
from collections.abc import Mapping, Sequence
from typing import Any, cast

import plotly.graph_objects as go  # pyright: ignore[reportMissingTypeStubs]
import streamlit as st

from apps.ui import data, enrichment, state, theme
from apps.ui.components import primitives

_COLOR_BY_OPTIONS: tuple[str, ...] = (
    "Small-Molecule Readiness",
    "Antibody Readiness",
    "Clinical Drug Phase",
    "Protein Family",
    "Top Reactome Pathway",
    "Organ Focus (HPA Tau)",
    "Gene Tolerance (LOEUF)",
    "Cell Location (HPA IF)",
)

_SCOPE_OPTIONS: tuple[str, ...] = (
    "All Proteins",
    "Drugged (Phase 3-4)",
    "Untapped (Phase 0-1-2)",
)

_ENRICH_AXIS_OPTIONS: tuple[str, ...] = (
    "Reactome Pathway",
    "Protein Family",
    "Small-Molecule Readiness",
    "Antibody Readiness",
)
_ENRICH_AXIS_FIELD: dict[str, str] = {
    "Reactome Pathway": "top_pathway_name",
    "Protein Family": "family_group",
    "Small-Molecule Readiness": "sm_tractability_tier",
    "Antibody Readiness": "ab_tractability_tier",
}

_PRESET_CLUSTERS: tuple[str, ...] = (
    "None (use lasso/box or protein search)",
    "Enzymes",
    "Receptors",
    "Ion channels",
    "Transporters",
    "Transcription factors",
    "Secreted",
    "Drugged (Phase 3-4) Targets",
    "Untapped Small-Molecule Candidates",
    "Organ-Specific Proteins (Tau >= 0.85)",
    "Essential Genes (LOEUF < 0.35)",
)

_TABLE_METRIC_GLOSSARY: tuple[primitives.LegendGuideItem, ...] = (
    primitives.LegendGuideItem(
        "Small-Molecule Readiness",
        (
            "Whether a small-molecule drug (such as an oral pill) can bind this protein "
            "(Clinical -> Discovery -> Predicted -> None)."
        ),
    ),
    primitives.LegendGuideItem(
        "Antibody Readiness",
        "Whether an injectable antibody can reach this protein on the cell surface or in blood.",
    ),
    primitives.LegendGuideItem(
        "Phase 3-4 Drugs",
        "Count of late-stage (Phase 3) or approved (Phase 4) medicines targeting this protein.",
    ),
    primitives.LegendGuideItem(
        "Associated Diseases",
        "Number of human diseases linked directly to this protein in Open Targets.",
    ),
    primitives.LegendGuideItem(
        "Active Organs",
        "Count of healthy human organs with RNA expression >= 1.0 nTPM in Human Protein Atlas.",
    ),
    primitives.LegendGuideItem(
        "Organ Focus (Tau, 0-1)",
        (
            "0.0 = broadly expressed across organs; 1.0 = restricted to one organ. "
            "Narrow expression can lower multi-organ risk, unless that organ is vital "
            "(heart, brain, liver, kidney, lung, bone marrow) or the protein is secreted."
        ),
    ),
    primitives.LegendGuideItem(
        "Gene Tolerance (LOEUF)",
        (
            "Lower (<0.35) means essential gene with higher safety risk if blocked; "
            "higher (>1.0) is tolerated."
        ),
    ),
    primitives.LegendGuideItem(
        "Truncated (>1,022 aa)",
        "Yes if the protein exceeded ESM-2's 1,022-amino-acid AI context window when mapped.",
    ),
)


_TABLE_SORT_OPTIONS: tuple[str, ...] = (
    "Most Linked Diseases",
    "Most Phase 3-4 Drugs",
    "Most Active Organs",
    "Most Organ-Focused (Tau)",
)


def sort_map_rows(
    rows: Sequence[Mapping[str, Any]],
    *,
    sort_by: str,
    organ_counts: Mapping[str, int] | None = None,
) -> list[dict[str, Any]]:
    """Return a deterministically ranked copy of map rows for the bottom reference table."""
    org_map: Mapping[str, int] = organ_counts if organ_counts is not None else {}
    if sort_by == "Most Phase 3-4 Drugs":
        return [
            dict(r)
            for r in sorted(
                rows,
                key=lambda r: (
                    -int(r.get("total_drugs_phase3plus") or 0),
                    -int(r.get("total_diseases") or 0),
                    str(r.get("gene_symbol") or ""),
                ),
            )
        ]
    if sort_by == "Most Active Organs":
        return [
            dict(r)
            for r in sorted(
                rows,
                key=lambda r: (
                    -org_map.get(str(r["uniprot_accession"]), 0),
                    -int(r.get("total_diseases") or 0),
                    str(r.get("gene_symbol") or ""),
                ),
            )
        ]
    if sort_by == "Most Organ-Focused (Tau)":
        return [
            dict(r)
            for r in sorted(
                rows,
                key=lambda r: (
                    r.get("tissue_specificity_tau") is None,
                    -float(r.get("tissue_specificity_tau") or 0.0),
                    -int(r.get("total_diseases") or 0),
                    str(r.get("gene_symbol") or ""),
                ),
            )
        ]
    # 1. Default ranking: highest number of linked diseases first, then clinical drugs.
    return [
        dict(r)
        for r in sorted(
            rows,
            key=lambda r: (
                -int(r.get("total_diseases") or 0),
                -int(r.get("total_drugs_phase3plus") or 0),
                str(r.get("gene_symbol") or ""),
            ),
        )
    ]


@st.cache_data(ttl="6h", show_spinner="Loading 20,429-protein map...")
def _load_map_points() -> list[dict[str, Any]]:
    return data.fetch_map_points_v2(state.get_conn())


@st.cache_data(ttl="6h", show_spinner=False)
def _load_active_organ_counts() -> dict[str, int]:
    return data.fetch_active_organ_counts(state.get_conn())


def _clinical_phase_label(max_phase: Any) -> str:
    """Map numeric max_drug_phase to a plain-English clinical bucket."""
    if max_phase is None:
        return "Untapped (No Clinical Drug)"
    phase = int(max_phase)
    if phase >= 4:
        return "Approved (Phase 4)"
    if phase == 3:
        return "Late Clinical (Phase 3)"
    if phase >= 1:
        return "Early Clinical (Phase 1-2)"
    if phase == 0:
        return "Preclinical / Phase 0"
    return "Untapped (No Clinical Drug)"


def find_umap_neighbors(
    all_points: Sequence[Mapping[str, Any]],
    anchor_accession: str,
    *,
    k: int = 50,
) -> list[dict[str, Any]]:
    """Return the k nearest proteins (including anchor) in 2D ESM-2 UMAP Euclidean space."""
    anchor = next(
        (p for p in all_points if str(p["uniprot_accession"]) == anchor_accession),
        None,
    )
    if anchor is None or k <= 0:
        return []
    ax = float(anchor["umap_x"])
    ay = float(anchor["umap_y"])
    scored = sorted(
        all_points,
        key=lambda p: math.hypot(float(p["umap_x"]) - ax, float(p["umap_y"]) - ay),
    )
    return [dict(p) for p in scored[:k]]


def _categorize_overlay(
    rows: Sequence[Mapping[str, Any]],
    color_by: str,
) -> tuple[list[str], dict[str, list[Mapping[str, Any]]], dict[str, str]]:
    """Partition map points into ordered categorical buckets and semantic hex colors."""
    groups: dict[str, list[Mapping[str, Any]]] = {}
    color_lookup: dict[str, str] = {}
    ordered_labels: list[str] = []

    if color_by == "Small-Molecule Readiness":
        ordered_labels = [
            "None",
            "Predicted Tractable",
            "Discovery Precedence",
            "Clinical Precedence",
        ]
        color_lookup = dict(theme.TRACTABILITY_COLORS)
        for r in rows:
            lbl = str(r.get("sm_tractability_tier") or "None")
            groups.setdefault(lbl, []).append(r)
    elif color_by == "Antibody Readiness":
        ordered_labels = [
            "None",
            "Predicted Med/Low-Conf",
            "Predicted High-Conf Surface/Secreted",
            "Clinical Precedence",
        ]
        color_lookup = dict(theme.TRACTABILITY_COLORS)
        for r in rows:
            lbl = str(r.get("ab_tractability_tier") or "None")
            groups.setdefault(lbl, []).append(r)
    elif color_by == "Clinical Drug Phase":
        ordered_labels = [
            "Untapped (No Clinical Drug)",
            "Preclinical / Phase 0",
            "Early Clinical (Phase 1-2)",
            "Late Clinical (Phase 3)",
            "Approved (Phase 4)",
        ]
        color_lookup = dict(theme.CLINICAL_PHASE_COLORS)
        for r in rows:
            lbl = _clinical_phase_label(r.get("max_drug_phase"))
            groups.setdefault(lbl, []).append(r)
    else:
        field_map = {
            "Protein Family": "family_group",
            "Top Reactome Pathway": "top_pathway_name",
            "Cell Location (HPA IF)": "subcellular_compartment",
        }
        cat_field = field_map[color_by]
        counts = Counter(
            str(r.get(cat_field)).strip()
            for r in rows
            if r.get(cat_field) is not None
            and str(r.get(cat_field)).strip().lower() not in {"", "none", "unknown", "unclassified"}
        )
        top_cats = [name for name, _ in counts.most_common(10)]
        top_set = set(top_cats)
        for idx, name in enumerate(top_cats):
            color_lookup[name] = theme.MAP_CATEGORICAL_PALETTE[
                idx % len(theme.MAP_CATEGORICAL_PALETTE)
            ]
        color_lookup["Other"] = theme.CHROME.ink_muted
        color_lookup["Unmapped / Unknown"] = theme.SEMANTIC.null_gray
        ordered_labels = ["Unmapped / Unknown", "Other", *reversed(top_cats)]
        for r in rows:
            raw_val = r.get(cat_field)
            cleaned = str(raw_val).strip() if raw_val is not None else ""
            if not cleaned or cleaned.lower() in {"none", "unknown", "unclassified"}:
                lbl = "Unmapped / Unknown"
            elif cleaned in top_set:
                lbl = cleaned
            else:
                lbl = "Other"
            groups.setdefault(lbl, []).append(r)

    return ordered_labels, groups, color_lookup


def overlay_legend_guide(
    color_by: str,
    rows: Sequence[Mapping[str, Any]] = (),
    *,
    hide_null: bool = False,
) -> tuple[str, str, tuple[primitives.LegendGuideItem, ...]]:
    """Return unified legend entries (swatch, live count, and plain-English meaning)."""
    if color_by == "Small-Molecule Readiness":
        _, groups, colors = _categorize_overlay(rows, color_by) if rows else ([], {}, {})
        defs = (
            (
                "Clinical Precedence",
                "Already targeted by an approved or clinical-trial small-molecule drug.",
                theme.SEMANTIC.tractability_clinical,
            ),
            (
                "Discovery Precedence",
                (
                    "Lab chemical probes bind a crystal pocket on this protein, "
                    "but no human clinical drug exists yet."
                ),
                theme.SEMANTIC.tractability_discovery,
            ),
            (
                "Predicted Tractable",
                (
                    "3D structure shows a drug-like binding pocket, though no chemical "
                    "binder is confirmed yet."
                ),
                theme.SEMANTIC.tractability_predicted,
            ),
            (
                "None",
                "No known small-molecule binding pocket identified so far.",
                theme.SEMANTIC.tractability_none,
            ),
        )
        items = tuple(
            primitives.LegendGuideItem(
                title=lbl,
                description=desc,
                color_hex=colors.get(lbl, fallback_hex),
                count_label=f"{len(groups.get(lbl, ())):,}" if rows else None,
            )
            for lbl, desc, fallback_hex in defs
            if not (hide_null and lbl == "None")
        )
        return (
            "Legend & Guide - Small-Molecule Readiness",
            "How ready each protein is for a small-molecule drug (such as an oral pill).",
            items,
        )

    if color_by == "Antibody Readiness":
        _, groups, colors = _categorize_overlay(rows, color_by) if rows else ([], {}, {})
        defs = (
            (
                "Clinical Precedence",
                "Already targeted by an approved or clinical-trial antibody therapy.",
                theme.SEMANTIC.tractability_clinical,
            ),
            (
                "Predicted High-Conf Surface/Secreted",
                (
                    "Confirmed on the outer cell surface or secreted in blood - "
                    "reachable by antibodies."
                ),
                theme.SEMANTIC.tractability_discovery,
            ),
            (
                "Predicted Med/Low-Conf",
                "Predicted near the cell surface, but needs stronger experimental proof.",
                theme.SEMANTIC.tractability_predicted,
            ),
            (
                "None",
                (
                    "Not annotated as cell-surface or secreted "
                    "(typically intracellular or unannotated)."
                ),
                theme.SEMANTIC.tractability_none,
            ),
        )
        items = tuple(
            primitives.LegendGuideItem(
                title=lbl,
                description=desc,
                color_hex=colors.get(lbl, fallback_hex),
                count_label=f"{len(groups.get(lbl, ())):,}" if rows else None,
            )
            for lbl, desc, fallback_hex in defs
            if not (hide_null and lbl == "None")
        )
        return (
            "Legend & Guide - Antibody Readiness",
            "Antibodies work best on outer-surface or secreted proteins they can physically reach.",
            items,
        )

    if color_by == "Clinical Drug Phase":
        _, groups, colors = _categorize_overlay(rows, color_by) if rows else ([], {}, {})
        defs = (
            (
                "Approved (Phase 4)",
                "At least one approved medicine is already available to patients.",
                theme.SEMANTIC.tractability_clinical,
            ),
            (
                "Late Clinical (Phase 3)",
                "Reached large-scale late clinical trials, one step before approval.",
                theme.SEMANTIC.tractability_discovery,
            ),
            (
                "Early Clinical (Phase 1-2)",
                "Only tested in early human safety or small proof-of-concept trials.",
                theme.SEMANTIC.protein,
            ),
            (
                "Preclinical / Phase 0",
                "Preclinical, IND, or exploratory Phase 0 compounds only (not yet Phase 1).",
                theme.CHROME.ink_muted,
            ),
            (
                "Untapped (No Clinical Drug)",
                "Zero clinical medicines currently target this protein.",
                theme.SEMANTIC.null_gray,
            ),
        )
        items = tuple(
            primitives.LegendGuideItem(
                title=lbl,
                description=desc,
                color_hex=colors.get(lbl, fallback_hex),
                count_label=f"{len(groups.get(lbl, ())):,}" if rows else None,
            )
            for lbl, desc, fallback_hex in defs
            if not (hide_null and lbl == "Untapped (No Clinical Drug)")
        )
        return (
            "Legend & Guide - Clinical Drug Phase",
            "Farthest human clinical trial stage reached by any medicine on each protein.",
            items,
        )

    if color_by == "Organ Focus (HPA Tau)":
        n_null = sum(1 for r in rows if r.get("tissue_specificity_tau") is None)
        n_high = sum(1 for r in rows if float(r.get("tissue_specificity_tau") or -1.0) >= 0.80)
        n_mid = sum(
            1
            for r in rows
            if r.get("tissue_specificity_tau") is not None
            and 0.40 <= float(r["tissue_specificity_tau"]) < 0.80
        )
        n_low = sum(
            1
            for r in rows
            if r.get("tissue_specificity_tau") is not None
            and float(r["tissue_specificity_tau"]) < 0.40
        )
        return (
            "Legend & Guide - Organ Focus (Tau)",
            "Measures whether a protein works everywhere or concentrates in one organ.",
            (
                primitives.LegendGuideItem(
                    "High Focus (0.80 to 1.0)",
                    (
                        "Concentrated in one organ (narrow expression can reduce multi-organ "
                        "risk, unless that organ is vital or the protein is secreted)."
                    ),
                    theme.CHROME.ink_primary,
                    count_label=f"{n_high:,}" if rows else None,
                ),
                primitives.LegendGuideItem(
                    "Selective (0.40 to 0.79)",
                    "Active in a specific group of organs rather than the entire body.",
                    theme.CHROME.ink_muted,
                    count_label=f"{n_mid:,}" if rows else None,
                ),
                primitives.LegendGuideItem(
                    "Housekeeping (< 0.40)",
                    "Active across almost every organ; blocking it risks wider side effects.",
                    theme.SEMANTIC.scale_low,
                    count_label=f"{n_low:,}" if rows else None,
                ),
                primitives.LegendGuideItem(
                    "Unmeasured (NULL)",
                    "Not measured in Human Protein Atlas consensus tissues (never guessed).",
                    theme.SEMANTIC.null_gray,
                    count_label=f"{n_null:,}" if rows else None,
                ),
            ),
        )

    if color_by == "Gene Tolerance (LOEUF)":
        n_null = sum(1 for r in rows if r.get("loeuf_score") is None)
        n_ess = sum(
            1 for r in rows if r.get("loeuf_score") is not None and float(r["loeuf_score"]) < 0.35
        )
        n_mod = sum(
            1
            for r in rows
            if r.get("loeuf_score") is not None and 0.35 <= float(r["loeuf_score"]) <= 1.0
        )
        n_tol = sum(
            1 for r in rows if r.get("loeuf_score") is not None and float(r["loeuf_score"]) > 1.0
        )
        return (
            "Legend & Guide - Gene Tolerance (LOEUF)",
            "Whether healthy humans naturally tolerate losing a working copy of this gene.",
            (
                primitives.LegendGuideItem(
                    "Essential (< 0.35, Crimson)",
                    "Evolution forbids breaking this gene - higher safety risk if blocked.",
                    theme.SEMANTIC.disease,
                    count_label=f"{n_ess:,}" if rows else None,
                ),
                primitives.LegendGuideItem(
                    "Moderate (0.35 to 1.0, Rose)",
                    "Moderately constrained; careful dosing or organ selectivity matters.",
                    theme.SEMANTIC.scale_risk_mid,
                    count_label=f"{n_mod:,}" if rows else None,
                ),
                primitives.LegendGuideItem(
                    "Tolerated (> 1.0, Pale Gray)",
                    "Healthy people often tolerate loss of this gene - safer drug target profile.",
                    theme.SEMANTIC.scale_low,
                    count_label=f"{n_tol:,}" if rows else None,
                ),
                primitives.LegendGuideItem(
                    "Unmeasured (NULL)",
                    "Not scored in gnomAD v4 population constraint data.",
                    theme.SEMANTIC.null_gray,
                    count_label=f"{n_null:,}" if rows else None,
                ),
            ),
        )

    # 1. Build live-counted swatch list for dynamic 10-category overlays.
    summaries = {
        "Protein Family": (
            "Legend & Guide - Protein Family",
            "Broad functional job of each protein (top 10 families colored; rest in Other).",
        ),
        "Top Reactome Pathway": (
            "Legend & Guide - Reactome Pathway",
            "Primary biological assembly line each protein participates in (top 10 colored).",
        ),
        "Cell Location (HPA IF)": (
            "Legend & Guide - Cell Location",
            "Where inside or on the cell each protein appears under HPA microscopy.",
        ),
    }
    eyebrow, summary = summaries.get(
        color_by,
        ("Legend & Guide", "Color key for the active biological overlay."),
    )
    if rows:
        ordered, groups, colors = _categorize_overlay(rows, color_by)
        display_order = list(reversed(ordered))
        items = tuple(
            primitives.LegendGuideItem(
                title=lbl,
                description="",
                color_hex=colors.get(lbl, theme.SEMANTIC.null_gray),
                count_label=f"{len(groups.get(lbl, ())):,}",
            )
            for lbl in display_order
            if groups.get(lbl) and not (hide_null and lbl == "Unmapped / Unknown")
        )
        return eyebrow, summary, items

    return (
        eyebrow,
        summary,
        (
            primitives.LegendGuideItem(
                "Top 10 Categories",
                "Distinct muted colors mark the 10 largest groups.",
                theme.MAP_CATEGORICAL_PALETTE[0],
            ),
            primitives.LegendGuideItem(
                "Other",
                "Smaller categories outside the top 10.",
                theme.CHROME.ink_muted,
            ),
            primitives.LegendGuideItem(
                "Unmapped / Unknown",
                "Proteins without an assigned label.",
                theme.SEMANTIC.null_gray,
            ),
        ),
    )


def _row_hover_data(row: Mapping[str, Any]) -> list[str]:
    """Assemble customdata fields for crisp UMAP hovercards."""
    return [
        str(row["uniprot_accession"]),
        primitives.fmt_value(row.get("gene_symbol")),
        primitives.fmt_value(row.get("protein_name")),
        primitives.fmt_value(row.get("family_group")),
        primitives.fmt_value(row.get("top_pathway_name")),
        primitives.fmt_value(row.get("sm_tractability_tier")),
        primitives.fmt_value(row.get("ab_tractability_tier")),
        primitives.fmt_number(row.get("total_drugs_phase3plus"), decimals=0),
        primitives.fmt_number(row.get("tissue_specificity_tau"), decimals=2),
        primitives.fmt_number(row.get("loeuf_score"), decimals=2),
        "Yes (>1,022 aa)" if row.get("was_truncated") else "No",
    ]


_UMAP_HOVER = (
    "<b>%{customdata[1]}</b> (%{customdata[0]})<br>"
    "%{customdata[2]}<br>"
    "Family: %{customdata[3]} | Pathway: %{customdata[4]}<br>"
    "SM: %{customdata[5]} | AB: %{customdata[6]}<br>"
    "Phase 3-4 Drugs: %{customdata[7]} | Tau: %{customdata[8]} | LOEUF: %{customdata[9]}<br>"
    "Truncated (>1,022 aa): %{customdata[10]}<extra></extra>"
)


def build_map_umap(
    rows: Sequence[Mapping[str, Any]],
    *,
    color_by: str,
    highlight_accessions: frozenset[str] = frozenset(),
    neighbor_accessions: frozenset[str] = frozenset(),
    hide_null_overlay: bool = False,
) -> go.Figure:
    """Build borderless WebGL UMAP scatter with strict single-overlay semantic coloring."""
    fig = go.Figure()

    # 1. Handle continuous overlays (Tau monochrome, LOEUF crimson risk) with NULL gray layer.
    if color_by in ("Organ Focus (HPA Tau)", "Gene Tolerance (LOEUF)"):
        is_tau = color_by == "Organ Focus (HPA Tau)"
        field = "tissue_specificity_tau" if is_tau else "loeuf_score"
        cb_title = "HPA Tau" if is_tau else "LOEUF"
        colorscale = (
            list(theme.CONTINUOUS_MONOCHROME_SCALE) if is_tau else list(theme.CONTINUOUS_RISK_SCALE)
        )

        null_rows = [r for r in rows if r.get(field) is None]
        valid_rows = [r for r in rows if r.get(field) is not None]

        if null_rows and not hide_null_overlay:
            fig.add_trace(  # pyright: ignore[reportUnknownMemberType]
                go.Scattergl(
                    name="Unmeasured (NULL)",
                    x=[float(r["umap_x"]) for r in null_rows],
                    y=[float(r["umap_y"]) for r in null_rows],
                    mode="markers",
                    customdata=[_row_hover_data(r) for r in null_rows],
                    marker={"size": 3.5, "color": theme.SEMANTIC.null_gray, "opacity": 0.45},
                    hovertemplate=_UMAP_HOVER,
                )
            )
        if valid_rows:
            raw_vals = [float(r[field]) for r in valid_rows]
            # 2. Invert LOEUF so lower constraint (higher safety risk) maps toward crimson.
            if is_tau:
                color_vals = [min(max(v, 0.0), 1.0) for v in raw_vals]
                cmin, cmax = 0.0, 1.0
                reversescale = False
            else:
                color_vals = [min(max(v, 0.0), 1.5) for v in raw_vals]
                cmin, cmax = 0.0, 1.5
                reversescale = True
            fig.add_trace(  # pyright: ignore[reportUnknownMemberType]
                go.Scattergl(
                    name=cb_title,
                    x=[float(r["umap_x"]) for r in valid_rows],
                    y=[float(r["umap_y"]) for r in valid_rows],
                    mode="markers",
                    customdata=[_row_hover_data(r) for r in valid_rows],
                    marker={
                        "size": 4.2,
                        "color": color_vals,
                        "colorscale": colorscale,
                        "reversescale": reversescale,
                        "cmin": cmin,
                        "cmax": cmax,
                        "opacity": 0.82,
                        "colorbar": {
                            "title": cb_title,
                            "thickness": 12,
                            "len": 0.65,
                            "outlinewidth": 0,
                        },
                    },
                    hovertemplate=_UMAP_HOVER,
                )
            )
    else:
        # 3. Group categorical overlays with ordered palette; legend lives in unified side panel.
        ordered_labels, groups, color_lookup = _categorize_overlay(rows, color_by)
        null_buckets = {"None", "Untapped (No Clinical Drug)", "Unmapped / Unknown"}
        for lbl in ordered_labels:
            pts = groups.get(lbl)
            if not pts:
                continue
            if hide_null_overlay and lbl in null_buckets:
                continue
            is_bg = lbl in null_buckets
            fig.add_trace(  # pyright: ignore[reportUnknownMemberType]
                go.Scattergl(
                    name=f"{lbl} ({len(pts):,})",
                    x=[float(r["umap_x"]) for r in pts],
                    y=[float(r["umap_y"]) for r in pts],
                    mode="markers",
                    customdata=[_row_hover_data(r) for r in pts],
                    marker={
                        "size": 3.4 if is_bg else 4.4,
                        "color": color_lookup.get(lbl, theme.SEMANTIC.null_gray),
                        "opacity": 0.42 if is_bg else 0.84,
                    },
                    hovertemplate=_UMAP_HOVER,
                )
            )

    # 4. Highlight protein-centered neighborhood dots in slate-blue rings on top of WebGL cloud.
    if neighbor_accessions:
        nb_rows = [
            r
            for r in rows
            if str(r["uniprot_accession"]) in neighbor_accessions
            and str(r["uniprot_accession"]) not in highlight_accessions
        ]
        if nb_rows:
            fig.add_trace(  # pyright: ignore[reportUnknownMemberType]
                go.Scattergl(
                    name=f"Neighborhood ({len(nb_rows)})",
                    x=[float(r["umap_x"]) for r in nb_rows],
                    y=[float(r["umap_y"]) for r in nb_rows],
                    mode="markers",
                    customdata=[_row_hover_data(r) for r in nb_rows],
                    marker={
                        "size": 8.5,
                        "color": theme.CHROME.canvas_bg,
                        "line": {"width": 2.0, "color": theme.SEMANTIC.protein},
                    },
                    hovertemplate=_UMAP_HOVER,
                )
            )

    # 5. Overlay crisp charcoal ring markers for searched or anchor proteins on the top layer.
    if highlight_accessions:
        hi_rows = [r for r in rows if str(r["uniprot_accession"]) in highlight_accessions]
        if hi_rows:
            fig.add_trace(  # pyright: ignore[reportUnknownMemberType]
                go.Scattergl(
                    name=f"Highlighted ({len(hi_rows)})",
                    x=[float(r["umap_x"]) for r in hi_rows],
                    y=[float(r["umap_y"]) for r in hi_rows],
                    mode="markers",
                    customdata=[_row_hover_data(r) for r in hi_rows],
                    marker={
                        "size": 12.5,
                        "color": theme.CHROME.canvas_bg,
                        "line": {"width": 2.6, "color": theme.CHROME.ink_primary},
                    },
                    hovertemplate=_UMAP_HOVER,
                )
            )

    # 6. Keep map canvas borderless without meaningless UMAP 1 / UMAP 2 axis titles.
    theme.apply_editorial_layout(
        fig,
        height=500,
        legend_mode="none",
        grid_axis="none",
        x_title=None,
        y_title=None,
    )
    fig.update_layout(  # pyright: ignore[reportUnknownMemberType]
        dragmode="lasso",
        margin={"l": 12, "r": 12, "t": 12, "b": 12},
    )
    fig.update_xaxes(  # pyright: ignore[reportUnknownMemberType]
        showticklabels=False, showline=False, zeroline=False
    )
    fig.update_yaxes(  # pyright: ignore[reportUnknownMemberType]
        showticklabels=False, showline=False, zeroline=False
    )
    return fig


def build_enrichment_chart(rows: Sequence[enrichment.EnrichmentRow]) -> go.Figure:
    """Build full-width Slate Blue over-representation chart with inline bar labels."""
    subset = list(rows[:10])
    subset.reverse()
    max_x = max((r.fold_enrichment for r in subset), default=1.0)

    fig = go.Figure()
    fig.add_trace(  # pyright: ignore[reportUnknownMemberType]
        go.Bar(
            y=[r.category for r in subset],
            x=[r.fold_enrichment for r in subset],
            orientation="h",
            text=[
                f"  {r.fold_enrichment:.2f}x  ({r.selected_count:,} proteins | "
                f"{r.selected_pct:.1f}% vs. {r.background_pct:.1f}% avg)"
                for r in subset
            ],
            textposition="outside",
            textfont={"size": 11.5, "color": theme.CHROME.ink_secondary},
            cliponaxis=False,
            customdata=[
                [r.selected_count, r.selected_pct, r.background_pct, r.fold_enrichment]
                for r in subset
            ],
            marker_color=theme.SEMANTIC.protein,
            hovertemplate=(
                "<b>%{y}</b><br>"
                "Vs. Human Average: %{customdata[3]:.2f}x<br>"
                "In Selection: %{customdata[0]} proteins (%{customdata[1]:.1f}%)<br>"
                "Human Proteome Average: %{customdata[2]:.1f}%<extra></extra>"
            ),
        )
    )
    theme.apply_editorial_layout(
        fig,
        height=380,
        legend_mode="none",
        grid_axis="x",
        x_title="Times More Common Than Human Proteome Average (1.0x = Average)",
    )
    fig.update_layout(margin={"t": 36})  # pyright: ignore[reportUnknownMemberType]
    fig.update_xaxes(  # pyright: ignore[reportUnknownMemberType]
        range=[0.0, max(max_x * 1.48, 2.0)],
    )
    theme.add_reference_line(fig, axis="x", value=1.0, label=None)
    fig.add_annotation(  # pyright: ignore[reportUnknownMemberType]
        x=1.0,
        y=1.04,
        xref="x",
        yref="paper",
        text="Human Average (1.0x)",
        showarrow=False,
        xanchor="left",
        yanchor="bottom",
        font={"size": 11, "color": theme.CHROME.ink_muted},
    )
    return fig


def _extract_selected_accessions(event: Any) -> list[str]:
    """Extract UniProt accessions from a Plotly lasso, box, or point click event."""
    selection = getattr(event, "selection", None)
    if not isinstance(selection, Mapping):
        return []
    selection_map = cast(Mapping[str, Any], selection)
    points = selection_map.get("points")
    if not isinstance(points, list):
        return []
    out: list[str] = []
    seen: set[str] = set()
    for pt in cast(list[Any], points):
        if not isinstance(pt, Mapping):
            continue
        custom = cast(Mapping[str, Any], pt).get("customdata")
        if isinstance(custom, list) and custom:
            custom_list = cast(list[Any], custom)
            acc = str(custom_list[0])
            if acc not in seen:
                seen.add(acc)
                out.append(acc)
    return out


def _select_preset_rows(
    all_points: Sequence[dict[str, Any]], preset_choice: str
) -> list[dict[str, Any]]:
    """Return matching protein rows for any named Neighborhood Inspector preset."""
    if preset_choice == "Drugged (Phase 3-4) Targets":
        return [r for r in all_points if int(r.get("total_drugs_phase3plus") or 0) > 0]
    if preset_choice == "Untapped Small-Molecule Candidates":
        return [
            r
            for r in all_points
            if int(r.get("total_drugs_phase3plus") or 0) == 0
            and str(r.get("sm_tractability_tier") or "None") != "None"
        ]
    if preset_choice == "Organ-Specific Proteins (Tau >= 0.85)":
        return [
            r
            for r in all_points
            if r.get("tissue_specificity_tau") is not None
            and float(r["tissue_specificity_tau"]) >= 0.85
        ]
    if preset_choice == "Essential Genes (LOEUF < 0.35)":
        return [
            r
            for r in all_points
            if r.get("loeuf_score") is not None and float(r["loeuf_score"]) < 0.35
        ]
    return [r for r in all_points if str(r.get("family_group") or "") == preset_choice]


@st.fragment
def _render_map_workbench(
    all_points: list[dict[str, Any]],
    organ_counts: Mapping[str, int],
) -> None:
    """Isolated fragment for UMAP overlays, unified legend, neighborhood inspector, and table."""
    families = sorted(
        {
            str(r["family_group"])
            for r in all_points
            if r.get("family_group") is not None and str(r["family_group"]).strip()
        }
    )

    # 1. Render ONE single high-contrast control tray with pure white inputs.
    with st.container(key="uh_filter_bar"):
        c_color, c_scope, c_search, c_opts = st.columns(
            [1.9, 2.8, 1.7, 1.1], vertical_alignment="bottom"
        )
        with c_color:
            color_by = st.selectbox(
                "Color Map By",
                options=_COLOR_BY_OPTIONS,
                index=0,
                key="uh_color_by",
                help=(
                    "Overlay one biological dimension at a time. The Legend & Guide panel "
                    "beside the map updates automatically."
                ),
            )
        with c_scope:
            scope_choice = st.segmented_control(
                "Drug Clinical Scope",
                options=_SCOPE_OPTIONS,
                default="All Proteins",
                key="uh_scope",
                width="stretch",
                help=(
                    "Filter visible proteins to all human proteins, Drugged (Phase 3-4), "
                    "or Untapped (Phase 0-1-2, no Phase 3 or approved medicine yet)."
                ),
            )
        with c_search:
            search_text = st.text_input(
                "Highlight Protein",
                placeholder="EGFR, TP53, P00533...",
                key="uh_search",
            )
        with c_opts, st.popover("Map Options", width="stretch"):
            primitives.section_eyebrow("Display Options")
            family_filter = st.multiselect(
                "Restrict to Protein Families",
                options=families,
                default=[],
                placeholder="All families",
                key="uh_family_filter",
            )
            hide_null = st.checkbox(
                "Hide unmeasured / None background points",
                value=False,
                key="uh_hide_null",
            )
            only_truncated = st.checkbox(
                "Show only truncated sequences (>1,022 aa)",
                value=False,
                key="uh_only_trunc",
                help=(
                    "The ESM-2 AI model reads at most 1,022 amino acids per protein (like an "
                    "LLM context limit). About 11.3% of human proteins are longer, so they were "
                    "mapped using only their first 1,022 amino acids. Turn this on to inspect "
                    "those long proteins."
                ),
            )

    # 2. Filter visible points without mutating the full background needed for enrichment.
    visible = all_points
    if scope_choice == "Drugged (Phase 3-4)":
        visible = [r for r in visible if int(r.get("total_drugs_phase3plus") or 0) > 0]
    elif scope_choice == "Untapped (Phase 0-1-2)":
        visible = [r for r in visible if int(r.get("total_drugs_phase3plus") or 0) == 0]
    if family_filter:
        fam_set = set(family_filter)
        visible = [r for r in visible if str(r.get("family_group") or "") in fam_set]
    if only_truncated:
        visible = [r for r in visible if bool(r.get("was_truncated"))]

    query = search_text.strip().lower()
    highlight_accs: set[str] = set()
    if query:
        for r in visible:
            gene = str(r.get("gene_symbol") or "").lower()
            acc = str(r.get("uniprot_accession") or "").lower()
            name = str(r.get("protein_name") or "").lower()
            if query in gene or query in acc or query in name:
                highlight_accs.add(str(r["uniprot_accession"]))

    # 3. Carry over any active protein-centered neighborhood rings from Neighborhood Inspector.
    active_anchor = st.session_state.get("_uh_nb_anchor_acc")
    active_nb_set: frozenset[str] = frozenset(st.session_state.get("_uh_nb_accs") or ())
    if isinstance(active_anchor, str) and active_anchor:
        highlight_accs.add(active_anchor)

    # 4. Display 4 consistent tonal light-gray KPI cards matching Story and Explore a Protein.
    n_visible = len(visible)
    n_drugged = sum(1 for r in visible if int(r.get("total_drugs_phase3plus") or 0) > 0)
    n_truncated = sum(1 for r in visible if bool(r.get("was_truncated")))
    trunc_pct = (n_truncated / n_visible * 100.0) if n_visible else 0.0

    primitives.kpi_strip(
        [
            primitives.KpiItem(
                label="Visible Human Proteins",
                value=primitives.fmt_number(n_visible, decimals=0),
                caption=f"Out of {len(all_points):,} mapped in ESM-2",
                help_text=(
                    "Reviewed human Swiss-Prot proteins positioned in 2D UMAP space from "
                    "1,280-dim ESM-2 sequence embeddings."
                ),
            ),
            primitives.KpiItem(
                label="Drugged (Phase 3-4)",
                value=primitives.fmt_number(n_drugged, decimals=0),
                caption="Phase 3 or approved medicines",
                help_text=(
                    "Visible proteins targeted by at least one Phase 3 or approved (Phase 4) drug."
                ),
            ),
            primitives.KpiItem(
                label="Truncated (>1,022 aa)",
                value=f"{n_truncated:,} ({trunc_pct:.1f}%)",
                caption="ESM-2 context window limit",
                help_text=(
                    "Proteins longer than 1,022 amino acids were truncated to their first "
                    "1,022 residues during ESM-2 embedding."
                ),
            ),
            primitives.KpiItem(
                label="Highlighted Proteins",
                value=primitives.fmt_number(len(highlight_accs), decimals=0)
                if highlight_accs
                else "-",
                caption="Ring-highlighted on map"
                if highlight_accs
                else "Search a gene or UniProt ID",
                help_text=(
                    "Proteins matching your search or neighborhood anchor are outlined with a "
                    "bold dark ring on the map."
                ),
            ),
        ]
    )

    if not visible:
        primitives.empty_state(
            "No proteins match the active map filters",
            "Reset the clinical scope, family filter, or truncation toggle to restore the map.",
        )
        return

    # 5. Render map title, subtitle, and bordered UMAP top-aligned beside the unified Legend panel.
    c_map, c_legend = st.columns([2.45, 1.0], gap="medium", vertical_alignment="top")
    with c_map:
        primitives.section_eyebrow("ESM-2 Sequence Embedding Map")
        st.caption(
            "Closer dots share more similar amino-acid sequences (ESM-2 2D projection); axes have "
            "no individual units. Drag with Lasso or Box Select to inspect any island, click a "
            "dot to inspect a protein, or double-click anywhere on the map to reset zoom and "
            "selection."
        )
        umap_fig = build_map_umap(
            visible,
            color_by=color_by,
            highlight_accessions=frozenset(highlight_accs),
            neighbor_accessions=active_nb_set,
            hide_null_overlay=hide_null,
        )
        with st.container(border=True):
            event = st.plotly_chart(  # pyright: ignore[reportUnknownMemberType]
                umap_fig,
                width="stretch",
                on_select="rerun",
                selection_mode=("points", "box", "lasso"),
                config=theme.plotly_config(interactive=True),
                key="uh_umap_chart",
            )
    with c_legend:
        lg_eyebrow, lg_summary, lg_items = overlay_legend_guide(
            color_by, visible, hide_null=hide_null
        )
        primitives.map_legend_panel(lg_eyebrow, lg_summary, lg_items, height_px=601)

    selected_accs = _extract_selected_accessions(event)
    by_acc = {str(r["uniprot_accession"]): r for r in all_points}

    # 6. Render Neighborhood Inspector (lasso/box, 10 presets, or protein-centered k neighbors).
    primitives.chapter_spacer()
    primitives.section_eyebrow("Neighborhood Inspector")
    st.subheader("What makes this group of proteins stand out?")
    primitives.lead_text(
        "Draw a lasso or box on the map, choose a biological preset, or search a protein like "
        "Insulin to inspect its nearest neighbors on the map. A multiplier of 1.0x matches the "
        f"human average; 3.5x means 3.5 times more common than across all {len(all_points):,} "
        "human proteins."
    )

    c_pre, c_nb_q, c_nb_pick = st.columns(
        [1.4, 1.1, 1.7], gap="medium", vertical_alignment="bottom"
    )
    with c_pre:
        preset_choice = st.selectbox(
            "Pick a preset group",
            options=_PRESET_CLUSTERS,
            index=0,
            key="uh_preset_cluster",
        )
    with c_nb_q:
        nb_query = st.text_input(
            "Or inspect neighbors around a protein",
            placeholder="e.g. insulin, EGFR, TP53...",
            key="uh_nb_query",
        ).strip()

    nb_anchor_acc: str | None = None
    nb_anchor_label = ""
    nb_k = 50
    with c_nb_pick:
        if nb_query:
            ql = nb_query.lower()
            matches = [
                r
                for r in all_points
                if ql in str(r.get("gene_symbol") or "").lower()
                or ql in str(r.get("uniprot_accession") or "").lower()
                or ql in str(r.get("protein_name") or "").lower()
            ][:40]
            if matches:
                # 7. Rank exact gene/ID prefix matches first so 'insulin' puts INS right at top.
                matches.sort(
                    key=lambda r: (
                        0
                        if str(r.get("gene_symbol") or "").lower() == ql
                        or str(r.get("protein_name") or "").lower() == ql
                        else (
                            1
                            if str(r.get("gene_symbol") or "").lower().startswith(ql)
                            or str(r.get("protein_name") or "").lower().startswith(ql)
                            else 2
                        ),
                        str(r.get("gene_symbol") or ""),
                    )
                )
                nb_placeholder = f"Select anchor protein ({len(matches)} matches)..."
                nb_opts = [nb_placeholder] + [
                    f"{primitives.fmt_value(r.get('gene_symbol'))} ({r['uniprot_accession']}) | "
                    f"{primitives.fmt_value(r.get('protein_name'))}"
                    for r in matches
                ]
                chosen_nb = st.selectbox(
                    "Anchor protein for neighborhood",
                    options=nb_opts,
                    index=0,
                    key="uh_nb_pick",
                )
                if chosen_nb != nb_placeholder:
                    picked_anchor = matches[nb_opts.index(chosen_nb) - 1]
                    nb_anchor_acc = str(picked_anchor["uniprot_accession"])
                    nb_anchor_label = (
                        f"{primitives.fmt_value(picked_anchor.get('gene_symbol'))} "
                        f"({nb_anchor_acc})"
                    )
            else:
                st.selectbox(
                    "Anchor protein for neighborhood",
                    options=[f"No proteins matching '{nb_query}'"],
                    index=0,
                    disabled=True,
                    key="uh_nb_empty",
                )
        else:
            st.selectbox(
                "Anchor protein for neighborhood",
                options=["Type a protein name or gene on the left"],
                index=0,
                disabled=True,
                key="uh_nb_idle",
            )

    if nb_anchor_acc:
        nb_k = st.slider(
            f"Neighborhood size around {nb_anchor_label} (nearest proteins on the map)",
            min_value=15,
            max_value=150,
            value=50,
            step=5,
            key="uh_nb_k",
            help=(
                "Selects nearest neighbors in 2D UMAP visual proximity (not exact 1,280-dim "
                "ESM-2 cosine distance): smaller radius (15-30) for tight islands, wider "
                "(75-150) for broader local neighborhoods."
            ),
        )

    # 8. Resolve active cluster rows and sync anchor/neighbor map rings cleanly.
    cluster_rows: list[dict[str, Any]]
    cluster_source_label: str
    if selected_accs:
        cluster_rows = [by_acc[a] for a in selected_accs if a in by_acc]
        cluster_source_label = f"Lasso / box selection ({len(cluster_rows):,} proteins)"
        st.session_state["_uh_nb_anchor_acc"] = None
        st.session_state["_uh_nb_accs"] = []
    elif nb_anchor_acc:
        cluster_rows = find_umap_neighbors(all_points, nb_anchor_acc, k=nb_k)
        cluster_source_label = (
            f"Nearest {len(cluster_rows):,} map neighbors around {nb_anchor_label}"
        )
        new_nb_list = [str(r["uniprot_accession"]) for r in cluster_rows]
        if (
            st.session_state.get("_uh_nb_anchor_acc") != nb_anchor_acc
            or st.session_state.get("_uh_nb_accs") != new_nb_list
        ):
            st.session_state["_uh_nb_anchor_acc"] = nb_anchor_acc
            st.session_state["_uh_nb_accs"] = new_nb_list
            st.rerun(scope="fragment")
    elif preset_choice != _PRESET_CLUSTERS[0]:
        cluster_rows = _select_preset_rows(all_points, preset_choice)
        cluster_source_label = f"Preset: {preset_choice} ({len(cluster_rows):,} proteins)"
        if st.session_state.get("_uh_nb_anchor_acc") is not None:
            st.session_state["_uh_nb_anchor_acc"] = None
            st.session_state["_uh_nb_accs"] = []
            st.rerun(scope="fragment")
    elif highlight_accs:
        cluster_rows = [by_acc[a] for a in highlight_accs if a in by_acc]
        cluster_source_label = f"Search matches ({len(cluster_rows):,} proteins)"
    else:
        cluster_rows = []
        cluster_source_label = ""
        if st.session_state.get("_uh_nb_anchor_acc") is not None:
            st.session_state["_uh_nb_anchor_acc"] = None
            st.session_state["_uh_nb_accs"] = []
            st.rerun(scope="fragment")

    if len(cluster_rows) < enrichment.MIN_CLUSTER_CATEGORY_COUNT:
        if len(cluster_rows) > 0:
            single = cluster_rows[0]
            gene = primitives.fmt_value(single.get("gene_symbol"))
            acc = str(single["uniprot_accession"])
            c_info, c_btn = st.columns([3.5, 1.3], vertical_alignment="center")
            c_info.caption(
                f"Selected {gene} ({acc}) - {primitives.fmt_value(single.get('protein_name'))}. "
                "Lasso or box-select at least 3 proteins (or enter it in the neighbor search "
                "above) to inspect its neighborhood."
            )
            if c_btn.button(
                f"Explore {gene} Profile",
                type="primary",
                key="uh_single_open",
                width="stretch",
            ):
                state.open_target(acc)
        else:
            primitives.empty_state(
                "Draw a lasso/box on the map, pick a preset, or search a protein above",
                (
                    "We compare your selected neighborhood of 3 or more proteins against all "
                    f"{len(all_points):,} human proteins to spotlight traits that stand out."
                ),
            )
    else:
        primitives.section_eyebrow("Most Over-Represented Traits")
        enrich_axis = st.segmented_control(
            "Compare traits by",
            options=_ENRICH_AXIS_OPTIONS,
            default="Reactome Pathway",
            key="uh_enrich_axis",
            label_visibility="collapsed",
        )
        axis_field = _ENRICH_AXIS_FIELD.get(
            str(enrich_axis or "Reactome Pathway"), "top_pathway_name"
        )
        enriched = enrichment.compute_cluster_enrichment(all_points, cluster_rows, field=axis_field)
        st.caption(
            f"{cluster_source_label} compared against annotated proteins across all "
            f"{len(all_points):,} human proteins (at least 3 hits shown; exploratory "
            "unadjusted fold-enrichment ratios without p-value or multiple-testing correction)."
        )
        if enriched:
            st.plotly_chart(  # pyright: ignore[reportUnknownMemberType]
                build_enrichment_chart(enriched),
                width="stretch",
                config=theme.plotly_config(interactive=False),
            )
        else:
            primitives.empty_state(
                "No traits have at least 3 proteins in this selection",
                "Widen the neighborhood size, select a larger island, or switch trait tab above.",
            )

    # 9. Render explicitly ranked protein list with lightweight sort selector and metric glossary.
    primitives.chapter_spacer()
    c_tbl_head, c_tbl_sort = st.columns([2.7, 1.1], vertical_alignment="bottom")
    with c_tbl_sort:
        table_sort_by = st.selectbox(
            "Rank proteins by",
            options=_TABLE_SORT_OPTIONS,
            index=0,
            key="uh_table_sort",
        )
    if cluster_rows:
        table_source = sort_map_rows(cluster_rows, sort_by=table_sort_by, organ_counts=organ_counts)
        tbl_heading = f"Selected Proteins ({len(cluster_rows):,}) - Ranked by {table_sort_by}"
    else:
        ranked_visible = sort_map_rows(visible, sort_by=table_sort_by, organ_counts=organ_counts)
        table_source = ranked_visible[:200]
        tbl_heading = f"Top 200 Mapped Proteins - Ranked by {table_sort_by}"

    with c_tbl_head:
        primitives.section_eyebrow("Protein List & Metric Guide")
        st.subheader(tbl_heading)
    with st.expander("What do these table columns mean? (Metric definitions)", expanded=False):
        primitives.legend_guide(
            "Column Definitions",
            "Hover any column header in the table below for a quick reminder.",
            _TABLE_METRIC_GLOSSARY,
            columns=4,
        )

    ref_rows = [
        {
            "Gene": primitives.fmt_value(r.get("gene_symbol")),
            "UniProt ID": str(r["uniprot_accession"]),
            "Protein": primitives.fmt_value(r.get("protein_name")),
            "Family": primitives.fmt_value(r.get("family_group")),
            "Top Pathway": primitives.fmt_value(r.get("top_pathway_name")),
            "Associated Diseases": int(r.get("total_diseases") or 0),
            "Active Organs": organ_counts.get(str(r["uniprot_accession"]), 0),
            "Phase 3-4 Drugs": int(r.get("total_drugs_phase3plus") or 0),
            "Small-Molecule Readiness": primitives.fmt_value(r.get("sm_tractability_tier")),
            "Antibody Readiness": primitives.fmt_value(r.get("ab_tractability_tier")),
            "Cell Location": primitives.fmt_value(r.get("subcellular_compartment")),
            "Organ Focus (Tau)": r.get("tissue_specificity_tau"),
            "Gene Tolerance (LOEUF)": r.get("loeuf_score"),
            "Truncated (>1,022 aa)": "Yes" if r.get("was_truncated") else "No",
        }
        for r in table_source[:500]
    ]
    st.dataframe(
        ref_rows,
        hide_index=True,
        height=380,
        width="stretch",
        column_config={
            "Associated Diseases": st.column_config.NumberColumn(
                "Associated Diseases",
                help="Number of human diseases linked directly to this protein in Open Targets.",
            ),
            "Active Organs": st.column_config.NumberColumn(
                "Active Organs",
                help="Count of healthy human organs with RNA activity >= 1.0 nTPM in HPA.",
            ),
            "Phase 3-4 Drugs": st.column_config.NumberColumn(
                "Phase 3-4 Drugs",
                help="Number of Phase 3 or approved (Phase 4) clinical drugs on this protein.",
            ),
            "Small-Molecule Readiness": st.column_config.TextColumn(
                "Small-Molecule Readiness",
                help=(
                    "Readiness for a traditional pill drug: Clinical Precedence > "
                    "Discovery Precedence > Predicted Tractable > None."
                ),
            ),
            "Antibody Readiness": st.column_config.TextColumn(
                "Antibody Readiness",
                help=(
                    "Readiness for an injectable antibody therapy (requires outer cell-surface "
                    "or secreted access)."
                ),
            ),
            "Organ Focus (Tau)": st.column_config.NumberColumn(
                "Organ Focus (Tau)",
                format="%.2f",
                help="0.0 = expressed across almost every organ; 1.0 = focused in one organ.",
            ),
            "Gene Tolerance (LOEUF)": st.column_config.NumberColumn(
                "Gene Tolerance (LOEUF)",
                format="%.2f",
                help=(
                    "gnomAD evolutionary constraint: < 0.35 = essential gene (higher safety risk); "
                    "> 1.0 = loss is well tolerated."
                ),
            ),
            "Truncated (>1,022 aa)": st.column_config.TextColumn(
                "Truncated (>1,022 aa)",
                help="Yes if protein exceeded ESM-2's 1,022-amino-acid AI context window.",
            ),
        },
    )

    drill_l, drill_r = st.columns([3.8, 1.4], vertical_alignment="bottom")
    pick_pool = table_source[:250]
    pick_labels = [
        f"{primitives.fmt_value(r.get('gene_symbol'))} ({r['uniprot_accession']}) | "
        f"{primitives.fmt_value(r.get('protein_name'))}"
        for r in pick_pool
    ]
    with drill_l:
        picked = st.selectbox(
            "Open a protein in Explore a Protein",
            options=pick_labels,
            index=0,
            key="uh_drill_select",
        )
    picked_row = pick_pool[pick_labels.index(picked)]
    picked_acc = str(picked_row["uniprot_accession"])
    picked_gene = primitives.fmt_value(picked_row.get("gene_symbol"))
    with drill_r:
        if st.button(
            f"Explore {picked_gene} Profile",
            type="primary",
            key="uh_open_target",
            width="stretch",
        ):
            state.open_target(picked_acc)

    # 10. Render borderless Methodology and Scientific Notes at bottom.
    primitives.disclosure_note(
        "UMAP coordinates project 1,280-dimensional ESM-2 protein language model embeddings "
        "into 2D; spatial proximity reflects amino-acid sequence and domain homology rather than "
        "physical co-localization or shared disease etiology. Approximately 11.3% of reviewed "
        "human proteins exceed ESM-2's 1,022-residue window (was_truncated = TRUE) and are "
        "embedded from their N-terminal 1,022 residues. Cell Location reflects HPA cell-line "
        "immunofluorescence coverage, which does not span all primary human tissues. Missing "
        "LOEUF or Tau values render in neutral gray and are never imputed.",
        label="Methodology and Scientific Notes",
    )


def render() -> None:
    """Render Page 3: Proteome Map."""
    points = _load_map_points()
    organ_counts = _load_active_organ_counts()
    primitives.page_header(
        "Proteome Map",
        f"Map of All {len(points):,} Human Proteins",
        (
            "Every dot is a human protein positioned by amino-acid sequence similarity "
            "(ESM-2). Color the map by drug readiness, organ focus, or pathway, and explore "
            "any protein neighborhood."
        ),
    )
    _render_map_workbench(points, organ_counts)
