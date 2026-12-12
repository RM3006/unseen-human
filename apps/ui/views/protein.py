"""Page 2: Explore a Protein (Calm 5-Step Linear Story).

Presents any of the 20,429 reviewed human proteins in a zero-redundancy linear flow:
1. What It Does (plain English primary, technical UniProt in quiet drawer)
2. 3D Shape and At a Glance (interactive 3Dmol.js AlphaFold model with 4-band
   plain-English pLDDT legend beside 3 clean orientation KPI cards)
3. Where It Works in the Body (nTPM explainer, Organ Activity Tiers bar, interactive
   organ highlighting on the anatomical body silhouette, and uniform organ meter cards)
4. Linked Diseases (therapeutic area pills, stable 3-tier crimson evidence chart,
   2-column disease cards, and top-ranked proteins per disease)
5. Existing Medicines and Clinical Trials (4-phase stacked bar, phase-colored trial
   pipeline cards, indication and status filters, and 3-column medicine cards)

Note: Specialist 4-tab dossier (views/target.py) is intentionally kept on hold for a
future version of the app.
"""

import math
from collections import Counter
from collections.abc import Mapping, Sequence
from typing import Any

import plotly.graph_objects as go  # pyright: ignore[reportMissingTypeStubs]
import streamlit as st

from apps.ui import data, state, theme
from apps.ui.components import body_map, primitives, structure_3d

_LEAD_PROTEINS: tuple[tuple[str, str], ...] = (
    ("EGFR", "P00533"),
    ("Insulin", "P01308"),
    ("TP53", "P04637"),
    ("BRCA2", "P51587"),
)


@st.cache_data(ttl="6h", show_spinner=False)
def _load_profile(accession: str) -> dict[str, Any] | None:
    return data.fetch_target_profile_v2(state.get_conn(), accession)


@st.cache_data(ttl="6h", show_spinner=False)
def _load_diseases(accession: str) -> list[dict[str, Any]]:
    return data.fetch_target_disease_evidence(state.get_conn(), accession)


@st.cache_data(ttl="6h", show_spinner=False)
def _load_drugs(accession: str) -> list[dict[str, Any]]:
    return data.fetch_target_drugs(state.get_conn(), accession)


@st.cache_data(ttl="6h", show_spinner=False)
def _load_tissues(accession: str) -> list[dict[str, Any]]:
    return data.fetch_target_tissues(state.get_conn(), accession)


@st.cache_data(ttl="6h", show_spinner=False)
def _load_search_hits(query: str) -> list[dict[str, Any]]:
    return data.search_proteins(state.get_conn(), query)


@st.cache_data(ttl="6h", show_spinner=False)
def _load_pipeline(accession: str, efo_id: str) -> dict[str, Any]:
    return data.fetch_disease_clinical_pipeline(state.get_conn(), accession, efo_id)


def phase_display_label(max_phase: Any, *, none_label: str = "Untapped (No drug)") -> str:
    """Format numeric Open Targets clinical trial phase cleanly using unified phase labels."""
    if max_phase is None:
        return none_label
    phase = max(0, min(4, int(max_phase)))
    return theme.DRUG_PHASE_STYLES[phase][0]


def build_clinical_pipeline_stages(
    drugs: Sequence[Mapping[str, Any]],
) -> list[primitives.PipelineStage]:
    """Bucket a protein's clinical-trial medicines into a 4-stage human trial ladder."""
    buckets: dict[int, list[str]] = {1: [], 2: [], 3: [], 4: []}
    for drug in drugs:
        raw_phase = drug.get("target_max_phase")
        if raw_phase is None:
            raw_phase = drug.get("max_phase")
        if raw_phase is None:
            continue
        phase = int(raw_phase)
        if phase < 1:
            continue
        phase = min(4, phase)
        name = primitives.fmt_value(drug.get("drug_name") or drug.get("chembl_id"))
        if name not in buckets[phase]:
            buckets[phase].append(name)

    return [
        primitives.PipelineStage(
            stage_label=theme.DRUG_PHASE_STYLES[idx][0],
            count=len(buckets[idx]),
            drug_names=tuple(buckets[idx]),
            is_active=len(buckets[idx]) > 0,
            phase=idx,
        )
        for idx in (1, 2, 3, 4)
    ]


