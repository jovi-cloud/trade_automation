"""Bounded and incremental JSONL readers for operational logs (M4.1).

The desktop dashboard re-read the entire alert log on every refresh (2.5 MB and growing by
~1 MB/day while alerts repeated every poll) and the collector status log is >100 MB. These
helpers never read more than a bounded tail, and the follower reads only bytes appended since
its last call.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

DEFAULT_TAIL_BYTES = 256 * 1024


def read_tail_records(path: Path, *, max_records: int = 500, max_bytes: int = DEFAULT_TAIL_BYTES) -> list[dict[str, Any]]:
    """Newest-last JSON object records from at most the final ``max_bytes`` of ``path``.

    A partial first line inside the window is discarded; malformed lines are skipped.
    """
    if max_records <= 0 or max_bytes <= 0:
        raise ValueError("max_records and max_bytes must be positive")
    try:
        with Path(path).open("rb") as fh:
            fh.seek(0, 2)
            size = fh.tell()
            start = max(0, size - max_bytes)
            fh.seek(start)
            data = fh.read(size - start)
    except OSError:
        return []
    lines = data.split(b"\n")
    if start > 0 and lines:
        lines = lines[1:]
    records: list[dict[str, Any]] = []
    for raw in lines:
        text = raw.decode("utf-8", errors="replace").strip()
        if not text:
            continue
        try:
            rec = json.loads(text)
        except ValueError:
            continue
        if isinstance(rec, dict):
            records.append(rec)
    return records[-max_records:]


class JsonlFollower:
    """Reads complete JSONL records appended since the previous ``read_new`` call.

    Truncation or replacement (size smaller than the stored offset) restarts from offset 0.
    A trailing partial line is held back until it is completed.
    """

    def __init__(self, path: Path, *, start_at_end: bool = True, max_bytes_per_read: int = 4 * 1024 * 1024) -> None:
        self._path = Path(path)
        self._max = int(max_bytes_per_read)
        self._offset = 0
        if start_at_end:
            try:
                self._offset = self._path.stat().st_size
            except OSError:
                self._offset = 0

    @property
    def offset(self) -> int:
        return self._offset

    def read_new(self) -> list[dict[str, Any]]:
        try:
            size = self._path.stat().st_size
        except OSError:
            return []
        if size < self._offset:
            self._offset = 0
        if size == self._offset:
            return []
        try:
            with self._path.open("rb") as fh:
                fh.seek(self._offset)
                data = fh.read(min(size - self._offset, self._max))
        except OSError:
            return []
        last_nl = data.rfind(b"\n")
        if last_nl < 0:
            return []
        complete, self._offset = data[: last_nl + 1], self._offset + last_nl + 1
        out: list[dict[str, Any]] = []
        for raw in complete.split(b"\n"):
            text = raw.decode("utf-8", errors="replace").strip()
            if not text:
                continue
            try:
                rec = json.loads(text)
            except ValueError:
                continue
            if isinstance(rec, dict):
                out.append(rec)
        return out
