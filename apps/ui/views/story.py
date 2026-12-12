"""Page 1: Story (Default Editorial Home Page).

Four calm, widely spaced chapters introducing the human proteome without
jargon walls:
Chapter 1 - Scale of the human proteome (3 plain stats + 1 proportional bar)
Chapter 2 - The Disease Gap (4 lead diseases + searchable full disease catalog
            + proportional bar + 3 clickable spotlight proteins)
Chapter 3 - Real 20,428-protein ESM-2 UMAP highlighting the 3 disease-linked
            spotlight proteins as black-ringed white landmarks with explicit
            dot-encoding explanation
Chapter 4 - Doorways to Explore a Protein and Expert Lab
"""

from collections.abc import Mapping, Sequence
from typing import Any

import plotly.graph_objects as go  # pyright: ignore[reportMissingTypeStubs]
import streamlit as st

from apps.ui import data, state, theme
from apps.ui.components import primitives

_LEAD_DISEASE_QUERIES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Breast Cancer", ("EFO_0000305", "breast carcinoma")),
    ("Type 2 Diabetes", ("MONDO_0005148", "EFO_0001360", "type 2 diabetes mellitus")),
    ("Rheumatoid Arthritis", ("EFO_0000685", "rheumatoid arthritis")),
    ("Alzheimer's Disease", ("MONDO_0004975", "alzheimer disease")),
)


@st.cache_data(ttl="6h", show_spinner=False)
def _load_proteome_breakdown() -> dict[str, int]:
    return data.fetch_proteome_drug_breakdown(state.get_conn())


@st.cache_data(ttl="6h", show_spinner=False)
def _load_disease_catalog() -> list[dict[str, Any]]:
    opts = data.fetch_discovery_filter_options(state.get_conn(), max_diseases=2500)
    return list(opts["diseases"])


@st.cache_data(ttl="6h", show_spinner=False)
def _load_disease_snapshot(efo_id: str) -> dict[str, Any]:
    return data.fetch_story_disease_snapshot(state.get_conn(), efo_id)


@st.cache_data(ttl="6h", show_spinner="Loading 20,428-protein AI map...")
def _load_story_umap() -> list[dict[str, Any]]:
    return data.fetch_story_umap_points(state.get_conn())


def resolve_lead_diseases(
    catalog: Sequence[Mapping[str, Any]],
) -> list[tuple[str, str, str]]:
    """Resolve the 4 lead diseases to live (display_label, efo_id, disease_name) tuples."""
    by_efo = {str(d["efo_id"]): d for d in catalog}
    by_name = {str(d["disease_name"]).strip().lower(): d for d in catalog}

    resolved: list[tuple[str, str, str]] = []
    for display_label, hints in _LEAD_DISEASE_QUERIES:
        match: Mapping[str, Any] | None = None
        for hint in hints:
            if hint in by_efo:
                match = by_efo[hint]
                break
            if hint.lower() in by_name:
                match = by_name[hint.lower()]
                break
        if match is not None:
            resolved.append((display_label, str(match["efo_id"]), str(match["disease_name"])))
    if not resolved and catalog:
        first = catalog[0]
        resolved.append(
            (str(first["disease_name"]), str(first["efo_id"]), str(first["disease_name"]))
        )
    return resolved


def select_disease_spotlights(
    top_proteins: Sequence[Mapping[str, Any]],
    *,
    preferred_accession: str | None = None,
) -> list[dict[str, Any]]:
    """Pick 3 diverse disease-linked spotlights (keeping preferred if linked)."""
    if not top_proteins:
        return []
    picks: list[dict[str, Any]] = []
    seen: set[str] = set()

    def _add(row: Mapping[str, Any]) -> None:
        acc = str(row["uniprot_accession"])
        if acc not in seen and len(picks) < 3:
            seen.add(acc)
            picks.append(dict(row))

    # 1. Include the currently selected protein first when it is linked to this disease.
    if preferred_accession:
        for row in top_proteins:
            if str(row["uniprot_accession"]) == preferred_accession:
                _add(row)
                break

    # 2. Pick one well-treated flagship (Ph3+ drugs) and one untapped candidate (0 drugs).
    for row in top_proteins:
        if int(row.get("total_drugs_phase3plus") or 0) > 0:
            _add(row)
            break
    for row in top_proteins:
        if int(row.get("total_drugs_any_phase") or 0) == 0:
            _add(row)
            break

    # 3. Fill remaining slot(s) with the highest-linked proteins for this disease.
    for row in top_proteins:
        if len(picks) >= 3:
            break
        _add(row)
    return picks


