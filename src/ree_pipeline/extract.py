"""Extract step: download API windows and land them, untouched, as raw JSON files.

Landing raw responses first (instead of loading straight into the warehouse) means the
warehouse can always be rebuilt from disk, and bugs in parsing never cost an API call.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path

from .client import REEClient, date_chunks
from .config import RAW_DIR, Dataset

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class LandedFile:
    dataset: str
    start: date
    end: date
    path: Path


def raw_path(dataset: Dataset, start: date, end: date, raw_dir: Path = RAW_DIR) -> Path:
    return raw_dir / dataset.name / f"{start.isoformat()}_{end.isoformat()}.json"


def extract(
    dataset: Dataset,
    start: date,
    end: date,
    client: REEClient,
    raw_dir: Path = RAW_DIR,
    overwrite: bool = False,
) -> list[LandedFile]:
    landed: list[LandedFile] = []
    for window_start, window_end in date_chunks(start, end, dataset.chunk_days):
        path = raw_path(dataset, window_start, window_end, raw_dir)
        if path.exists() and not overwrite:
            log.debug("skip %s (already landed)", path.name)
        else:
            payload = client.fetch(dataset, window_start, window_end)
            envelope = {
                "_meta": {
                    "dataset": dataset.name,
                    "endpoint": dataset.path,
                    "time_trunc": dataset.time_trunc,
                    "start": window_start.isoformat(),
                    "end": window_end.isoformat(),
                    "extracted_at": datetime.now(UTC).isoformat(),
                },
                "payload": payload,
            }
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(envelope, ensure_ascii=False))
            tmp.replace(path)  # atomic: never leave half-written files behind
        landed.append(LandedFile(dataset.name, window_start, window_end, path))
    return landed
