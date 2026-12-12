"""Reusable UI primitives enforcing the locked Unseen Human design contract.

Every HTML fragment escapes user and database strings via ``html.escape`` and
pulls colors exclusively from ``apps.ui.theme``. Pages compose these functions
instead of writing raw HTML or default Streamlit alert banners.
"""

import html
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Literal

import streamlit as st

from apps.ui import theme

NULL_PLACEHOLDER: str = "-"

BadgeTone = Literal["danger", "caution", "clinical", "neutral"]

_BADGE_STYLES: dict[BadgeTone, tuple[str, str]] = {
    "danger": (theme.SEMANTIC.badge_danger_bg, theme.SEMANTIC.badge_danger_ink),
    "caution": (theme.SEMANTIC.badge_caution_bg, theme.SEMANTIC.badge_caution_ink),
    "clinical": (theme.SEMANTIC.badge_clinical_bg, theme.SEMANTIC.badge_clinical_ink),
    "neutral": (theme.SEMANTIC.badge_neutral_bg, theme.SEMANTIC.badge_neutral_ink),
}


@dataclass(frozen=True)
class KpiItem:
    """Single KPI tile rendered inside a horizontal KPI strip."""

    label: str
    value: str
    caption: str | None = None
    help_text: str | None = None
    is_mono: bool = False
    accent_hex: str | None = None


@dataclass(frozen=True)
class MedicineCard:
    """Visual card for one clinical medicine inside the Step 2 drill-down."""

    name: str
    stage_label: str
    phase: int
    modality: str
    action: str
    safety_label: str | None = None
    safety_tone: BadgeTone = "neutral"


@dataclass(frozen=True)
class MeterRow:
    """Graphical horizontal meter card for ranked diseases or organs."""

    title: str
    value_label: str
    fill_pct: float
    fill_hex: str
    tag_label: str | None = None
    tag_tone: BadgeTone = "neutral"
    is_highlighted: bool = False


@dataclass(frozen=True)
class ComparisonCardData:
    """Structured content for one equal-height candidate comparison header card."""

    eyebrow: str
    title: str
    subtitle: str
    badges: tuple[tuple[str, BadgeTone], ...] = ()


@dataclass(frozen=True)
class BarSegment:
    """Single segment inside an editorial proportional horizontal bar."""

    label: str
    count: int
    pct: float
    color_hex: str


@dataclass(frozen=True)
class SpotlightCard:
    """Equal-height editorial spotlight card for Story and Protein pages."""

    eyebrow: str
    title: str
    body: str
    badge_label: str
    badge_tone: BadgeTone = "neutral"


@dataclass(frozen=True)
class PipelineStage:
    """Single stage inside the 4-stage Clinical Trial Pipeline ladder."""

    stage_label: str
    count: int
    drug_names: tuple[str, ...]
    is_active: bool = False
    phase: int = 0


@dataclass(frozen=True)
class LegendGuideItem:
    """Single color-swatched or plain-text entry inside a dynamic legend guide card."""

    title: str
    description: str = ""
    color_hex: str | None = None
    count_label: str | None = None


@dataclass(frozen=True)
class NavItem:
    """Single destination inside the top segmented pill navigation bar."""

    slug: str
    page: Any
    label: str
    query_params: Mapping[str, str] | None = None


def fmt_value(value: Any, *, default: str = NULL_PLACEHOLDER) -> str:
    """Format any scalar for display, mapping None, NaN, and blank strings to '-'."""
    if value is None:
        return default
    if isinstance(value, float) and math.isnan(value):
        return default
    if isinstance(value, Decimal) and value.is_nan():
        return default
    text = str(value).strip()
    return text if text else default


def fmt_number(
    value: float | int | Decimal | None,
    *,
    decimals: int = 2,
    suffix: str = "",
    default: str = NULL_PLACEHOLDER,
) -> str:
    """Format a numeric metric with fixed precision, mapping None or NaN to '-'."""
    if value is None:
        return default
    numeric = float(value)
    if math.isnan(numeric) or math.isinf(numeric):
        return default
    if decimals == 0:
        return f"{round(numeric):,}{suffix}"
    return f"{numeric:,.{decimals}f}{suffix}"


def render_eyebrow_html(text: str) -> str:
    """Return HTML for an uppercase 11px muted section eyebrow."""
    return f'<div class="uh-eyebrow">{html.escape(text)}</div>'


def render_brand_lockup_html(title: str, subtitle: str | None = None) -> str:
    """Return HTML for the monochrome top-bar brand wordmark and muted scope tag."""
    safe_title = html.escape(title)
    sub_html = f'<span class="uh-brand-sub">{html.escape(subtitle)}</span>' if subtitle else ""
    return (
        '<div class="uh-brand-lockup">'
        f'<span class="uh-brand-title">{safe_title}</span>'
        f"{sub_html}"
        "</div>"
    )


