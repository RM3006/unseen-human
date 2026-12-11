"""Lightweight upstream release detection for UniProt and Open Targets.

Kept free of Dagster, Polars, and PyIceberg imports so both the Dagster sensor
and standalone CI workflows can check upstream release tags with only ``httpx``.
"""

import argparse
import json
import re
import sys
from collections.abc import Mapping
from pathlib import Path

import httpx

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DBT_PROJECT_PATH = REPO_ROOT / "models" / "dbt_project.yml"

UNIPROT_HEAD_URL = (
    "https://rest.uniprot.org/uniprotkb/search?query=reviewed:true+AND+organism_id:9606&size=1"
)
OT_ROOT_URL = "https://ftp.ebi.ac.uk/pub/databases/opentargets/platform/"
_OT_RELEASE_RE = re.compile(r'href="(\d{2}\.\d{2})/"')
_DBT_VAR_PATTERNS: dict[str, re.Pattern[str]] = {
    "uniprot": re.compile(r'^\s*uniprot_version:\s*["\']?([^"\'\s#]+)["\']?', re.MULTILINE),
    "opentargets": re.compile(r'^\s*ot_version:\s*["\']?([^"\'\s#]+)["\']?', re.MULTILINE),
}


def parse_latest_ot_release(html: str) -> str | None:
    """Return the newest YY.MM Open Targets release tag from FTP directory HTML."""
    matches = _OT_RELEASE_RE.findall(html)
    if not matches:
        return None
    return max(matches, key=lambda v: tuple(int(p) for p in v.split(".")))


def detect_upstream_releases(client: httpx.Client) -> dict[str, str | None]:
    """Query UniProt headers and Open Targets FTP index for active release tags."""
    # 1. Read UniProt x-uniprot-release header with a single-record query.
    up_resp = client.get(UNIPROT_HEAD_URL, timeout=30.0)
    up_resp.raise_for_status()
    uniprot_release = up_resp.headers.get("x-uniprot-release")

    # 2. Parse the newest YY.MM directory from Open Targets EBI FTP.
    ot_resp = client.get(OT_ROOT_URL, follow_redirects=True, timeout=30.0)
    ot_resp.raise_for_status()
    ot_release = parse_latest_ot_release(ot_resp.text)

    return {"uniprot": uniprot_release, "opentargets": ot_release}


def read_tracked_releases(
    dbt_project_path: Path = DEFAULT_DBT_PROJECT_PATH,
) -> dict[str, str | None]:
    """Read tracked UniProt and Open Targets versions from ``models/dbt_project.yml``."""
    text = dbt_project_path.read_text(encoding="utf-8")
    # 1. Extract version variables without requiring a YAML parser dependency.
    tracked: dict[str, str | None] = {}
    for source, pattern in _DBT_VAR_PATTERNS.items():
        match = pattern.search(text)
        tracked[source] = match.group(1).strip() if match else None
    return tracked


def find_changed_releases(
    current: Mapping[str, str | None],
    baseline: Mapping[str, str | None],
) -> list[str]:
    """Return source names whose detected upstream release differs from baseline."""
    return [
        src
        for src, release in current.items()
        if release is not None and release != baseline.get(src)
    ]


def main(argv: list[str] | None = None) -> int:
    """Run CLI release check comparing live upstream tags against ``dbt_project.yml``."""
    parser = argparse.ArgumentParser(
        description="Check UniProt and Open Targets for newer upstream releases."
    )
    parser.add_argument(
        "--dbt-project",
        type=Path,
        default=DEFAULT_DBT_PROJECT_PATH,
        help="Path to models/dbt_project.yml containing tracked baseline versions.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit machine-readable JSON status to stdout.",
    )
    args = parser.parse_args(argv)

    # 1. Read tracked versions and fetch active upstream release headers.
    tracked = read_tracked_releases(args.dbt_project)
    with httpx.Client() as client:
        current = detect_upstream_releases(client)
    changed = find_changed_releases(current, tracked)

    payload = {
        "tracked": tracked,
        "current": current,
        "changed_sources": changed,
        "has_updates": bool(changed),
    }
    if args.json:
        sys.stdout.write(json.dumps(payload) + "\n")
    else:
        sys.stdout.write(f"tracked={tracked} current={current} changed_sources={changed}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
