"""Minimalist monochrome anatomical human body organ map for HPA RNA expression.

Deterministically aggregates Human Protein Atlas consensus tissue expression
(~50 tissues) into 11 discrete visceral organ silhouettes plus 5 systemic tissue
callouts (Skin, Bone Marrow/Blood, Immune/Lymph, Muscle, Adipose) so every
expressed human tissue is represented honestly without anatomical distortion.
All colors pull strictly from ``apps.ui.theme``.
"""

import html
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import streamlit.components.v1 as components

from apps.ui import theme

_REGION_KEYWORDS: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    (
        "brain",
        "Brain & Nervous System",
        (
            "cerebral",
            "cerebellum",
            "hippocamp",
            "basal ganglia",
            "amygdala",
            "thalamus",
            "hypothalamus",
            "midbrain",
            "pons",
            "medulla",
            "spinal cord",
            "choroid plexus",
            "white matter",
            "retina",
            "pituitary",
            "brain",
            "olfactory",
        ),
    ),
    ("thyroid", "Thyroid", ("thyroid", "parathyroid")),
    ("lungs", "Lungs", ("lung", "bronchus")),
    ("heart", "Heart", ("heart",)),
    ("liver", "Liver", ("liver", "gallbladder")),
    ("stomach", "Stomach & Esophagus", ("stomach", "esophagus")),
    ("pancreas", "Pancreas", ("pancreas",)),
    ("spleen", "Spleen", ("spleen",)),
    ("kidneys", "Kidneys, Adrenal & Bladder", ("kidney", "adrenal", "urinary bladder")),
    ("intestine", "Intestine", ("colon", "rectum", "intestine", "duodenum", "appendix")),
    (
        "reproductive",
        "Reproductive & Breast",
        (
            "breast",
            "ovary",
            "endometrium",
            "cervix",
            "fallopian",
            "placenta",
            "vagina",
            "testis",
            "prostate",
            "epididymis",
            "seminal vesicle",
        ),
    ),
    ("skin", "Skin, Oral & Salivary", ("skin", "tongue", "salivary")),
    ("blood", "Bone Marrow & Blood", ("bone marrow", "blood", "granulocyte", "monocyte")),
    ("immune", "Lymph & Immune", ("lymph node", "tonsil", "thymus")),
    ("muscle", "Muscle (Skeletal & Smooth)", ("skeletal muscle", "smooth muscle")),
    ("adipose", "Adipose Tissue", ("adipose",)),
)

_SYSTEMIC_KEYS: tuple[str, ...] = ("skin", "blood", "immune", "muscle", "adipose")


@dataclass(frozen=True)
class BodyRegionScore:
    """Aggregated peak expression intensity for one anatomical or systemic region."""

    key: str
    label: str
    max_ntpm: float
    top_tissue: str | None
    intensity: float
    is_primary: bool


def map_tissue_to_region(tissue_name: str) -> str | None:
    """Map an HPA consensus tissue name to a canonical anatomical region key."""
    lower = tissue_name.strip().lower()
    for key, _, keywords in _REGION_KEYWORDS:
        if any(kw in lower for kw in keywords):
            return key
    return None


def organ_activity_tier(ntpm: float) -> tuple[str, str]:
    """Map an HPA RNA expression nTPM value to a consistent tier label and color token."""
    if ntpm >= 50.0:
        return ("High", theme.SEMANTIC.protein)
    if ntpm >= 10.0:
        return ("Moderate", theme.MAP_CATEGORICAL_PALETTE[5])
    if ntpm >= 1.0:
        return ("Low", theme.CHROME.ink_muted)
    return ("Not detected", theme.SEMANTIC.null_gray)


def aggregate_body_regions(
    tissues: Sequence[Mapping[str, Any]],
) -> dict[str, BodyRegionScore]:
    """Aggregate HPA nTPM expression rows into normalized [0, 1] region intensities."""
    peak_ntpm: dict[str, float] = {}
    peak_tissue: dict[str, str] = {}

    for row in tissues:
        name = str(row.get("tissue_name") or "").strip()
        raw_val = row.get("ntpm")
        if not name or raw_val is None:
            continue
        ntpm = float(raw_val)
        region_key = map_tissue_to_region(name)
        if region_key is None:
            continue
        if ntpm > peak_ntpm.get(region_key, -1.0):
            peak_ntpm[region_key] = ntpm
            peak_tissue[region_key] = name

    global_max = max(peak_ntpm.values(), default=0.0)
    log_max = math.log1p(global_max) if global_max >= 1.0 else 0.0
    top_key = (
        max(peak_ntpm, key=lambda k: peak_ntpm[k]) if peak_ntpm and global_max >= 1.0 else None
    )

    result: dict[str, BodyRegionScore] = {}
    for key, label, _ in _REGION_KEYWORDS:
        val = peak_ntpm.get(key, 0.0)
        intensity = 0.0 if val < 1.0 or log_max <= 0.0 else min(1.0, math.log1p(val) / log_max)
        result[key] = BodyRegionScore(
            key=key,
            label=label,
            max_ntpm=round(val, 1),
            top_tissue=peak_tissue.get(key),
            intensity=round(intensity, 3),
            is_primary=(key == top_key),
        )
    return result