def render_bio_id_html(identifier: str) -> str:
    """Return monospace HTML for a UniProt, ChEMBL, EFO, Pfam, or HGVS ID."""
    return f'<span class="uh-mono">{html.escape(fmt_value(identifier))}</span>'


def render_badge_html(label: str, *, tone: BadgeTone = "neutral") -> str:
    """Return pill-badge HTML colored from the locked semantic badge tokens."""
    bg_hex, ink_hex = _BADGE_STYLES[tone]
    safe_label = html.escape(label)
    return (
        f'<span class="uh-badge" style="background:{bg_hex}; color:{ink_hex};">{safe_label}</span>'
    )


def render_disclosure_html(text: str, *, label: str | None = None) -> str:
    """Return quiet tonal scientific caveat HTML (replaces st.info and st.warning)."""
    parts: list[str] = []
    if label:
        parts.append(f'<div class="uh-eyebrow">{html.escape(label)}</div>')
    parts.append(f"<div>{html.escape(text)}</div>")
    return f'<div class="uh-disclosure">{"".join(parts)}</div>'


def render_tour_ribbon_html(step_label: str, headline: str, body: str) -> str:
    """Return inverted monochrome ribbon HTML reserved strictly for Guided Tour."""
    safe_step = html.escape(step_label)
    safe_headline = html.escape(headline)
    safe_body = html.escape(body)
    return (
        '<div class="uh-tour">'
        f'<div class="uh-tour-step">{safe_step}</div>'
        f'<div style="font-size:15px; font-weight:600; margin-bottom:4px;">{safe_headline}</div>'
        f'<div style="font-size:13px; color:{theme.CHROME.tour_muted};">{safe_body}</div>'
        "</div>"
    )


def render_kpi_tab_body_html(item: KpiItem) -> str:
    """Return transparent KPI card body HTML for interactive folder-tab containers."""
    value_cls = "uh-kpi-value uh-mono" if item.is_mono else "uh-kpi-value"
    help_html = ""
    if item.help_text:
        safe_help = html.escape(item.help_text)
        help_html = (
            f'<span class="uh-help" tabindex="0" title="{safe_help}" '
            f'aria-label="{safe_help}">?'
            f'<span class="uh-tooltip">{safe_help}</span></span>'
        )
    caption_html = (
        f'<div class="uh-kpi-caption">{html.escape(item.caption)}</div>' if item.caption else ""
    )
    accent_dot = (
        f'<span style="width:8px; height:8px; border-radius:999px; '
        f"background:{html.escape(item.accent_hex)}; display:inline-block; "
        f'margin-right:6px; vertical-align:middle;"></span>'
        if item.accent_hex
        else ""
    )
    return (
        '<div style="min-height:82px; margin-bottom:10px; position:relative;">'
        '<div class="uh-kpi-head">'
        f'<div class="uh-eyebrow" style="margin:0; display:flex; align-items:center;">'
        f"{accent_dot}{html.escape(item.label)}</div>"
        f"{help_html}"
        "</div>"
        f'<div class="{value_cls}">{html.escape(fmt_value(item.value))}</div>'
        f"{caption_html}"
        "</div>"
    )


def render_kpi_stack_html(
    items: Sequence[KpiItem], *, height_px: int = 495, gap_px: int = 16
) -> str:
    """Return a fixed-height vertical stack of KPI cards aligned flush to an adjacent visual."""
    if not items:
        raise ValueError("kpi_stack requires at least 1 KpiItem.")
    cards: list[str] = []
    for item in items:
        value_cls = "uh-kpi-value uh-mono" if item.is_mono else "uh-kpi-value"
        help_html = ""
        if item.help_text:
            safe_help = html.escape(item.help_text)
            help_html = (
                f'<span class="uh-help" tabindex="0" title="{safe_help}" '
                f'aria-label="{safe_help}">?'
                f'<span class="uh-tooltip">{safe_help}</span></span>'
            )
        caption_html = (
            f'<div class="uh-kpi-caption">{html.escape(item.caption)}</div>' if item.caption else ""
        )
        accent_dot = (
            f'<span style="width:8px; height:8px; border-radius:999px; '
            f"background:{html.escape(item.accent_hex)}; display:inline-block; "
            f'margin-right:6px; vertical-align:middle;"></span>'
            if item.accent_hex
            else ""
        )
        cards.append(
            '<div class="uh-kpi-card" '
            'style="flex:1 1 0; display:flex; flex-direction:column; '
            'justify-content:center; box-sizing:border-box;">'
            '<div class="uh-kpi-head">'
            f'<div class="uh-eyebrow" style="margin:0; display:flex; align-items:center;">'
            f"{accent_dot}{html.escape(item.label)}</div>"
            f"{help_html}"
            "</div>"
            f'<div class="{value_cls}">{html.escape(fmt_value(item.value))}</div>'
            f"{caption_html}"
            "</div>"
        )
    return (
        f'<div style="height:{height_px}px; display:flex; flex-direction:column; '
        f'justify-content:space-between; gap:{gap_px}px; box-sizing:border-box;">'
        f"{''.join(cards)}</div>"
    )


