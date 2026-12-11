"""Dagster sensor checking upstream UniProt and Open Targets releases."""

import json
from typing import Any

import httpx
from dagster import (
    AssetKey,
    DefaultSensorStatus,
    RunRequest,
    SensorEvaluationContext,
    SkipReason,
    sensor,  # pyright: ignore[reportUnknownVariableType]
)

from unseen_human.release_check import (
    OT_ROOT_URL,
    UNIPROT_HEAD_URL,
    detect_upstream_releases,
    find_changed_releases,
    parse_latest_ot_release,
    read_tracked_releases,
)

__all__ = [
    "OT_ROOT_URL",
    "UNIPROT_HEAD_URL",
    "detect_upstream_releases",
    "parse_latest_ot_release",
    "upstream_release_sensor",
]


@sensor(
    asset_selection=[
        AssetKey("uniprot_human_reviewed_raw"),
        AssetKey("ot_targets_raw"),
        AssetKey("ot_diseases_raw"),
        AssetKey("ot_associations_raw"),
        AssetKey("ot_drugs_raw"),
        AssetKey("ot_drug_molecules_raw"),
    ],
    minimum_interval_seconds=24 * 60 * 60,
    default_status=DefaultSensorStatus.STOPPED,
)
def upstream_release_sensor(context: SensorEvaluationContext) -> Any:
    """Trigger Bronze ingest when UniProt or Open Targets publishes a new release."""
    with httpx.Client() as client:
        current = detect_upstream_releases(client)

    previous: dict[str, str | None] = (
        json.loads(context.cursor) if context.cursor else read_tracked_releases()
    )

    # 1. Trigger a run only when a new release tag differs from the recorded cursor.
    changed_sources = find_changed_releases(current, previous)
    if not changed_sources:
        return SkipReason(
            f"No new upstream release (uniprot={current['uniprot']}, "
            f"opentargets={current['opentargets']})."
        )

    context.update_cursor(json.dumps(current))
    return RunRequest(
        run_key=f"{current['uniprot']}__{current['opentargets']}",
        tags={"changed_sources": ",".join(changed_sources)},
    )