def build_story_map_chart(
    umap_points: Sequence[Mapping[str, Any]],
    landmarks: Sequence[Mapping[str, Any]],
    *,
    disease_label: str,
) -> go.Figure:
    """Build real 20k ESM-2 UMAP preview highlighting 3 disease-linked landmarks."""
    landmark_accs = {str(r["uniprot_accession"]) for r in landmarks}
    bg_untreated = [
        p
        for p in umap_points
        if int(p.get("total_drugs_phase3plus") or 0) == 0
        and str(p["uniprot_accession"]) not in landmark_accs
    ]
    bg_drugged = [
        p
        for p in umap_points
        if int(p.get("total_drugs_phase3plus") or 0) > 0
        and str(p["uniprot_accession"]) not in landmark_accs
    ]
    lm_pts = [p for p in umap_points if str(p["uniprot_accession"]) in landmark_accs]

    fig = go.Figure()
    if bg_untreated:
        fig.add_trace(  # pyright: ignore[reportUnknownMemberType]
            go.Scattergl(
                name=f"Other human proteins ({len(bg_untreated):,})",
                x=[float(p["umap_x"]) for p in bg_untreated],
                y=[float(p["umap_y"]) for p in bg_untreated],
                mode="markers",
                customdata=[
                    [
                        primitives.fmt_value(p.get("gene_symbol")),
                        str(p["uniprot_accession"]),
                        primitives.fmt_value(p.get("family_group")),
                    ]
                    for p in bg_untreated
                ],
                marker={
                    "size": 3.4,
                    "color": theme.SEMANTIC.evidence_correlative,
                    "opacity": 0.55,
                },
                hovertemplate=(
                    "<b>%{customdata[0]}</b> (%{customdata[1]})<br>%{customdata[2]}<extra></extra>"
                ),
            )
        )
    if bg_drugged:
        fig.add_trace(  # pyright: ignore[reportUnknownMemberType]
            go.Scattergl(
                name=f"Proteins with Phase 3-4 medicine ({len(bg_drugged):,})",
                x=[float(p["umap_x"]) for p in bg_drugged],
                y=[float(p["umap_y"]) for p in bg_drugged],
                mode="markers",
                customdata=[
                    [
                        primitives.fmt_value(p.get("gene_symbol")),
                        str(p["uniprot_accession"]),
                        int(p.get("total_drugs_phase3plus") or 0),
                    ]
                    for p in bg_drugged
                ],
                marker={"size": 4.2, "color": theme.SEMANTIC.drug, "opacity": 0.85},
                hovertemplate=(
                    "<b>%{customdata[0]}</b> (%{customdata[1]})<br>"
                    "Phase 3-4 medicines: %{customdata[2]}<extra></extra>"
                ),
            )
        )
    if lm_pts:
        # 1. Render landmarks in Scattergl so WebGL draws them above the background cloud.
        lm_sorted = sorted(lm_pts, key=lambda p: float(p["umap_y"]), reverse=True)
        fig.add_trace(  # pyright: ignore[reportUnknownMemberType]
            go.Scattergl(
                name=f"Featured {disease_label} proteins ({len(lm_sorted)})",
                x=[float(p["umap_x"]) for p in lm_sorted],
                y=[float(p["umap_y"]) for p in lm_sorted],
                mode="markers",
                customdata=[
                    [
                        primitives.fmt_value(p.get("gene_symbol")),
                        str(p["uniprot_accession"]),
                        primitives.fmt_value(p.get("protein_name")),
                        int(p.get("total_drugs_phase3plus") or 0),
                    ]
                    for p in lm_sorted
                ],
                marker={
                    "size": 14,
                    "color": theme.CHROME.canvas_bg,
                    "line": {"width": 2.6, "color": theme.CHROME.ink_primary},
                },
                hovertemplate=(
                    "<b>%{customdata[0]}</b> (%{customdata[1]})<br>"
                    "%{customdata[2]}<br>"
                    "Phase 3-4 medicines: %{customdata[3]}<extra></extra>"
                ),
            )
        )
        # 2. Place callout annotations above the WebGL layer with staggered leader lines.
        callout_offsets = ((-44, -46), (52, -40), (0, 48))
        for idx, pt in enumerate(lm_sorted):
            ax, ay = callout_offsets[idx % len(callout_offsets)]
            lbl = primitives.fmt_value(pt.get("gene_symbol") or pt["uniprot_accession"])
            fig.add_annotation(  # pyright: ignore[reportUnknownMemberType]
                x=float(pt["umap_x"]),
                y=float(pt["umap_y"]),
                text=f"<b>{lbl}</b>",
                showarrow=True,
                arrowhead=0,
                arrowwidth=1.3,
                arrowcolor=theme.CHROME.ink_primary,
                ax=ax,
                ay=ay,
                bgcolor=theme.CHROME.canvas_bg,
                bordercolor=theme.CHROME.ink_primary,
                borderwidth=1,
                borderpad=3,
                font={"size": 11, "color": theme.CHROME.ink_primary},
            )

    theme.apply_editorial_layout(
        fig,
        height=440,
        legend_mode="top",
        grid_axis="none",
        x_title="ESM-2 Sequence Similarity (UMAP 1)",
        y_title="ESM-2 Sequence Similarity (UMAP 2)",
    )
    fig.update_layout(legend={"itemsizing": "constant"})  # pyright: ignore[reportUnknownMemberType]
    fig.update_xaxes(showticklabels=False)  # pyright: ignore[reportUnknownMemberType]
    fig.update_yaxes(showticklabels=False)  # pyright: ignore[reportUnknownMemberType]
    return fig