def render_kpi_strip_html(
    items: Sequence[KpiItem], *, surface: Literal["tonal", "outlined"] = "tonal"
) -> str:
    """Return horizontal KPI strip HTML enforcing the <= 5 KPI ceiling."""
    # 1. Enforce the 1-to-5 KPI density guardrail deterministically.
    if not items:
        raise ValueError("kpi_strip requires at least 1 KpiItem.")
    if len(items) > theme.SPACING.max_kpi_count:
        raise ValueError(
            f"kpi_strip accepts at most {theme.SPACING.max_kpi_count} items (got {len(items)})."
        )

    card_style = (
        f' style="background:{theme.CHROME.canvas_bg}; '
        f'border:1px solid {theme.CHROME.border_subtle};"'
        if surface == "outlined"
        else ""
    )

    # 2. Build each KPI card with escaped labels, optional '?' tooltip, and tabular-nums.
    cards: list[str] = []
    for item in items:
        value_cls = "uh-kpi-value uh-mono" if item.is_mono else "uh-kpi-value"
        help_html = ""
        if item.help_text:
            safe_help = html.escape(item.help_text)
            help_html = (
                f'<span class="uh-help" tabindex="0" title="{safe_help}" '
                f'aria-label="{safe_help}">?'
                f'<span class="uh-tooltip">{safe_help}</span></span>'
            )
        caption_html = (
            f'<div class="uh-kpi-caption">{html.escape(item.caption)}</div>' if item.caption else ""
        )
        accent_dot = (
            f'<span style="width:8px; height:8px; border-radius:999px; '
            f"background:{html.escape(item.accent_hex)}; display:inline-block; "
            f'margin-right:6px; vertical-align:middle;"></span>'
            if item.accent_hex
            else ""
        )
        cards.append(
            f'<div class="uh-kpi-card"{card_style}>'
            '<div class="uh-kpi-head">'
            f'<div class="uh-eyebrow" style="margin:0; display:flex; align-items:center;">'
            f"{accent_dot}{html.escape(item.label)}</div>"
            f"{help_html}"
            "</div>"
            f'<div class="{value_cls}">{html.escape(fmt_value(item.value))}</div>'
            f"{caption_html}"
            "</div>"
        )
    return f'<div class="uh-kpi-grid">{"".join(cards)}</div>'


def render_comparison_cards_html(card_a: ComparisonCardData, card_b: ComparisonCardData) -> str:
    """Return equal-height side-by-side comparison cards inside a 2-column CSS grid."""
    rendered: list[str] = []
    for card in (card_a, card_b):
        badges_html = "".join(render_badge_html(label, tone=tone) for label, tone in card.badges)
        rendered.append(
            '<div class="uh-cmp-card">'
            "<div>"
            f'<div class="uh-eyebrow">{html.escape(card.eyebrow)}</div>'
            f'<div style="font-size:18px; font-weight:600; color:{theme.CHROME.ink_primary}; '
            f'letter-spacing:-0.015em; margin:2px 0 4px 0;">{html.escape(card.title)}</div>'
            f'<div style="font-size:12.5px; color:{theme.CHROME.ink_muted}; line-height:1.4;">'
            f"{html.escape(card.subtitle)}</div>"
            "</div>"
            f'<div style="display:flex; flex-wrap:wrap; gap:6px 0;">{badges_html}</div>'
            "</div>"
        )
    return f'<div class="uh-cmp-grid">{"".join(rendered)}</div>'


def render_empty_state_html(title: str, detail: str) -> str:
    """Return a clean tonal empty-state panel with zero marketing filler."""
    return (
        '<div class="uh-tile">'
        f'<div style="font-size:15px; font-weight:600; color:{theme.CHROME.ink_primary};">'
        f"{html.escape(title)}</div>"
        f'<div style="font-size:13px; color:{theme.CHROME.ink_muted}; margin-top:4px;">'
        f"{html.escape(detail)}</div>"
        "</div>"
    )