def build_top_organs_chart(
    tissues: Sequence[Mapping[str, Any]],
    *,
    selected_tissue: str | None = None,
    top_n: int = 8,
) -> go.Figure:
    """Build Top-N organs horizontal bar chart synced to organ tier colors and highlight."""
    expressed = [t for t in tissues if float(t.get("ntpm") or 0.0) >= 1.0]
    subset = list(expressed[:top_n])
    sel_lower = selected_tissue.strip().lower() if selected_tissue else None

    # 1. Include a highlighted lower-ranked organ at the bottom if outside the Top-N.
    if sel_lower and not any(str(r["tissue_name"]).strip().lower() == sel_lower for r in subset):
        for row in tissues:
            if str(row["tissue_name"]).strip().lower() == sel_lower:
                subset.append(row)
                break

    subset.reverse()

    fig = go.Figure()
    if subset:
        bar_colors: list[str] = []
        bar_opacities: list[float] = []
        for row in subset:
            ntpm = float(row.get("ntpm") or 0.0)
            _, tier_color = body_map.organ_activity_tier(ntpm)
            is_sel = sel_lower is not None and str(row["tissue_name"]).strip().lower() == sel_lower
            bar_colors.append(tier_color)
            bar_opacities.append(1.0 if (sel_lower is None or is_sel) else 0.35)

        fig.add_trace(  # pyright: ignore[reportUnknownMemberType]
            go.Bar(
                y=[str(r["tissue_name"]).title() for r in subset],
                x=[float(r.get("ntpm") or 0.0) for r in subset],
                orientation="h",
                marker={
                    "color": bar_colors,
                    "opacity": bar_opacities,
                },
                hovertemplate="<b>%{y}</b><br>Activity: %{x:,.1f} nTPM<extra></extra>",
            )
        )
    theme.apply_editorial_layout(
        fig,
        height=420,
        legend_mode="none",
        grid_axis="x",
        x_title="RNA Activity in Organ (nTPM)",
    )
    fig.update_xaxes(rangemode="tozero")  # pyright: ignore[reportUnknownMemberType]
    return fig


def build_medicine_cards(drugs: Sequence[Mapping[str, Any]]) -> list[primitives.MedicineCard]:
    """Convert raw drug rows into color-coded visual cards with 4-step clinical phase dots."""
    cards: list[primitives.MedicineCard] = []
    for d in drugs:
        raw_phase = d.get("target_max_phase")
        if raw_phase is None:
            raw_phase = d.get("max_phase")
        phase = int(raw_phase) if raw_phase is not None else -1
        safety_lbl: str | None = None
        safety_tone: primitives.BadgeTone = "neutral"
        if d.get("has_been_withdrawn"):
            safety_lbl, safety_tone = "Withdrawn", "danger"
        elif d.get("has_black_box_warning"):
            safety_lbl, safety_tone = "Black-Box Warning", "caution"
        cards.append(
            primitives.MedicineCard(
                name=primitives.fmt_value(d.get("drug_name") or d.get("chembl_id")),
                stage_label=phase_display_label(raw_phase, none_label="Unknown Phase"),
                phase=phase,
                modality=primitives.fmt_value(d.get("modality")),
                action=primitives.fmt_value(d.get("action_type")),
                safety_label=safety_lbl,
                safety_tone=safety_tone,
            )
        )
    return cards


def _disease_strength_tier(score: float) -> tuple[str, str]:
    """Map an Open Targets overall evidence score to a stable crimson strength tier."""
    if score >= 0.70:
        return ("Strong link (>= 0.70)", theme.SEMANTIC.disease)
    if score >= 0.40:
        return ("Moderate link (0.40-0.69)", theme.SEMANTIC.scale_risk_mid)
    return ("Emerging link (< 0.40)", theme.SEMANTIC.null_gray)


def build_disease_area_chart(
    diseases: Sequence[Mapping[str, Any]], *, top_n: int = 10
) -> go.Figure:
    """Build a top linked diseases bar chart colored by stable crimson evidence-strength tiers."""
    subset = list(diseases[:top_n])
    subset.reverse()
    y_order = [primitives.fmt_value(d.get("disease_name")).capitalize() for d in subset]

    tiers = (
        ("Strong link (>= 0.70)", theme.SEMANTIC.disease),
        ("Moderate link (0.40-0.69)", theme.SEMANTIC.scale_risk_mid),
        ("Emerging link (< 0.40)", theme.SEMANTIC.null_gray),
    )

    fig = go.Figure()
    for tier_name, tier_color in tiers:
        tier_rows = [
            d
            for d in subset
            if _disease_strength_tier(float(d.get("overall_score") or 0.0))[0] == tier_name
        ]
        if not tier_rows:
            continue
        fig.add_trace(  # pyright: ignore[reportUnknownMemberType]
            go.Bar(
                name=tier_name,
                y=[primitives.fmt_value(d.get("disease_name")).capitalize() for d in tier_rows],
                x=[float(d.get("overall_score") or 0.0) for d in tier_rows],
                customdata=[
                    primitives.fmt_value(d.get("therapeutic_area")).capitalize() for d in tier_rows
                ],
                orientation="h",
                marker_color=tier_color,
                hovertemplate=(
                    "<b>%{y}</b><br>Evidence link: %{x:.2f}<br>Area: %{customdata}<extra></extra>"
                ),
            )
        )
    theme.apply_editorial_layout(
        fig,
        height=320,
        legend_mode="top",
        grid_axis="x",
        x_title="Open Targets Evidence Link Strength (0 to 1)",
    )
    fig.update_layout(barmode="stack")  # pyright: ignore[reportUnknownMemberType]
    fig.update_xaxes(range=[0.0, 1.05])  # pyright: ignore[reportUnknownMemberType]
    fig.update_yaxes(  # pyright: ignore[reportUnknownMemberType]
        categoryorder="array",
        categoryarray=y_order,
    )
    return fig


