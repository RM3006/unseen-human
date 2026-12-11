"""Unit tests for lightweight upstream release detection and Dagster sensor."""

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import httpx
import pytest
from dagster import RunRequest, SkipReason, build_sensor_context

from unseen_human import release_check, sensors


def test_parse_latest_ot_release_selects_newest_tag() -> None:
    """Select the highest YY.MM directory from Open Targets FTP HTML."""
    html = (
        '<a href="25.03/">25.03/</a>'
        '<a href="25.12/">25.12/</a>'
        '<a href="26.03/">26.03/</a>'
        '<a href="latest/">latest/</a>'
    )
    assert release_check.parse_latest_ot_release(html) == "26.03"
    assert release_check.parse_latest_ot_release("<a href='latest/'>latest/</a>") is None


def test_detect_upstream_releases_parses_headers_and_ftp_html() -> None:
    """Query mocked UniProt and Open Targets endpoints without network access."""

    def _handler(request: httpx.Request) -> httpx.Response:
        if "rest.uniprot.org" in str(request.url):
            return httpx.Response(200, headers={"x-uniprot-release": "2026_02"}, json={})
        if "ftp.ebi.ac.uk" in str(request.url):
            body = '<a href="26.03/">26.03/</a><a href="26.06/">26.06/</a>'
            return httpx.Response(200, text=body)
        raise AssertionError(f"Unexpected URL: {request.url}")

    with httpx.Client(transport=httpx.MockTransport(_handler)) as client:
        detected = release_check.detect_upstream_releases(client)

    assert detected == {"uniprot": "2026_02", "opentargets": "26.06"}


def test_read_tracked_releases_reads_dbt_project_yml(tmp_path: Path) -> None:
    """Read baseline uniprot_version and ot_version vars from dbt_project.yml."""
    # 1. Verify default repo models/dbt_project.yml resolves both keys.
    repo_tracked = release_check.read_tracked_releases()
    assert repo_tracked["uniprot"] is not None
    assert repo_tracked["opentargets"] is not None

    # 2. Verify custom file parsing handles unquoted and single-quoted values.
    custom = tmp_path / "dbt_project.yml"
    custom.write_text(
        "vars:\n  uniprot_version: '2026_01'\n  ot_version: 26.03\n",
        encoding="utf-8",
    )
    assert release_check.read_tracked_releases(custom) == {
        "uniprot": "2026_01",
        "opentargets": "26.03",
    }


def test_release_check_has_no_heavy_pipeline_imports() -> None:
    """Ensure importing release_check never pulls in dagster, polars, or pyiceberg."""
    code = (
        "import sys; import unseen_human.release_check; "
        "heavy = [m for m in ('dagster', 'polars', 'pyiceberg', 'duckdb') if m in sys.modules]; "
        "assert not heavy, f'Unexpected heavy imports: {heavy}'"
    )
    subprocess.run([sys.executable, "-c", code], check=True)


def test_upstream_release_sensor_skips_when_unchanged_and_requests_on_bump(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify Dagster sensor SkipReason and RunRequest cursor transitions."""

    def _tracked() -> dict[str, str | None]:
        return {"uniprot": "2026_01", "opentargets": "26.03"}

    def _same(_client: httpx.Client) -> dict[str, str | None]:
        return {"uniprot": "2026_01", "opentargets": "26.03"}

    def _bumped(_client: httpx.Client) -> dict[str, str | None]:
        return {"uniprot": "2026_01", "opentargets": "26.06"}

    monkeypatch.setattr(sensors, "read_tracked_releases", _tracked)

    # 1. Return SkipReason when upstream matches tracked baseline.
    monkeypatch.setattr(sensors, "detect_upstream_releases", _same)
    ctx_same = build_sensor_context()
    res_same: Any = sensors.upstream_release_sensor(ctx_same)
    assert isinstance(res_same, SkipReason)

    # 2. Return RunRequest and advance cursor when Open Targets advances.
    monkeypatch.setattr(sensors, "detect_upstream_releases", _bumped)
    ctx_bump = build_sensor_context(
        cursor=json.dumps({"uniprot": "2026_01", "opentargets": "26.03"})
    )
    res_bump: Any = sensors.upstream_release_sensor(ctx_bump)
    assert isinstance(res_bump, RunRequest)
    assert res_bump.run_key == "2026_01__26.06"
    assert res_bump.tags["changed_sources"] == "opentargets"
    assert json.loads(ctx_bump.cursor or "{}") == {
        "uniprot": "2026_01",
        "opentargets": "26.06",
    }