def render_lead_text_html(text: str) -> str:
    """Return calm narrative lead text capped at 720px reading line width."""
    return f'<p class="uh-lead">{html.escape(text)}</p>'


def render_proportional_bar_html(
    eyebrow: str,
    segments: Sequence[BarSegment],
    *,
    note: str | None = None,
) -> str:
    """Return a calm tonal card containing a single proportional bar, legend, and optional note."""
    bars = "".join(
        f'<div style="width:{max(seg.pct, 0.0):.2f}%; height:100%; '
        f'background:{html.escape(seg.color_hex)};"></div>'
        for seg in segments
        if seg.pct > 0.0
    )
    legend = "".join(
        '<span style="display:inline-flex; align-items:center; gap:7px; '
        f'font-size:13px; color:{theme.CHROME.ink_secondary};">'
        f'<span style="width:10px; height:10px; border-radius:999px; '
        f'background:{html.escape(seg.color_hex)}; display:inline-block;"></span>'
        f"<strong>{seg.count:,}</strong> {html.escape(seg.label)} ({seg.pct:.1f}%)</span>"
        for seg in segments
    )
    note_html = (
        f'<div style="margin-top:10px; font-size:12px; color:{theme.CHROME.ink_muted}; '
        f'line-height:1.45;">{html.escape(note)}</div>'
        if note
        else ""
    )
    return (
        '<div class="uh-tile" style="margin: 16px 0 20px 0;">'
        f'<div class="uh-eyebrow">{html.escape(eyebrow)}</div>'
        f'<div style="height:32px; border-radius:8px; overflow:hidden; display:flex; '
        f'background:{theme.CHROME.hover_bg}; margin:12px 0 14px 0;">{bars}</div>'
        f'<div style="display:flex; flex-wrap:wrap; gap:18px;">{legend}</div>'
        f"{note_html}"
        "</div>"
    )


def render_spotlight_card_html(card: SpotlightCard, *, min_height_px: int = 152) -> str:
    """Return a single equal-height editorial spotlight card for a Streamlit column."""
    badge_html = render_badge_html(card.badge_label, tone=card.badge_tone)
    return (
        f'<div class="uh-cmp-card" style="min-height:{min_height_px}px; margin-bottom:8px;">'
        "<div>"
        f'<div class="uh-eyebrow">{html.escape(card.eyebrow)}</div>'
        '<div style="display:flex; align-items:center; justify-content:space-between; '
        'gap:8px; margin:4px 0 8px 0;">'
        f'<div style="font-size:17px; font-weight:600; color:{theme.CHROME.ink_primary};">'
        f"{html.escape(card.title)}</div>"
        f"{badge_html}"
        "</div>"
        f'<div style="font-size:13.5px; color:{theme.CHROME.ink_secondary}; '
        f'line-height:1.5;">{html.escape(card.body)}</div>'
        "</div>"
        "</div>"
    )


def render_spotlight_grid_html(cards: Sequence[SpotlightCard]) -> str:
    """Return 3 equal-height editorial spotlight cards inside a responsive CSS grid."""
    items_html = [render_spotlight_card_html(card, min_height_px=132) for card in cards]
    return f'<div class="uh-card-grid-3">{"".join(items_html)}</div>'


def render_clinical_pipeline_html(stages: Sequence[PipelineStage]) -> str:
    """Return a clean 4-stage clinical trial phase ladder colored per clinical phase."""
    cols: list[str] = []
    for stage in stages:
        phase_style = theme.DRUG_PHASE_STYLES.get(stage.phase)
        if phase_style is not None:
            _, bar_hex, active_bg, active_ink = phase_style
        else:
            bar_hex = theme.SEMANTIC.drug
            active_bg = theme.SEMANTIC.badge_clinical_bg
            active_ink = theme.SEMANTIC.badge_clinical_ink
        accent = bar_hex if stage.is_active else theme.CHROME.ink_muted
        pill_bg = active_bg if stage.is_active else theme.CHROME.hover_bg
        pill_ink = active_ink if stage.is_active else theme.CHROME.ink_muted
        if stage.drug_names:
            names_preview = ", ".join(html.escape(n) for n in stage.drug_names[:4])
            if len(stage.drug_names) > 4:
                names_preview += f" (+{len(stage.drug_names) - 4} more)"
        else:
            names_preview = NULL_PLACEHOLDER
        cols.append(
            '<div class="uh-cmp-card" style="padding:14px 16px;">'
            "<div>"
            '<div class="uh-eyebrow" style="display:flex; align-items:center; gap:6px; '
            f'color:{accent};">'
            f'<span style="width:8px; height:8px; border-radius:999px; background:{accent}; '
            'display:inline-block; flex:0 0 8px;"></span>'
            f"{html.escape(stage.stage_label)}</div>"
            f'<div style="font-size:24px; font-weight:600; color:{theme.CHROME.ink_primary}; '
            f'margin:4px 0 6px 0;">{stage.count:,}</div>'
            f'<div style="font-size:12.5px; color:{theme.CHROME.ink_secondary}; '
            f'line-height:1.45;">{names_preview}</div>'
            "</div>"
            f'<div><span class="uh-badge" style="background:{pill_bg}; color:{pill_ink};">'
            f"{'Reached Stage' if stage.is_active else 'No Drug at Stage'}</span></div>"
            "</div>"
        )
    return (
        '<div style="display:grid; grid-template-columns:repeat(4, minmax(0, 1fr)); '
        f'gap:{theme.SPACING.grid_gap_px}px; align-items:stretch; margin:12px 0 16px 0;">'
        f"{''.join(cols)}</div>"
    )