def build_organ_meter_rows(
    tissues: Sequence[Mapping[str, Any]],
    *,
    selected_tissue: str | None = None,
) -> list[primitives.MeterRow]:
    """Convert HPA tissue rows into color-tiered log-scaled activity meter cards."""
    max_ntpm = max((float(t.get("ntpm") or 0.0) for t in tissues), default=0.0)
    denom = math.log1p(max_ntpm) if max_ntpm > 0.0 else 1.0
    sel_lower = selected_tissue.strip().lower() if selected_tissue else None
    rows: list[primitives.MeterRow] = []
    for t in tissues:
        ntpm = float(t.get("ntpm") or 0.0)
        tier_lbl, tier_color = body_map.organ_activity_tier(ntpm)
        tone: primitives.BadgeTone = "clinical" if ntpm >= 50.0 else "neutral"
        pct = (math.log1p(ntpm) / denom * 100.0) if ntpm >= 1.0 else 0.0
        t_name = str(t["tissue_name"])
        rows.append(
            primitives.MeterRow(
                title=t_name.title(),
                value_label=f"{ntpm:,.1f} nTPM",
                fill_pct=pct,
                fill_hex=tier_color,
                tag_label=tier_lbl,
                tag_tone=tone,
                is_highlighted=(sel_lower is not None and t_name.strip().lower() == sel_lower),
            )
        )
    return rows


def _on_lead_pill_change(lead_to_acc: Mapping[str, str]) -> None:
    """Switch active protein when the user clicks a featured protein pill."""
    picked = st.session_state.get("prot_lead_pills")
    if isinstance(picked, str) and picked in lead_to_acc:
        state.set_accession(lead_to_acc[picked])
        st.session_state["prot_search_query"] = ""
        st.session_state.pop("prot_search_hit", None)


def _on_search_hit_change(hit_map: Mapping[str, str]) -> None:
    """Switch active protein immediately when the user picks a search result."""
    chosen = st.session_state.get("prot_search_hit")
    if isinstance(chosen, str) and chosen in hit_map:
        state.set_accession(hit_map[chosen])
        st.session_state["prot_lead_pills"] = None


def _render_protein_selector(current_acc: str) -> None:
    """Render 4 instant lead protein pills plus live search across all 20,429 proteins."""
    lead_labels = [lbl for lbl, _ in _LEAD_PROTEINS]
    acc_to_lead = {acc: lbl for lbl, acc in _LEAD_PROTEINS}
    lead_to_acc = dict(_LEAD_PROTEINS)

    # 1. Sync featured pill highlight to current_acc before rendering so non-lead proteins stick.
    st.session_state["prot_lead_pills"] = acc_to_lead.get(current_acc)

    with st.container(key="uh_filter_bar"):
        c_pills, c_search, c_pick = st.columns([2.1, 1.5, 2.4], vertical_alignment="bottom")

        with c_pills:
            st.segmented_control(
                "Featured human proteins",
                options=lead_labels,
                key="prot_lead_pills",
                on_change=_on_lead_pill_change,
                args=(lead_to_acc,),
            )

        with c_search:
            query = st.text_input(
                "Search any of 20,429 proteins",
                placeholder="Name, gene, or UniProt ID...",
                key="prot_search_query",
            )
        hits = _load_search_hits(query.strip()) if query.strip() else []
        with c_pick:
            if hits:
                placeholder = f"Select from {len(hits)} matching proteins..."
                hit_map: dict[str, str] = {}
                hit_labels: list[str] = [placeholder]
                for h in hits:
                    lbl = (
                        f"{primitives.fmt_value(h.get('gene_symbol'))} "
                        f"({h['uniprot_accession']}) | "
                        f"{primitives.fmt_value(h.get('protein_name'))}"
                    )
                    hit_labels.append(lbl)
                    hit_map[lbl] = str(h["uniprot_accession"])

                # 2. Reset stale dropdown selection whenever a new search query changes the list.
                current_choice = st.session_state.get("prot_search_hit")
                if current_choice not in hit_labels:
                    st.session_state["prot_search_hit"] = placeholder

                st.selectbox(
                    "Matching proteins",
                    options=hit_labels,
                    key="prot_search_hit",
                    on_change=_on_search_hit_change,
                    args=(hit_map,),
                )
            else:
                empty_msg = (
                    f"No matches for '{query.strip()}'"
                    if query.strip()
                    else f"Viewing {current_acc} - type to search all 20,429"
                )
                st.selectbox(
                    "Matching proteins",
                    options=[empty_msg],
                    index=0,
                    disabled=True,
                    key="prot_search_placeholder",
                )