def _spotlight_card_model(row: Mapping[str, Any]) -> primitives.SpotlightCard:
    """Convert a disease-linked protein row into a calm editorial spotlight card."""
    gene = primitives.fmt_value(row.get("gene_symbol"))
    acc = str(row["uniprot_accession"])
    ph3 = int(row.get("total_drugs_phase3plus") or 0)
    any_ph = int(row.get("total_drugs_any_phase") or 0)
    if ph3 > 0:
        badge_lbl = f"{ph3} Phase 3-4 Drugs"
        tone: primitives.BadgeTone = "clinical"
    elif any_ph > 0:
        badge_lbl = f"{any_ph} Phase 1-2 Drug(s)"
        tone = "neutral"
    else:
        badge_lbl = "No Clinical Drug"
        tone = "neutral"

    desc = str(row.get("tagline") or row.get("protein_name") or "").strip()
    if desc and not desc.endswith("."):
        desc = desc[0].upper() + desc[1:] + "."
    return primitives.SpotlightCard(
        eyebrow=f"{acc} | {primitives.fmt_value(row.get('family_group'))}",
        title=gene,
        body=desc or primitives.fmt_value(row.get("protein_name")),
        badge_label=badge_lbl,
        badge_tone=tone,
    )


@st.fragment
def _render_interactive_story(
    catalog: list[dict[str, Any]],
    lead_diseases: list[tuple[str, str, str]],
) -> None:
    """Interactive Chapters 2 and 3 reacting cleanly to disease selection."""
    lead_labels = [lbl for lbl, _, _ in lead_diseases]
    lead_map = {lbl: (efo, name) for lbl, efo, name in lead_diseases}

    # 1. Chapter 2 selector: 4 famous diseases + searchable dropdown for any other disease.
    c_pills, c_other = st.columns([2.2, 1.8], vertical_alignment="bottom")
    with c_pills:
        picked_lead = st.segmented_control(
            "Featured diseases",
            options=lead_labels,
            default=lead_labels[0],
            key="story_lead_disease",
        )
    other_options = ["Or pick any other disease..."] + [
        f"{d['disease_name']} ({d['target_count']:,} proteins)" for d in catalog
    ]
    other_to_item = {
        f"{d['disease_name']} ({d['target_count']:,} proteins)": (
            str(d["efo_id"]),
            str(d["disease_name"]),
        )
        for d in catalog
    }
    with c_other:
        picked_other = st.selectbox(
            "Explore all diseases (including niche conditions)",
            options=other_options,
            index=0,
            key="story_other_disease",
        )

    if picked_other != "Or pick any other disease..." and picked_other in other_to_item:
        active_efo, active_name = other_to_item[picked_other]
        active_display = active_name.capitalize()
    else:
        chosen_key = str(picked_lead or lead_labels[0])
        active_efo, active_name = lead_map[chosen_key]
        active_display = chosen_key

    snap = _load_disease_snapshot(active_efo)
    total_linked = snap["total_linked"]
    n_treated = snap["treated_ph3plus"]
    n_early = snap["early_trials"]
    n_untapped = snap["untapped"]

    st.subheader(
        f"In {active_display}, {total_linked:,} human proteins are linked to the disease - "
        f"and {n_untapped:,} have never been targeted by a clinical drug."
    )

    if total_linked > 0:
        primitives.proportional_bar(
            f"{active_display} - {total_linked:,} Linked Human Proteins",
            [
                primitives.BarSegment(
                    label="Drugged (Phase 3-4)",
                    count=n_treated,
                    pct=n_treated / total_linked * 100.0,
                    color_hex=theme.SEMANTIC.drug,
                ),
                primitives.BarSegment(
                    label="Early Clinical Trials (Phase 1-2)",
                    count=n_early,
                    pct=n_early / total_linked * 100.0,
                    color_hex=theme.SEMANTIC.protein,
                ),
                primitives.BarSegment(
                    label="Untapped (Zero Clinical Drugs)",
                    count=n_untapped,
                    pct=n_untapped / total_linked * 100.0,
                    color_hex=theme.SEMANTIC.null_gray,
                ),
            ],
        )

    # 2. Pick 3 diverse disease-linked spotlights (keeping active target if linked).
    active_acc = state.current_accession()
    spotlights = select_disease_spotlights(snap["top_proteins"], preferred_accession=active_acc)
    if spotlights:
        spot_cols = st.columns(len(spotlights), gap="medium")
        for col, row in zip(spot_cols, spotlights, strict=True):
            gene = primitives.fmt_value(row.get("gene_symbol"))
            acc = str(row["uniprot_accession"])
            with col:
                primitives.spotlight_card(_spotlight_card_model(row), min_height_px=156)
                if st.button(
                    f"Explore {gene} ({acc})",
                    key=f"story_spot_{active_efo}_{acc}",
                    width="stretch",
                ):
                    state.open_target(acc)

    # 3. Chapter 3: Real 20,428-protein ESM-2 UMAP highlighting the 3 disease-linked landmarks.
    primitives.chapter_spacer()
    primitives.section_eyebrow("Chapter 3 - Mapping Protein Families with AI")
    st.header("An AI language model read every human protein sequence and drew one map.")
    primitives.lead_text(
        "Each dot below is a real reviewed human protein positioned by our ESM-2 protein "
        "language model. Proteins that sit close together share similar amino-acid sequences "
        "and often belong to the same structural family."
    )
    st.caption(
        f"How to read this map: Light gray dots are human proteins with no Phase 3-4 "
        f"medicine yet. Emerald green dots are proteins that already have a Phase 3-4 "
        f"medicine. The 3 large white dots circled in black are the featured {active_display} "
        "proteins from Chapter 2, showing where they sit relative to already-drugged neighborhoods."
    )

    umap_points = _load_story_umap()
    map_fig = build_story_map_chart(
        umap_points,
        spotlights,
        disease_label=active_display,
    )
    st.plotly_chart(  # pyright: ignore[reportUnknownMemberType]
        map_fig,
        width="stretch",
        config=theme.plotly_config(interactive=True),
    )

    cta_l, _ = st.columns([1.6, 3.4])
    if cta_l.button(
        f"Open the Full {len(umap_points):,}-Protein Map",
        type="primary",
        key="story_open_map",
        width="stretch",
    ):
        state.open_page("map")