def render_medicine_grid_html(cards: Sequence[MedicineCard]) -> str:
    """Return a 3-column grid of color-coded medicine cards with 4-step clinical phase dots."""
    items: list[str] = []
    for card in cards:
        clamped_phase = max(0, min(4, int(card.phase)))
        # 1. Color the 4-dot stepper and phase pill from the shared 4-phase style map.
        phase_style = theme.DRUG_PHASE_STYLES.get(clamped_phase)
        if phase_style is not None:
            _, dot_fill, pill_bg, pill_ink = phase_style
        else:
            dot_fill = theme.CHROME.ink_muted
            pill_bg = theme.SEMANTIC.badge_neutral_bg
            pill_ink = theme.SEMANTIC.badge_neutral_ink
        dots = "".join(
            f'<span style="width:9px; height:9px; border-radius:999px; display:inline-block; '
            f"background:{dot_fill if step <= clamped_phase else theme.CHROME.hover_bg}; "
            f"border:1px solid "
            f'{dot_fill if step <= clamped_phase else theme.CHROME.border_subtle};">'
            "</span>"
            for step in range(1, 5)
        )
        phase_badge = (
            f'<span class="uh-badge" style="background:{pill_bg}; color:{pill_ink}; '
            'display:inline-flex; align-items:center; gap:5px;">'
            f'<span style="width:7px; height:7px; border-radius:999px; '
            f'background:{dot_fill}; display:inline-block;"></span>'
            f"{html.escape(card.stage_label)}</span>"
        )
        badges = phase_badge
        if card.safety_label:
            badges += render_badge_html(card.safety_label, tone=card.safety_tone)
        meta = f"{fmt_value(card.modality)} | {fmt_value(card.action)}"
        items.append(
            f'<div style="background:{theme.CHROME.canvas_bg}; '
            f"border:1px solid {theme.CHROME.border_subtle}; "
            f"border-radius:{theme.RADII.tile_px}px; padding:14px 16px; "
            'display:flex; flex-direction:column; justify-content:space-between; gap:10px;">'
            "<div>"
            '<div style="display:flex; align-items:flex-start; justify-content:space-between; '
            'gap:8px; margin-bottom:6px;">'
            f'<div style="font-size:15px; font-weight:600; color:{theme.CHROME.ink_primary}; '
            f'line-height:1.3;">{html.escape(card.name)}</div>'
            f'<div style="display:inline-flex; align-items:center; gap:4px; padding-top:3px;" '
            f'title="Clinical trial phase {clamped_phase} of 4">{dots}</div>'
            "</div>"
            f'<div style="font-size:12.5px; color:{theme.CHROME.ink_muted}; line-height:1.4;">'
            f"{html.escape(meta)}</div>"
            "</div>"
            f'<div style="display:flex; flex-wrap:wrap; gap:6px 0;">{badges}</div>'
            "</div>"
        )
    return (
        '<div style="display:grid; grid-template-columns:repeat(3, minmax(0, 1fr)); '
        f'gap:12px; margin:10px 0 14px 0;">{"".join(items)}</div>'
    )


