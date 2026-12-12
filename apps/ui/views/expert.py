"""Page 4: Expert Lab (Dedicated Biotech and Technical Reviewer Space).

Presents one focused technical tool at a time via a clean 3-way selector so
scientific depth never clutters the editorial Story or Explore a Protein views:
1. Target Prioritizer (multi-omics scoring workbench)
2. AI Benchmarks & Transfer (whitened ESM-2 transfer + ClinVar ROC/PR)
3. Open Targets Release Tracker (epoch-safe multi-release evidence diffs)
"""

import streamlit as st

from apps.ui.components import primitives
from apps.ui.views import ai_lab, discover

_LAB_TOOLS: tuple[str, ...] = (
    "1. Target Prioritizer",
    "2. AI Benchmarks & Transfer",
    "3. Open Targets Release Tracker",
)


def render() -> None:
    """Render Page 4: Expert Lab with strictly one active tool at a time."""
    primitives.page_header(
        "Expert Lab",
        "Quantitative Target Discovery & AI Validation",
        (
            "Dedicated scientific workspace exposing multi-omics scoring weights, "
            "whitened ESM-2 druggability transfer, ClinVar zero-shot benchmarks, "
            "and epoch-safe Open Targets release diffs."
        ),
    )

    active_tool = st.segmented_control(
        "Choose a technical tool",
        options=_LAB_TOOLS,
        default=_LAB_TOOLS[0],
        key="expert_lab_tool",
        label_visibility="collapsed",
    )
    st.divider()

    if active_tool == _LAB_TOOLS[1]:
        t_tr, t_bm, t_llm = st.tabs(
            [
                "Druggability Transfer (ESM-2)",
                "ClinVar Zero-Shot Benchmark",
                "LLM Faithfulness Audit",
            ]
        )
        with t_tr:
            ai_lab._render_tab_transfer()  # pyright: ignore[reportPrivateUsage]
        with t_bm:
            ai_lab._render_tab_benchmark()  # pyright: ignore[reportPrivateUsage]
        with t_llm:
            ai_lab._render_tab_llm_audit()  # pyright: ignore[reportPrivateUsage]
    elif active_tool == _LAB_TOOLS[2]:
        ai_lab._render_tab_release_tracker()  # pyright: ignore[reportPrivateUsage]
    else:
        options = discover._load_filter_options()  # pyright: ignore[reportPrivateUsage]
        discover._render_discovery_workbench(options)  # pyright: ignore[reportPrivateUsage]