def _toggle_bool_state(key: str) -> None:
    """Invert a boolean expand/collapse flag in Streamlit session state."""
    st.session_state[key] = not bool(st.session_state.get(key, False))


def _render_orientation_kpis(profile: Mapping[str, Any], *, height_px: int = 495) -> None:
    """Render 3 static orientation KPI cards vertically aligned with the 3D AlphaFold card."""
    n_ph3 = int(profile.get("total_drugs_phase3plus") or 0)
    n_any = int(profile.get("total_drugs_any_phase") or 0)
    n_dis = int(profile.get("total_diseases") or 0)
    top_organ = primitives.fmt_value(profile.get("top_tissue"))
    top_organ_display = top_organ.title() if top_organ != primitives.NULL_PLACEHOLDER else top_organ

    primitives.kpi_stack(
        [
            primitives.KpiItem(
                label="Existing Medicines",
                value=f"{n_ph3:,}",
                caption=f"{n_any:,} total across all clinical phases (see Step 5)",
                help_text=(
                    "Phase 3 and approved (Phase 4) medicines acting directly on this protein."
                ),
                accent_hex=theme.SEMANTIC.drug,
            ),
            primitives.KpiItem(
                label="Linked Diseases",
                value=f"{n_dis:,}",
                caption="Direct evidence links in Open Targets (see Step 4)",
                help_text="Diseases with direct target-disease evidence in Open Targets.",
                accent_hex=theme.SEMANTIC.disease,
            ),
            primitives.KpiItem(
                label="Top Expression Organ (mRNA)",
                value=top_organ_display,
                caption="Highest bulk mRNA expression in HPA (see Step 3)",
                help_text=(
                    "Organ with highest consensus bulk mRNA expression in the Human Protein Atlas."
                ),
                accent_hex=theme.SEMANTIC.protein,
            ),
        ],
        height_px=height_px,
        gap_px=16,
    )


def _on_organ_select_change(select_key: str, state_key: str, select_map: Mapping[str, str]) -> None:
    """Sync highlighted organ state when the user picks any tissue from the organ selector."""
    picked = st.session_state.get(select_key)
    tissue = select_map.get(picked) if isinstance(picked, str) else None
    st.session_state[state_key] = tissue


@st.fragment
def _render_step3_body_organs(accession: str, tissues: Sequence[Mapping[str, Any]]) -> None:
    """Step 3: Activity tiers with built-in nTPM note, body silhouette, and synced organ cards."""
    if not tissues:
        primitives.empty_state(
            "No organ expression measurements available",
            "This protein was not mapped in Human Protein Atlas consensus tissue data.",
        )
        return

    # 1. Show Organ Activity Tiers bar with plain-English nTPM definition built inside the card.
    n_tis = len(tissues)
    n_high = sum(1 for t in tissues if float(t.get("ntpm") or 0.0) >= 50.0)
    n_mod = sum(1 for t in tissues if 10.0 <= float(t.get("ntpm") or 0.0) < 50.0)
    n_low = sum(1 for t in tissues if 1.0 <= float(t.get("ntpm") or 0.0) < 10.0)
    n_none = n_tis - n_high - n_mod - n_low
    primitives.proportional_bar(
        f"Organ Activity Tiers Across {n_tis:,} Healthy Human Tissues",
        [
            primitives.BarSegment(
                "High (>=50 nTPM)", n_high, n_high / n_tis * 100.0, theme.SEMANTIC.protein
            ),
            primitives.BarSegment(
                "Moderate (10-50)",
                n_mod,
                n_mod / n_tis * 100.0,
                theme.MAP_CATEGORICAL_PALETTE[5],
            ),
            primitives.BarSegment(
                "Low (1-10)", n_low, n_low / n_tis * 100.0, theme.CHROME.ink_muted
            ),
            primitives.BarSegment(
                "Not detected (<1)", n_none, n_none / n_tis * 100.0, theme.SEMANTIC.null_gray
            ),
        ],
        note=(
            "What is nTPM? Normalized Transcripts Per Million measures bulk mRNA expression "
            "across healthy organs (0 = off, 1-10 = low, 10-50 = moderate, 50+ = high). "
            "Note: bulk mRNA does not always equal protein abundance, and secreted proteins "
            "(like insulin) are made in one organ but act systemically."
        ),
    )

    # 2. Place pure human body silhouette beside a single organ selector and top 6 organ cards.
    state_key = f"prot_sel_organ_{accession}"
    select_key = f"prot_organ_select_{accession}"
    expand_key = f"prot_org_show_all_{accession}"

    placeholder = "All organs (full body overview)"
    select_labels: list[str] = [placeholder]
    select_map: dict[str, str] = {}
    for t in tissues:
        t_name = str(t["tissue_name"])
        ntpm = float(t.get("ntpm") or 0.0)
        tier_lbl, _ = body_map.organ_activity_tier(ntpm)
        lbl = f"{t_name.title()} ({ntpm:,.1f} nTPM | {tier_lbl})"
        select_labels.append(lbl)
        select_map[lbl] = t_name

    selected_tissue_raw = st.session_state.get(state_key)
    selected_tissue = str(selected_tissue_raw) if isinstance(selected_tissue_raw, str) else None

    c_body, c_right = st.columns([0.85, 1.35], gap="large", vertical_alignment="top")
    with c_body:
        body_map.render_body_map(tissues, selected_tissue=selected_tissue, height=405)
    with c_right:
        c_sel, c_chk = st.columns([2.2, 1.05], gap="medium", vertical_alignment="bottom")
        with c_sel:
            st.selectbox(
                f"Highlight any of all {n_tis:,} organs on the human body",
                options=select_labels,
                key=select_key,
                on_change=_on_organ_select_change,
                args=(select_key, state_key, select_map),
            )
        with c_chk:
            active_only = st.checkbox(
                "Active only (>= 1 nTPM)",
                value=True,
                key=f"prot_org_active_{accession}",
            )

        organ_slice = (
            [t for t in tissues if float(t.get("ntpm") or 0.0) >= 1.0]
            if active_only
            else list(tissues)
        )
        show_all = bool(st.session_state.get(expand_key, False))
        if organ_slice:
            primitives.meter_grid(
                build_organ_meter_rows(organ_slice[:8], selected_tissue=selected_tissue),
                columns=2,
                tile_height_px=75,
                flush_margin=True,
            )
        else:
            st.caption("No organs exceed 1.0 nTPM for this protein; uncheck above to view all.")

    # 3. Place expand button flush bottom-left below the silhouette, keeping identical card height.
    if organ_slice and len(organ_slice) > 8:
        st.button(
            "Show top 8 organs" if show_all else f"Show all {len(organ_slice):,} organs",
            key=f"prot_org_btn_{accession}",
            on_click=_toggle_bool_state,
            args=(expand_key,),
        )
        if show_all:
            primitives.meter_grid(
                build_organ_meter_rows(organ_slice[8:], selected_tissue=selected_tissue),
                columns=3,
                tile_height_px=75,
            )