def render_meter_grid_html(
    rows: Sequence[MeterRow],
    *,
    columns: int = 2,
    tile_height_px: int | None = None,
    flush_margin: bool = False,
) -> str:
    """Return a clean multi-column grid of graphical horizontal meter bars."""
    col_count = max(1, min(3, int(columns)))
    tiles: list[str] = []
    tile_sizing = (
        f" min-height:{tile_height_px}px; display:flex; flex-direction:column; "
        "justify-content:center; box-sizing:border-box;"
        if tile_height_px is not None
        else ""
    )
    for row in rows:
        pct = max(2.0 if row.fill_pct > 0.0 else 0.0, min(100.0, float(row.fill_pct)))
        tag_html = render_badge_html(row.tag_label, tone=row.tag_tone) if row.tag_label else ""
        card_bg = theme.CHROME.surface_bg if row.is_highlighted else theme.CHROME.canvas_bg
        card_border = (
            f"2px solid {html.escape(row.fill_hex)}"
            if row.is_highlighted
            else f"1px solid {theme.CHROME.border_subtle}"
        )
        tiles.append(
            f'<div style="background:{card_bg}; border:{card_border}; '
            f'border-radius:{theme.RADII.control_px}px; padding:11px 14px;{tile_sizing}">'
            '<div style="display:flex; align-items:center; justify-content:space-between; '
            'gap:10px; margin-bottom:7px;">'
            '<div style="min-width:0; display:flex; align-items:center; gap:8px; flex-wrap:wrap;">'
            f'<span style="font-size:13.5px; font-weight:600; color:{theme.CHROME.ink_primary};">'
            f"{html.escape(row.title)}</span>"
            f"{tag_html}"
            "</div>"
            f'<span class="uh-mono" style="font-size:12.5px; font-weight:600; '
            f'color:{theme.CHROME.ink_secondary}; white-space:nowrap;">'
            f"{html.escape(row.value_label)}</span>"
            "</div>"
            f'<div style="height:7px; border-radius:999px; background:{theme.CHROME.surface_bg}; '
            'overflow:hidden;">'
            f'<div style="width:{pct:.1f}%; height:100%; border-radius:999px; '
            f'background:{html.escape(row.fill_hex)};"></div>'
            "</div>"
            "</div>"
        )
    grid_margin = " margin:0;" if flush_margin else " margin:10px 0 14px 0;"
    return (
        f'<div style="display:grid; grid-template-columns:repeat({col_count}, minmax(0, 1fr)); '
        f'gap:10px;{grid_margin}">{"".join(tiles)}</div>'
    )


def medicine_grid(cards: Sequence[MedicineCard]) -> None:
    """Render a 3-column grid of graphical clinical medicine cards."""
    st.markdown(render_medicine_grid_html(cards), unsafe_allow_html=True)


def meter_grid(
    rows: Sequence[MeterRow],
    *,
    columns: int = 2,
    tile_height_px: int | None = None,
    flush_margin: bool = False,
) -> None:
    """Render a clean multi-column grid of colored horizontal meter bars."""
    st.markdown(
        render_meter_grid_html(
            rows,
            columns=columns,
            tile_height_px=tile_height_px,
            flush_margin=flush_margin,
        ),
        unsafe_allow_html=True,
    )


def render_legend_guide_html(
    eyebrow: str,
    summary: str,
    items: Sequence[LegendGuideItem],
    *,
    columns: int | None = None,
) -> str:
    """Return a tonal plain-English legend key explaining the active chart overlay or columns."""
    col_count = columns if columns is not None else max(1, min(4, len(items)))
    cells: list[str] = []
    for item in items:
        dot_html = (
            f'<span style="width:10px; height:10px; border-radius:999px; '
            f"background:{html.escape(item.color_hex)}; "
            f'border:1px solid {theme.CHROME.border_subtle}; flex:0 0 10px;"></span>'
            if item.color_hex
            else ""
        )
        cells.append(
            f'<div style="background:{theme.CHROME.canvas_bg}; '
            f"border:1px solid {theme.CHROME.border_subtle}; "
            f'border-radius:{theme.RADII.control_px}px; padding:10px 12px;">'
            '<div style="display:flex; align-items:center; gap:7px; margin-bottom:4px;">'
            f"{dot_html}"
            f'<span style="font-size:12.5px; font-weight:600; color:{theme.CHROME.ink_primary};">'
            f"{html.escape(item.title)}</span>"
            "</div>"
            f'<div style="font-size:12px; line-height:1.45; color:{theme.CHROME.ink_muted};">'
            f"{html.escape(item.description)}</div>"
            "</div>"
        )
    grid_html = (
        f'<div style="display:grid; grid-template-columns:repeat({col_count}, minmax(0, 1fr)); '
        f'gap:10px; margin-top:10px;">{"".join(cells)}</div>'
        if cells
        else ""
    )
    return (
        '<div class="uh-tile" style="margin:8px 0 18px 0; padding:14px 18px;">'
        f'<div class="uh-eyebrow">{html.escape(eyebrow)}</div>'
        f'<div style="font-size:13px; color:{theme.CHROME.ink_secondary}; line-height:1.5;">'
        f"{html.escape(summary)}</div>"
        f"{grid_html}"
        "</div>"
    )


