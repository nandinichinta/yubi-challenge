"""Safe JSONL input and output helpers."""

import json
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .models import AuditResult


@dataclass(frozen=True)
class ParsedJsonLine:
    """The result of parsing one input line."""

    line_number: int
    payload: dict[str, Any] | None
    error: str | None


def read_jsonl(path: str | Path) -> Iterator[ParsedJsonLine]:
    """Yield one parse result per non-empty or malformed input line.

    A malformed line becomes an error result instead of terminating the whole
    stream. Schema validation is performed by the caller after parsing.
    """

    with Path(path).open(encoding="utf-8") as input_file:
        for line_number, raw_line in enumerate(input_file, start=1):
            text = raw_line.strip()

            if not text:
                yield ParsedJsonLine(line_number, None, "blank input line")
                continue

            try:
                value = json.loads(text)
            except json.JSONDecodeError as error:
                yield ParsedJsonLine(
                    line_number,
                    None,
                    f"invalid JSON: {error.msg}",
                )
                continue

            if not isinstance(value, dict):
                yield ParsedJsonLine(
                    line_number,
                    None,
                    "JSON value must be an object",
                )
                continue

            yield ParsedJsonLine(line_number, value, None)


def write_results(path: str | Path, results: list[AuditResult]) -> None:
    """Write audit results as one JSON object per line."""

    with Path(path).open("w", encoding="utf-8") as output_file:
        output_file.writelines(result.model_dump_json() + "\n" for result in results)