@st.fragment
def _render_step4_linked_diseases(
    profile: Mapping[str, Any],
    diseases: Sequence[Mapping[str, Any]],
) -> None:
    """Step 4: Therapeutic area filter, 3-tier crimson chart, disease cards, and top proteins."""
    acc = str(profile["uniprot_accession"])
    if not diseases:
        primitives.empty_state(
            "No major disease links recorded for this protein",
            (
                "This protein has zero direct Open Targets disease links clearing "
                "the 0.10 score floor."
            ),
        )
        return

    # 1. Filter linked diseases by therapeutic area using stable crimson strength colors.
    area_counts = Counter(primitives.fmt_value(d.get("therapeutic_area")) for d in diseases)
    top_areas = [area for area, _ in area_counts.most_common(6)]
    area_opts = ["All areas"] + [a.capitalize() for a in top_areas]
    chosen_area = st.segmented_control(
        "Filter by therapeutic area",
        options=area_opts,
        default="All areas",
        key=f"prot_dis_area_{acc}",
    )
    if chosen_area and chosen_area != "All areas":
        area_lower = chosen_area.lower()
        filtered_dis = [
            d
            for d in diseases
            if primitives.fmt_value(d.get("therapeutic_area")).lower() == area_lower
        ]
    else:
        filtered_dis = list(diseases)

    st.plotly_chart(  # pyright: ignore[reportUnknownMemberType]
        build_disease_area_chart(filtered_dis, top_n=10),
        width="stretch",
        config=theme.plotly_config(interactive=False),
    )

    # 2. Show only top 2 rows (4 disease cards) by default with a button below for the full list.
    dis_expand_key = f"prot_dis_show_all_{acc}"
    show_all_dis = bool(st.session_state.get(dis_expand_key, False))
    dis_slice = filtered_dis if show_all_dis else filtered_dis[:4]
    dis_meters = [
        primitives.MeterRow(
            title=primitives.fmt_value(d.get("disease_name")).capitalize(),
            value_label=f"{float(d.get('overall_score') or 0.0):.2f}",
            fill_pct=float(d.get("overall_score") or 0.0) * 100.0,
            fill_hex=_disease_strength_tier(float(d.get("overall_score") or 0.0))[1],
            tag_label=primitives.fmt_value(d.get("therapeutic_area")).capitalize(),
            tag_tone="neutral",
        )
        for d in dis_slice
    ]
    primitives.meter_grid(dis_meters, columns=2)
    # 3. Stack the inverted primary comparison button cleanly below the expand-list button.
    if len(filtered_dis) > 4:
        st.button(
            (
                "Show top 4 diseases"
                if show_all_dis
                else f"Show all {len(filtered_dis):,} linked diseases"
            ),
            key=f"prot_dis_btn_{acc}",
            on_click=_toggle_bool_state,
            args=(dis_expand_key,),
        )
    cmp_key = f"prot_dis_cmp_open_{acc}"
    show_cmp = bool(st.session_state.get(cmp_key, False))
    st.button(
        (
            "Hide disease protein comparison"
            if show_cmp
            else "Compare other top human proteins linked to a specific disease"
        ),
        key=f"prot_dis_cmp_btn_{acc}",
        type="primary",
        on_click=_toggle_bool_state,
        args=(cmp_key,),
    )

    if show_cmp:
        with st.container(key=f"uh_tile_dis_cmp_{acc}"):
            disease_opts = [
                (
                    f"{str(d['disease_name']).capitalize()} "
                    f"(Link {primitives.fmt_number(d.get('overall_score'), decimals=2)})"
                )
                for d in diseases
            ]
            picked_lbl = st.selectbox(
                "Choose a disease to rank its top linked proteins",
                options=disease_opts,
                index=0,
                key=f"prot_dis_landscape_{acc}",
            )
            picked_dis = diseases[disease_opts.index(picked_lbl)]
            picked_efo = str(picked_dis["efo_id"])
            pipeline = _load_pipeline(acc, picked_efo)
            top_dis_proteins: list[dict[str, Any]] = pipeline["top_disease_proteins"]

            if top_dis_proteins:
                ranked_rows = [
                    {
                        "Gene": primitives.fmt_value(p.get("gene_symbol")),
                        "UniProt ID": str(p["uniprot_accession"]),
                        "Protein": primitives.fmt_value(p.get("protein_name")),
                        "Link Strength": p.get("overall_score"),
                        "Medicine Stage": phase_display_label(p.get("max_drug_phase")),
                        "Phase 3-4 / All Drugs": (
                            f"{int(p.get('total_drugs_phase3plus') or 0)} / "
                            f"{int(p.get('total_drugs_any_phase') or 0)}"
                        ),
                    }
                    for p in top_dis_proteins
                ]
                st.dataframe(
                    ranked_rows,
                    hide_index=True,
                    height=320,
                    width="stretch",
                    column_config={
                        "Link Strength": st.column_config.NumberColumn(
                            "Link Strength", format="%.2f"
                        )
                    },
                )
                jl, jr = st.columns([3.4, 1.2], vertical_alignment="bottom")
                jump_opts = [
                    f"{primitives.fmt_value(p.get('gene_symbol'))} ({p['uniprot_accession']}) | "
                    f"{phase_display_label(p.get('max_drug_phase'))}"
                    for p in top_dis_proteins
                ]
                pick_jump = jl.selectbox(
                    "Jump to another protein linked to this disease",
                    options=jump_opts,
                    index=0,
                    key=f"prot_pipe_jump_{acc}_{picked_efo}",
                )
                jump_acc = str(top_dis_proteins[jump_opts.index(pick_jump)]["uniprot_accession"])
                if jr.button(
                    "Explore Protein",
                    key=f"prot_pipe_go_{acc}_{picked_efo}",
                    disabled=jump_acc == acc,
                    width="stretch",
                ):
                    state.open_target(jump_acc)