def render_map_legend_panel_html(
    eyebrow: str,
    summary: str,
    items: Sequence[LegendGuideItem],
    *,
    height_px: int = 540,
) -> str:
    """Return a unified vertical side-panel combining color swatches, live counts, and meanings."""
    rows_html: list[str] = []
    for item in items:
        dot_html = (
            f'<span style="width:10px; height:10px; border-radius:999px; '
            f"background:{html.escape(item.color_hex)}; "
            f'border:1px solid {theme.CHROME.border_subtle}; flex:0 0 10px;"></span>'
            if item.color_hex
            else ""
        )
        count_html = (
            f'<span class="uh-mono" style="font-size:11.5px; font-weight:600; '
            f'color:{theme.CHROME.ink_muted}; white-space:nowrap;">'
            f"{html.escape(item.count_label)}</span>"
            if item.count_label
            else ""
        )
        desc_html = (
            f'<div style="font-size:11.5px; line-height:1.4; color:{theme.CHROME.ink_muted}; '
            f'margin-top:4px;">{html.escape(item.description)}</div>'
            if item.description
            else ""
        )
        rows_html.append(
            f'<div style="background:{theme.CHROME.canvas_bg}; '
            f"border:1px solid {theme.CHROME.border_subtle}; "
            f'border-radius:{theme.RADII.control_px}px; padding:9px 11px;">'
            '<div style="display:flex; align-items:center; justify-content:space-between; '
            'gap:8px;">'
            '<div style="display:flex; align-items:center; gap:7px; min-width:0;">'
            f"{dot_html}"
            f'<span style="font-size:12.5px; font-weight:600; color:{theme.CHROME.ink_primary}; '
            f'line-height:1.3;">{html.escape(item.title)}</span>'
            "</div>"
            f"{count_html}"
            "</div>"
            f"{desc_html}"
            "</div>"
        )
    return (
        f'<div style="background:{theme.CHROME.surface_bg}; '
        f"border:1px solid {theme.CHROME.border_subtle}; "
        f"border-radius:{theme.RADII.tile_px}px; padding:14px 14px; "
        f"height:{height_px}px; overflow-y:auto; box-sizing:border-box; "
        'display:flex; flex-direction:column; gap:10px;">'
        "<div>"
        f'<div class="uh-eyebrow" style="margin-bottom:4px;">{html.escape(eyebrow)}</div>'
        f'<div style="font-size:12.5px; color:{theme.CHROME.ink_secondary}; line-height:1.45;">'
        f"{html.escape(summary)}</div>"
        "</div>"
        f'<div style="display:flex; flex-direction:column; gap:7px;">{"".join(rows_html)}</div>'
        "</div>"
    )


def map_legend_panel(
    eyebrow: str,
    summary: str,
    items: Sequence[LegendGuideItem],
    *,
    height_px: int = 540,
) -> None:
    """Render the unified right-hand legend and plain-English guide beside the UMAP."""
    st.markdown(
        render_map_legend_panel_html(eyebrow, summary, items, height_px=height_px),
        unsafe_allow_html=True,
    )


def legend_guide(
    eyebrow: str,
    summary: str,
    items: Sequence[LegendGuideItem],
    *,
    columns: int | None = None,
) -> None:
    """Render a plain-English legend or metric glossary card."""
    st.markdown(
        render_legend_guide_html(eyebrow, summary, items, columns=columns),
        unsafe_allow_html=True,
    )


def lead_text(text: str) -> None:
    """Render calm editorial lead text capped at comfortable reading width."""
    st.markdown(render_lead_text_html(text), unsafe_allow_html=True)


def proportional_bar(
    eyebrow: str,
    segments: Sequence[BarSegment],
    *,
    note: str | None = None,
) -> None:
    """Render a tonal card with a proportional horizontal bar, legend, and optional note."""
    st.markdown(
        render_proportional_bar_html(eyebrow, segments, note=note),
        unsafe_allow_html=True,
    )


def spotlight_card(card: SpotlightCard, *, min_height_px: int = 152) -> None:
    """Render a single spotlight card aligned cleanly inside a Streamlit column."""
    st.markdown(
        render_spotlight_card_html(card, min_height_px=min_height_px),
        unsafe_allow_html=True,
    )


def spotlight_grid(cards: Sequence[SpotlightCard]) -> None:
    """Render equal-height spotlight cards in a 3-column CSS grid."""
    st.markdown(render_spotlight_grid_html(cards), unsafe_allow_html=True)


