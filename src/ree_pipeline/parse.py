"""Flatten REE JSON:API documents into long, typed observation rows."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any


@dataclass(frozen=True)
class Observation:
    dataset: str
    series_id: str
    series_title: str
    series_type: str | None  # e.g. "Renovable" / "No-Renovable" for generation
    series_group: str | None  # parent series for nested ("composite") documents
    ts_utc: datetime
    ts_local: str  # original ISO string with offset, kept for auditability
    value: float | None
    percentage: float | None


def _parse_ts(raw: str) -> datetime:
    # REE sends e.g. "2024-03-31T02:00:00.000+02:00"; fromisoformat handles millis + offset.
    return datetime.fromisoformat(raw).astimezone(UTC).replace(tzinfo=None)


def _to_float(raw: Any) -> float | None:
    if raw is None or raw == "":
        return None
    return float(raw)


def _walk(item: dict[str, Any], group: str | None) -> Iterator[tuple[dict[str, Any], str | None]]:
    """Yield leaf series. Some widgets nest series under `attributes.content`."""
    attrs = item.get("attributes", {})
    children = attrs.get("content")
    if children:
        for child in children:
            yield from _walk(child, attrs.get("title") or item.get("type"))
    else:
        yield item, group


def parse_document(dataset: str, payload: dict[str, Any]) -> list[Observation]:
    rows: list[Observation] = []
    for top in payload.get("included", []):
        for series, group in _walk(top, None):
            attrs = series.get("attributes", {})
            title = attrs.get("title") or series.get("type") or "unknown"
            series_id = str(series.get("id") or title)
            for point in attrs.get("values") or []:
                rows.append(
                    Observation(
                        dataset=dataset,
                        series_id=series_id,
                        series_title=title,
                        series_type=attrs.get("type"),
                        series_group=group,
                        ts_utc=_parse_ts(point["datetime"]),
                        ts_local=point["datetime"],
                        value=_to_float(point.get("value")),
                        percentage=_to_float(point.get("percentage")),
                    )
                )
    return rows