@st.fragment
def _render_step5_medicines_and_trials(
    profile: Mapping[str, Any],
    drugs: Sequence[Mapping[str, Any]],
    diseases: Sequence[Mapping[str, Any]],
) -> None:
    """Step 5: Clinical stages bar, 4-stage pipeline, disease/text filters, and medicine cards."""
    acc = str(profile["uniprot_accession"])
    gene = primitives.fmt_value(profile.get("gene_symbol"))

    if not drugs:
        primitives.empty_state(
            "No clinical medicines target this protein yet",
            (
                "Zero approved or clinical-trial drugs directly target this single protein in "
                "Open Targets (multi-subunit complex targets may be represented differently)."
            ),
        )
        return

    # 1. Show clinical-stage proportional bar and 4-stage human trial ladder (no Phase 0 coercion).
    all_cards = build_medicine_cards(drugs)
    n_total = len(all_cards)
    phase_counts = {
        4: sum(1 for c in all_cards if c.phase >= 4),
        3: sum(1 for c in all_cards if c.phase == 3),
        2: sum(1 for c in all_cards if c.phase == 2),
        1: sum(1 for c in all_cards if c.phase == 1),
        0: sum(1 for c in all_cards if c.phase == 0),
        -1: sum(1 for c in all_cards if c.phase < 0),
    }
    bar_segments = [
        primitives.BarSegment(
            theme.DRUG_PHASE_STYLES[p][0],
            phase_counts[p],
            phase_counts[p] / n_total * 100.0,
            theme.DRUG_PHASE_STYLES[p][1],
        )
        for p in (4, 3, 2, 1)
    ]
    if phase_counts[0] > 0:
        bar_segments.append(
            primitives.BarSegment(
                theme.DRUG_PHASE_STYLES[0][0],
                phase_counts[0],
                phase_counts[0] / n_total * 100.0,
                theme.DRUG_PHASE_STYLES[0][1],
            )
        )
    if phase_counts[-1] > 0:
        bar_segments.append(
            primitives.BarSegment(
                "Unknown Phase",
                phase_counts[-1],
                phase_counts[-1] / n_total * 100.0,
                theme.SEMANTIC.null_gray,
            )
        )
    primitives.proportional_bar(
        f"Clinical Development Stages ({n_total:,} Medicines Targeting {gene})",
        bar_segments,
    )
    n_withdrawn = sum(1 for d in drugs if bool(d.get("has_been_withdrawn")))
    n_blackbox = sum(1 for d in drugs if bool(d.get("has_black_box_warning")))
    if n_withdrawn > 0 or n_blackbox > 0:
        warn_badges: list[tuple[str, primitives.BadgeTone]] = []
        if n_withdrawn > 0:
            warn_badges.append((f"{n_withdrawn:,} Withdrawn Drug(s)", "danger"))
        if n_blackbox > 0:
            warn_badges.append((f"{n_blackbox:,} Black-Box Warning(s)", "caution"))
        primitives.badge_row(warn_badges)
    primitives.clinical_pipeline(build_clinical_pipeline_stages(drugs))

    # 2. Filter the medicine cards below by disease indication and development phase.
    active_drugs: Sequence[Mapping[str, Any]] = drugs
    history_rows: list[dict[str, Any]] = []
    filter_note: str | None = None
    phase_options = [theme.DRUG_PHASE_STYLES[p][0] for p in (4, 3, 2, 1, 0)]
    label_to_phase: dict[str, int] = {theme.DRUG_PHASE_STYLES[p][0]: p for p in (4, 3, 2, 1, 0)}
    if phase_counts[-1] > 0:
        phase_options.append("Unknown Phase")
        label_to_phase["Unknown Phase"] = -1

    c_ind, c_phase = st.columns([1.35, 1.25], gap="medium", vertical_alignment="bottom")
    with c_ind:
        if diseases:
            all_opt = f"All diseases ({n_total:,} medicines)"
            dis_opts = [all_opt] + [
                f"{str(d['disease_name']).capitalize()} "
                f"(Link {primitives.fmt_number(d.get('overall_score'), decimals=2)})"
                for d in diseases
            ]
            chosen_ind = st.selectbox(
                "Filter medicines by disease indication",
                options=dis_opts,
                index=0,
                key=f"prot_med_ind_{acc}",
            )
            if chosen_ind != all_opt:
                picked_dis = diseases[dis_opts.index(chosen_ind) - 1]
                picked_efo = str(picked_dis["efo_id"])
                picked_dis_name = str(picked_dis["disease_name"])
                pipeline = _load_pipeline(acc, picked_efo)
                all_target_drugs: list[dict[str, Any]] = pipeline["drugs"]
                ind_drugs = [d for d in all_target_drugs if bool(d.get("matches_disease"))]
                history_rows = pipeline["phase_history"]
                active_drugs = ind_drugs
                if ind_drugs:
                    filter_note = (
                        f"Showing {len(ind_drugs):,} medicines targeting {gene} "
                        f"specifically tagged to {picked_dis_name}."
                    )
                else:
                    filter_note = (
                        f"No medicines in our catalog are specifically tagged to "
                        f"{picked_dis_name} on {gene}."
                    )
    with c_phase:
        selected_phase_labels = st.multiselect(
            "Filter by development status",
            options=phase_options,
            default=[],
            placeholder="All development phases",
            key=f"prot_med_phases_{acc}",
        )

    if filter_note:
        st.caption(filter_note)

    if history_rows:
        with st.expander(
            f"Recorded clinical phase transitions for {gene} ({len(history_rows)})",
            expanded=False,
        ):
            h_tbl = [
                {
                    "Releases": f"{h['release_from']} -> {h['release_to']}",
                    "Medicine": primitives.fmt_value(h.get("drug_name") or h.get("chembl_id")),
                    "Previous": phase_display_label(h.get("phase_old")),
                    "Updated": phase_display_label(h.get("phase_new")),
                    "Change": str(h["change_label"]),
                }
                for h in history_rows
            ]
            st.dataframe(h_tbl, hide_index=True, height=220, width="stretch")

    # 3. Show top 6 medicine cards (2 rows of 3) by default with a button below to reveal all.
    filtered = build_medicine_cards(active_drugs)
    if selected_phase_labels:
        allowed_phases = {label_to_phase[lbl] for lbl in selected_phase_labels}
        filtered = [
            c for c in filtered if (min(4, c.phase) if c.phase >= 0 else -1) in allowed_phases
        ]

    med_expand_key = f"prot_med_show_all_{acc}"
    show_all = bool(st.session_state.get(med_expand_key, False))
    visible = filtered if show_all else filtered[:6]
    if visible:
        primitives.medicine_grid(visible)
        if len(filtered) > 6:
            st.button(
                "Show top 6 medicines" if show_all else f"Show all {len(filtered):,} medicines",
                key=f"prot_med_btn_{acc}",
                on_click=_toggle_bool_state,
                args=(med_expand_key,),
            )
    else:
        st.caption("No medicines match the selected disease and development status filters.")