def _region_fill(max_ntpm: float) -> str:
    """Color an anatomical region using the shared organ activity tier palette."""
    if max_ntpm < 1.0:
        return theme.CHROME.hover_bg
    _, color = organ_activity_tier(max_ntpm)
    return color


def build_body_map_html(
    tissues: Sequence[Mapping[str, Any]],
    *,
    selected_tissue: str | None = None,
    height: int = 420,
) -> str:
    """Build self-contained anatomical SVG organ map HTML with optional live organ highlight."""
    regions = aggregate_body_regions(tissues)
    c_bg = theme.CHROME.surface_bg
    c_canvas = theme.CHROME.canvas_bg
    c_sil = theme.CHROME.hover_bg
    c_outline = theme.CHROME.border_subtle
    c_ink = theme.CHROME.ink_primary
    c_muted = theme.CHROME.ink_muted

    # 1. Resolve selected tissue's anatomical region and exact tier color when active.
    selected_region: str | None = None
    selected_ntpm: float | None = None
    selected_color: str | None = None
    selected_tier: str | None = None
    if selected_tissue:
        selected_region = map_tissue_to_region(selected_tissue)
        sel_lower = selected_tissue.strip().lower()
        for row in tissues:
            if str(row.get("tissue_name") or "").strip().lower() == sel_lower:
                selected_ntpm = float(row.get("ntpm") or 0.0)
                break
        if selected_ntpm is not None:
            selected_tier, selected_color = organ_activity_tier(selected_ntpm)
        elif selected_region and selected_region in regions:
            selected_ntpm = regions[selected_region].max_ntpm
            selected_tier, selected_color = organ_activity_tier(selected_ntpm)

    has_focus = selected_region is not None

    def _organ_attrs(key: str) -> tuple[str, str, str, str, str]:
        reg = regions[key]
        is_sel = has_focus and key == selected_region
        if is_sel:
            fill = selected_color or _region_fill(reg.max_ntpm)
            stroke = c_ink
            sw = "2.8"
            op = "1"
        else:
            fill = _region_fill(reg.max_ntpm)
            stroke = c_ink if (reg.is_primary and not has_focus) else c_canvas
            sw = "2.0" if (reg.is_primary and not has_focus) else "1.2"
            op = "0.32" if has_focus else "1"
        tissue_note = reg.top_tissue or "Below detection floor"
        tip = (
            f"{reg.label}: {reg.max_ntpm:,.1f} nTPM ({tissue_note})"
            if reg.max_ntpm >= 1.0
            else f"{reg.label}: Below 1.0 nTPM detection floor"
        )
        return fill, stroke, sw, op, html.escape(tip)

    brain_f, brain_s, brain_w, brain_o, brain_t = _organ_attrs("brain")
    thy_f, thy_s, thy_w, thy_o, thy_t = _organ_attrs("thyroid")
    lung_f, lung_s, lung_w, lung_o, lung_t = _organ_attrs("lungs")
    heart_f, heart_s, heart_w, heart_o, heart_t = _organ_attrs("heart")
    liver_f, liver_s, liver_w, liver_o, liver_t = _organ_attrs("liver")
    stom_f, stom_s, stom_w, stom_o, stom_t = _organ_attrs("stomach")
    panc_f, panc_s, panc_w, panc_o, panc_t = _organ_attrs("pancreas")
    spl_f, spl_s, spl_w, spl_o, spl_t = _organ_attrs("spleen")
    kid_f, kid_s, kid_w, kid_o, kid_t = _organ_attrs("kidneys")
    int_f, int_s, int_w, int_o, int_t = _organ_attrs("intestine")
    rep_f, rep_s, rep_w, rep_o, rep_t = _organ_attrs("reproductive")

    # 2. Build clean bottom status text reflecting either the highlighted organ or peak organ.
    top_regions = sorted(
        (r for r in regions.values() if r.max_ntpm >= 1.0),
        key=lambda r: r.max_ntpm,
        reverse=True,
    )
    if selected_tissue and selected_region and selected_region in regions:
        reg_lbl = regions[selected_region].label
        ntpm_str = f"{selected_ntpm:,.1f} nTPM" if selected_ntpm is not None else "-"
        tier_str = selected_tier or ""
        dot_hex = selected_color or c_ink
        is_sys = selected_region in _SYSTEMIC_KEYS
        loc_note = f"{reg_lbl} (body-wide)" if is_sys else reg_lbl
        lead_html = (
            '<span style="display:inline-flex; align-items:center; gap:6px; '
            f'color:{c_ink}; font-weight:600;">'
            f'<span style="width:9px; height:9px; border-radius:999px; '
            f'background:{dot_hex}; display:inline-block;"></span>'
            f"Highlighted: {html.escape(selected_tissue.title())} "
            f"({html.escape(ntpm_str)} | {html.escape(tier_str)} | {html.escape(loc_note)})</span>"
        )
    elif top_regions:
        lead_html = (
            f"<span>Peak organ: {html.escape(top_regions[0].label)} "
            f"({top_regions[0].max_ntpm:,.1f} nTPM)</span>"
        )
    else:
        lead_html = "<span>No organ above 1.0 nTPM detection floor</span>"

    # 3. Build compact systemic tissue pill indicators so body-wide tissues visually highlight.
    sys_pills: list[str] = []
    for skey in _SYSTEMIC_KEYS:
        sreg = regions[skey]
        is_sel = has_focus and skey == selected_region
        dot_col = selected_color if is_sel and selected_color else _region_fill(sreg.max_ntpm)
        border_col = c_ink if is_sel else c_outline
        weight = "600" if is_sel else "500"
        op = "1" if (not has_focus or is_sel) else "0.42"
        tip = (
            f"{sreg.label}: {sreg.max_ntpm:,.1f} nTPM ({sreg.top_tissue or 'Below floor'})"
            if sreg.max_ntpm >= 1.0
            else f"{sreg.label}: Below 1.0 nTPM detection floor"
        )
        sys_pills.append(
            f'<span class="sys-pill" title="{html.escape(tip)}" '
            f'style="border-color:{border_col}; font-weight:{weight}; opacity:{op};">'
            f'<span class="sw" style="background:{dot_col};"></span>'
            f"{html.escape(sreg.label)}</span>"
        )
    systemic_html = "".join(sys_pills)

    silhouette_path = (
        "M62 90 Q110 78 158 90 L176 168 Q178 178 166 178 L156 175 L146 122 "
        "L144 214 L148 322 Q148 332 135 332 L123 332 L114 234 L106 234 "
        "L97 332 L85 332 Q72 332 72 322 L76 214 L74 122 L64 175 L54 178 "
        "Q42 178 44 168 Z"
    )
    liver_path = "M80 148 Q106 142 114 156 L92 168 Q78 164 80 148 Z"

    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8" />
