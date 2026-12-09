"""Unseen Human: Editorial Human Proteome Story and Expert Target Workbench.

Entry point configuring wide layout inside a centered 1260px editorial column,
Apple cool-neutral global CSS tokens, top-level st.navigation across the four
locked destinations (Story | Explore a Protein | Proteome Map | Expert Lab),
and backward-compatible ?accession=... deep-link routing.
"""

import sys
from pathlib import Path
from typing import Any

import streamlit as st

# 1. Ensure repository root is importable when launched via streamlit run apps/ui/app.py.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from apps.ui import state, theme  # noqa: E402
from apps.ui.components import primitives  # noqa: E402
from apps.ui.views import expert, map_view, protein, story  # noqa: E402

st.set_page_config(
    page_title="Unseen Human",
    layout="wide",
)
theme.inject_global_css()

# 2. Register the four locked destinations with hidden native nav for custom pill bar.
story_page = st.Page(
    story.render,
    title="Story",
    url_path="story",
    default=True,
)
protein_page = st.Page(
    protein.render,
    title="Explore a Protein",
    url_path="protein",
)
map_page = st.Page(
    map_view.render,
    title="Proteome Map",
    url_path="map",
)
expert_page = st.Page(
    expert.render,
    title="Expert Lab",
    url_path="expert",
)

page_registry: dict[str, Any] = {
    "story": story_page,
    "protein": protein_page,
    "target": protein_page,
    "map": map_page,
    "expert": expert_page,
}
state.register_pages(page_registry)

active_page = st.navigation(
    [story_page, protein_page, map_page, expert_page],
    position="hidden",
)

# 3. Route root ?accession=... deep links directly to Explore a Protein.
url_accession = st.query_params.get("accession")
if active_page == story_page and isinstance(url_accession, str) and url_accession.strip():
    state.open_target(url_accession.strip())

# 4. Render the 1260px-aligned monochrome segmented pill top navigation.
primitives.top_nav(
    [
        primitives.NavItem(slug="story", page=story_page, label="Story"),
        primitives.NavItem(
            slug="protein",
            page=protein_page,
            label="Explore a Protein",
            query_params={"accession": state.current_accession()},
        ),
        primitives.NavItem(slug="map", page=map_page, label="Proteome Map"),
        primitives.NavItem(slug="expert", page=expert_page, label="Expert Lab"),
    ],
    active_page,
)

active_page.run()