def clinical_pipeline(stages: Sequence[PipelineStage]) -> None:
    """Render the 4-stage clinical trial progression ladder."""
    st.markdown(render_clinical_pipeline_html(stages), unsafe_allow_html=True)


def chapter_spacer() -> None:
    """Insert generous editorial vertical breathing room between story chapters."""
    st.markdown(
        f'<div style="margin-top:56px; padding-top:48px; '
        f'border-top:1px solid {theme.CHROME.border_subtle};"></div>',
        unsafe_allow_html=True,
    )


def section_eyebrow(text: str) -> None:
    """Render an uppercase 11px muted section eyebrow."""
    st.markdown(render_eyebrow_html(text), unsafe_allow_html=True)


def status_badge(label: str, *, tone: BadgeTone = "neutral") -> None:
    """Render a single semantic pill badge."""
    st.markdown(render_badge_html(label, tone=tone), unsafe_allow_html=True)


def badge_row(badges: Sequence[tuple[str, BadgeTone]]) -> None:
    """Render a horizontal row of semantic pill badges."""
    if not badges:
        return
    markup = "".join(render_badge_html(label, tone=tone) for label, tone in badges)
    st.markdown(f'<div style="margin:6px 0 8px 0;">{markup}</div>', unsafe_allow_html=True)


def disclosure_note(text: str, *, label: str | None = None) -> None:
    """Render a quiet scientific disclosure note."""
    st.markdown(render_disclosure_html(text, label=label), unsafe_allow_html=True)


def tour_ribbon(step_label: str, headline: str, body: str) -> None:
    """Render the inverted monochrome Guided Tour ribbon."""
    st.markdown(render_tour_ribbon_html(step_label, headline, body), unsafe_allow_html=True)


def kpi_tab_body(item: KpiItem) -> None:
    """Render a transparent KPI body inside an interactive card-tab container."""
    st.markdown(render_kpi_tab_body_html(item), unsafe_allow_html=True)


def kpi_stack(items: Sequence[KpiItem], *, height_px: int = 495, gap_px: int = 16) -> None:
    """Render a vertical stack of KPI cards aligned top-to-bottom with an adjacent visual."""
    st.markdown(
        render_kpi_stack_html(items, height_px=height_px, gap_px=gap_px),
        unsafe_allow_html=True,
    )


def kpi_strip(items: Sequence[KpiItem], *, surface: Literal["tonal", "outlined"] = "tonal") -> None:
    """Render a horizontal KPI strip (1 to 5 KPIs) on a tonal or white outlined surface."""
    st.markdown(render_kpi_strip_html(items, surface=surface), unsafe_allow_html=True)


def comparison_pair_cards(card_a: ComparisonCardData, card_b: ComparisonCardData) -> None:
    """Render two equal-height tonal comparison header cards side by side."""
    st.markdown(render_comparison_cards_html(card_a, card_b), unsafe_allow_html=True)


def page_header(
    eyebrow: str,
    title: str,
    subtitle: str | None = None,
    *,
    badges: Sequence[tuple[str, BadgeTone]] = (),
) -> None:
    """Render a uniform Apple-aligned page header with eyebrow, H1, and optional badges."""
    section_eyebrow(eyebrow)
    st.title(title)
    if subtitle:
        st.caption(subtitle)
    if badges:
        badge_row(badges)


def empty_state(title: str, detail: str) -> None:
    """Render a clean tonal empty state."""
    st.markdown(render_empty_state_html(title, detail), unsafe_allow_html=True)


def top_nav(
    items: Sequence[NavItem],
    active_page: Any,
    *,
    brand_title: str = "Unseen Human",
    brand_subtitle: str | None = None,
) -> None:
    """Render the 1260px-aligned brand lockup and monochrome segmented pill track."""
    # 1. Align brand wordmark on the left and pill track on the right inside one flex row.
    with st.container(
        key="uh_topnav",
        horizontal=True,
        horizontal_alignment="distribute",
        vertical_alignment="center",
        gap="medium",
    ):
        with st.container(key="uh_topnav_brand", width="content"):
            st.markdown(
                render_brand_lockup_html(brand_title, brand_subtitle),
                unsafe_allow_html=True,
            )
        # 2. Wrap each native st.page_link in an active/idle keyed container for crisp styling.
        with st.container(
            key="uh_nav_track",
            horizontal=True,
            vertical_alignment="center",
            gap=None,
            width="content",
        ):
            for item in items:
                is_active = item.page == active_page
                item_key = f"uh_nav_active_{item.slug}" if is_active else f"uh_nav_idle_{item.slug}"
                with st.container(key=item_key, width="content"):
                    st.page_link(
                        item.page,
                        label=item.label,
                        width="content",
                        query_params=item.query_params,
                    )