<style>
  *, *::before, *::after {{ box-sizing: border-box; }}
  html, body {{ margin: 0; padding: 0; background: {c_canvas}; overflow: hidden;
               font-family: {theme.TYPOGRAPHY.sans_stack}; }}
  .wrap {{ background: {c_bg}; border: 1px solid {c_outline};
          border-radius: {theme.RADII.tile_px}px; padding: 12px 16px;
          width: 100%; height: {height}px; display: flex; flex-direction: column;
          justify-content: space-between; }}
  .stage {{ flex: 1; min-height: 0; display: flex; align-items: center;
           justify-content: center; }}
  .legend {{ display: flex; align-items: center; justify-content: space-between; gap: 8px;
             flex-wrap: wrap; font-size: 11.5px; color: {c_muted}; padding-top: 8px;
             border-top: 1px solid {c_outline}; }}
  .sys-row {{ display: flex; flex-wrap: wrap; justify-content: center; gap: 5px;
              padding: 4px 0 8px 0; }}
  .sys-pill {{ display: inline-flex; align-items: center; gap: 5px; padding: 2px 8px;
               border-radius: 999px; border: 1px solid {c_outline}; background: {c_canvas};
               font-size: 10.5px; color: {c_ink}; white-space: nowrap; }}
  .ramp {{ display: inline-flex; align-items: center; gap: 5px; white-space: nowrap; }}
  .sw {{ width: 10px; height: 10px; border-radius: 999px; display: inline-block; }}