def render() -> None:
    """Render Page 2: Explore a Protein (6-step linear narrative + opt-in Expert Evidence)."""
    accession = state.current_accession()
    st.query_params["accession"] = accession

    primitives.section_eyebrow("Explore a Protein")
    st.title("Understand any human protein, step by step.")
    _render_protein_selector(accession)

    profile = _load_profile(accession)
    if profile is None:
        primitives.empty_state(
            f"Protein {accession} not found",
            "Use the search bar above to open any of the ~20,400 reviewed human proteins.",
        )
        return

    drugs = _load_drugs(accession)
    diseases = _load_diseases(accession)
    tissues = _load_tissues(accession)

    gene = primitives.fmt_value(profile.get("gene_symbol"))
    name = primitives.fmt_value(profile.get("protein_name"))
    seq_len = int(profile.get("sequence_length") or 0)

    # 1. Step 1 - What It Does (plain-English AI rewrite paired with verbatim UniProt reference).
    primitives.chapter_spacer()
    primitives.section_eyebrow(
        f"Step 1 - What It Does | {accession} | "
        f"{primitives.fmt_value(profile.get('family_group'))} | {seq_len:,} Amino Acids"
    )
    st.header(f"{gene} - {name}")
    primitives.lead_text(primitives.fmt_value(profile.get("function_friendly")))
    st.caption(
        "Plain-English summary rewritten by AI from UniProt (93% audited faithfulness; "
        "expand below for verbatim UniProt reference)."
    )

    with st.expander("Read technical UniProt reference (scientific wording)", expanded=False):
        st.write(primitives.fmt_value(profile.get("function_raw")))

    # 2. Step 2 - 3D Shape (left) and 3 clean orientation KPI cards (right).
    primitives.chapter_spacer()
    primitives.section_eyebrow("Step 2 - 3D Shape & At a Glance")
    st.header("How this protein folds in three dimensions")
    primitives.lead_text(
        "Drag to rotate and scroll to zoom the 3D AlphaFold model. The three summary cards "
        "preview what you can explore in detail in Steps 3, 4, and 5 below."
    )

    c_3d, c_stats = st.columns([1.3, 0.8], gap="large", vertical_alignment="top")
    with c_3d:
        structure_3d.render_structure_viewer(accession, color_mode="plddt", height=495)
    with c_stats:
        _render_orientation_kpis(profile)

    # 3. Step 3 - Organ Expression Profile (bulk mRNA nTPM guide, silhouette, organ meters).
    primitives.chapter_spacer()
    primitives.section_eyebrow("Step 3 - Organ Expression Profile (Bulk mRNA)")
    st.header("Where this gene is expressed across organs (bulk mRNA)")
    primitives.lead_text(
        "See how broadly this gene's mRNA is expressed across healthy human tissues, then "
        "highlight any organ on the anatomical silhouette to inspect its consensus nTPM level."
    )
    _render_step3_body_organs(accession, tissues)

    # 4. Step 4 - Linked Diseases (therapeutic areas, crimson bar chart, disease cards, landscape).
    primitives.chapter_spacer()
    primitives.section_eyebrow("Step 4 - Linked Diseases")
    st.header("Diseases linked to this protein")
    primitives.lead_text(
        "Stronger crimson bars indicate higher combined Open Targets evidence (genetics, "
        "clinical drugs, pathways, expression, and literature). Association does not prove "
        "causality."
    )
    st.caption(
        "Need gnomAD LOEUF constraint, Open Targets safety liabilities, or the 8-channel "
        "genetic vs. literature breakdown? Open the Target Prioritizer in Expert Lab."
    )
    _render_step4_linked_diseases(profile, diseases)

    # 5. Step 5 - Existing Medicines and Clinical Trials (stages bar, pipeline, medicine cards).
    primitives.chapter_spacer()
    primitives.section_eyebrow("Step 5 - Existing Medicines & Clinical Trials")
    st.header("Medicines and clinical trial progress")
    primitives.lead_text(
        "Track the highest clinical trial phase reached by drugs targeting this protein in "
        "Open Targets, from Phase 1 safety studies to regulatory approval (including "
        "completed, active, or discontinued programs)."
    )
    _render_step5_medicines_and_trials(profile, drugs, diseases)
    primitives.disclosure_note(
        "Preclinical research and educational workbench built on public databases. "
        "Not intended for clinical diagnosis or medical advice.",
        label="Research Scope",
    )