def render() -> None:
    """Render Page 1: Editorial Story Home Page."""
    breakdown = _load_proteome_breakdown()
    total = breakdown["total_proteins"]
    treated = breakdown["treated_ph3plus"]
    early = breakdown["early_trials"]
    untapped = breakdown["untapped"]
    unexplored_pct = ((early + untapped) / total * 100.0) if total else 0.0

    # 1. Chapter 1: Calm opening statement, 3 plain stats, and 1 proportional bar.
    primitives.section_eyebrow("Chapter 1 - The Human Proteome")
    st.title(
        f"{total:,} proteins build your body. Only {treated:,} have a Phase 3 or approved medicine."
    )
    primitives.lead_text(
        "Every heartbeat, thought, and immune defense is carried out by molecular machines "
        "called proteins. Medicines work by attaching to one specific protein to calm it down "
        "or restore its job. Most of the human proteome remains unexplored."
    )

    primitives.kpi_strip(
        [
            primitives.KpiItem(
                label="Human Proteins",
                value=f"{total:,}",
                caption="Reviewed human proteins from UniProt",
                help_text="Complete Swiss-Prot reviewed human reference proteome.",
            ),
            primitives.KpiItem(
                label="Phase 3-4 Medicines",
                value=f"{treated:,}",
                caption=f"{(treated / total * 100.0) if total else 0.0:.1f}% of the human proteome",
                help_text=(
                    "Human proteins targeted by at least one Phase 3 or approved "
                    "(Phase 4) medicine."
                ),
            ),
            primitives.KpiItem(
                label="Unexplored White-Space",
                value=f"{unexplored_pct:.1f}%",
                caption=f"{untapped:,} proteins have zero clinical drugs",
                help_text="Share of the human proteome without a Phase 3-4 medicine.",
            ),
        ]
    )

    if total > 0:
        primitives.proportional_bar(
            "Share of All Human Proteins Reached by Medicine",
            [
                primitives.BarSegment(
                    label="Drugged (Phase 3-4)",
                    count=treated,
                    pct=treated / total * 100.0,
                    color_hex=theme.SEMANTIC.drug,
                ),
                primitives.BarSegment(
                    label="Early Clinical Trials (Phase 1-2)",
                    count=early,
                    pct=early / total * 100.0,
                    color_hex=theme.SEMANTIC.protein,
                ),
                primitives.BarSegment(
                    label="Untapped (Zero Clinical Drugs)",
                    count=untapped,
                    pct=untapped / total * 100.0,
                    color_hex=theme.SEMANTIC.null_gray,
                ),
            ],
        )

    # 2. Chapters 2 and 3 (interactive disease story + real 20k ESM-2 UMAP landmarks).
    primitives.chapter_spacer()
    primitives.section_eyebrow("Chapter 2 - The Disease Gap")
    st.header("Explore which proteins are linked to a disease - and which ones are untouched.")
    primitives.lead_text(
        "Choose a familiar disease below, or search any condition in our catalog to see how "
        "many linked proteins have treatments today. Open Targets links include correlative "
        "expression and literature evidence as well as genetics, and loss-of-function tumor "
        "suppressors cannot be treated with standard inhibitors."
    )

    catalog = _load_disease_catalog()
    lead_diseases = resolve_lead_diseases(catalog)
    _render_interactive_story(catalog, lead_diseases)

    # 3. Chapter 4: Clean closing doorways.
    primitives.chapter_spacer()
    primitives.section_eyebrow("Chapter 4 - Explore at Your Own Depth")
    st.header("Read a single protein's story, or step into the Expert Lab.")
    primitives.lead_text(
        "Built on 9 public biomedical databases with transparent AI validation, including a "
        "0.91 ROC-AUC zero-shot benchmark on ~28,000 2+ star ClinVar missense variants "
        "(research use only) and release-to-release target tracking."
    )
    d1, d2, _ = st.columns([1.4, 1.6, 2.2])
    if d1.button("Explore a Protein", type="primary", key="story_go_protein", width="stretch"):
        state.open_target(state.current_accession())
    if d2.button("Enter Expert Lab (Biotech & ML)", key="story_go_expert", width="stretch"):
        state.open_page("expert")
    primitives.disclosure_note(
        "Preclinical research and educational workbench built on public databases. "
        "Not intended for clinical diagnosis or medical advice.",
        label="Research Scope",
    )