</style>
</head>
<body>
<div class="wrap">
  <div class="stage">
    <svg viewBox="0 0 220 340" width="205" height="305"
         role="img" aria-label="Human organ expression map">
      <g fill="{c_sil}" stroke="{c_outline}" stroke-width="1.2">
        <ellipse cx="110" cy="40" rx="26" ry="31" />
        <rect x="98" y="68" width="24" height="18" rx="6" />
        <path d="{silhouette_path}" />
      </g>
      <ellipse cx="110" cy="34" rx="18" ry="15" opacity="{brain_o}"
               fill="{brain_f}" stroke="{brain_s}" stroke-width="{brain_w}">
        <title>{brain_t}</title>
      </ellipse>
      <ellipse cx="110" cy="79" rx="9" ry="5" opacity="{thy_o}"
               fill="{thy_f}" stroke="{thy_s}" stroke-width="{thy_w}">
        <title>{thy_t}</title>
      </ellipse>
      <ellipse cx="92" cy="120" rx="14" ry="22" opacity="{lung_o}"
               fill="{lung_f}" stroke="{lung_s}" stroke-width="{lung_w}">
        <title>{lung_t}</title>
      </ellipse>
      <ellipse cx="128" cy="120" rx="14" ry="22" opacity="{lung_o}"
               fill="{lung_f}" stroke="{lung_s}" stroke-width="{lung_w}">
        <title>{lung_t}</title>
      </ellipse>
      <circle cx="114" cy="125" r="10" opacity="{heart_o}"
              fill="{heart_f}" stroke="{heart_s}" stroke-width="{heart_w}">
        <title>{heart_t}</title>
      </circle>
      <path d="{liver_path}" opacity="{liver_o}"
            fill="{liver_f}" stroke="{liver_s}" stroke-width="{liver_w}">
        <title>{liver_t}</title>
      </path>
      <ellipse cx="126" cy="158" rx="11" ry="9" opacity="{stom_o}"
               fill="{stom_f}" stroke="{stom_s}" stroke-width="{stom_w}">
        <title>{stom_t}</title>
      </ellipse>
      <ellipse cx="139" cy="156" rx="5" ry="8" opacity="{spl_o}"
               fill="{spl_f}" stroke="{spl_s}" stroke-width="{spl_w}">
        <title>{spl_t}</title>
      </ellipse>
      <rect x="103" y="166" width="24" height="7" rx="3.5" opacity="{panc_o}"
            fill="{panc_f}" stroke="{panc_s}" stroke-width="{panc_w}">
        <title>{panc_t}</title>
      </rect>
      <ellipse cx="92" cy="178" rx="6" ry="9" opacity="{kid_o}"
               fill="{kid_f}" stroke="{kid_s}" stroke-width="{kid_w}">
        <title>{kid_t}</title>
      </ellipse>
      <ellipse cx="128" cy="178" rx="6" ry="9" opacity="{kid_o}"
               fill="{kid_f}" stroke="{kid_s}" stroke-width="{kid_w}">
        <title>{kid_t}</title>
      </ellipse>
      <rect x="88" y="188" width="44" height="24" rx="9" opacity="{int_o}"
            fill="{int_f}" stroke="{int_s}" stroke-width="{int_w}">
        <title>{int_t}</title>
      </rect>
      <ellipse cx="110" cy="224" rx="12" ry="8" opacity="{rep_o}"
               fill="{rep_f}" stroke="{rep_s}" stroke-width="{rep_w}">
        <title>{rep_t}</title>
      </ellipse>
    </svg>
  </div>
  <div class="sys-row">{systemic_html}</div>
  <div class="legend">
    {lead_html}
    <span class="ramp">
      <span class="sw" style="background:{theme.CHROME.ink_muted};" title="Low (1-10)"></span>
      <span class="sw" style="background:{theme.MAP_CATEGORICAL_PALETTE[5]};"
            title="Moderate (10-50)"></span>
      <span class="sw" style="background:{theme.SEMANTIC.protein};" title="High (>=50)"></span>
      <span>Low to High</span>
    </span>
  </div>
</div>
</body>
</html>"""


def render_body_map(
    tissues: Sequence[Mapping[str, Any]],
    *,
    selected_tissue: str | None = None,
    height: int = 420,
) -> None:
    """Mount the anatomical organ expression map in Streamlit."""
    markup = build_body_map_html(tissues, selected_tissue=selected_tissue, height=height)
    components.html(markup, height=height, scrolling=False)
