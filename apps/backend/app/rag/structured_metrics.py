"""Structured benchmark table parser and read-only analytical query engine.

Parses Markdown benchmark tables into typed records so aggregation, filtering,
and top-N ranking queries run deterministically instead of relying on top-k chunk recall.
"""

from __future__ import annotations

import functools
import re
from pathlib import Path
from statistics import mean
from typing import Literal

from pydantic import BaseModel, Field

from app.config import KNOWLEDGE_BASE_DIR

BenchmarkSource = Literal["artificial_analysis", "benchlm", "cursor_bench", "openrouter"]
SortMetric = Literal[
    "score",
    "cost_per_task_usd",
    "input_price_per_1m",
    "output_price_per_1m",
    "speed_tok_s",
    "latency_s",
    "context_tokens",
    "rank",
]
AggregateOp = Literal["none", "avg", "min", "max", "count"]

_TABLE_SEP_RE = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)*\|?\s*$")
_HEADING_RE = re.compile(r"^#{1,6}\s+(.+?)\s*$")
_FIRST_NUM_RE = re.compile(r"(\d[\d,]*(?:\.\d+)?)")
_CONTEXT_RE = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*([kmbKMB])?")


class BenchmarkMetricRow(BaseModel):
    source: BenchmarkSource
    filename: str
    section: str
    model: str
    provider: str | None = None
    rank: float | None = None
    score: float | None = None
    cost_per_task_usd: float | None = None
    input_price_per_1m: float | None = None
    output_price_per_1m: float | None = None
    speed_tok_s: float | None = None
    latency_s: float | None = None
    context_tokens: int | None = None
    raw_cells: dict[str, str] = Field(default_factory=dict)


class BenchmarkQueryArgs(BaseModel):
    source: BenchmarkSource | None = Field(
        None,
        description="Optional benchmark dataset filter: artificial_analysis, benchlm, cursor_bench, or openrouter.",
    )
    provider: str | None = Field(
        None,
        max_length=60,
        description="Optional provider/creator filter, e.g. 'Google', 'OpenAI', 'Anthropic'.",
    )
    model_contains: str | None = Field(
        None,
        max_length=80,
        description="Optional case-insensitive substring match on model name.",
    )
    max_cost_per_task: float | None = Field(
        None,
        ge=0.0,
        description="Maximum cost per task in USD.",
    )
    max_input_price_per_1m: float | None = Field(
        None,
        ge=0.0,
        description="Maximum input price per 1M tokens in USD.",
    )
    min_score: float | None = Field(
        None,
        ge=0.0,
        description="Minimum benchmark score or Intelligence Index.",
    )
    sort_by: SortMetric = Field(
        "score",
        description="Metric field to sort or aggregate by.",
    )
    descending: bool = Field(
        True,
        description="Sort descending (True for highest score/speed; False for lowest cost/rank/latency).",
    )
    aggregate: AggregateOp = Field(
        "none",
        description="Optional aggregation over matching rows: none, avg, min, max, or count.",
    )
    limit: int = Field(
        10,
        ge=1,
        le=25,
        description="Maximum number of matching rows to return.",
    )


class BenchmarkQueryResult(BaseModel):
    total_matches: int
    aggregate_op: AggregateOp
    aggregate_value: float | None = None
    rows: list[BenchmarkMetricRow] = Field(default_factory=list)


def infer_source_from_filename(filename: str) -> BenchmarkSource | None:
    low = filename.lower()
    if "artificial_analysis" in low:
        return "artificial_analysis"
    if "benchlm" in low:
        return "benchlm"
    if "cursor" in low:
        return "cursor_bench"
    if "openrouter" in low:
        return "openrouter"
    return None


def _parse_first_float(value: str) -> float | None:
    if not value or value.strip().lower() in {"n/a", "na", "-", "not listed"}:
        return None
    match = _FIRST_NUM_RE.search(value)
    if not match:
        return None
    try:
        return float(match.group(1).replace(",", ""))
    except ValueError:
        return None


def _parse_context_tokens(value: str) -> int | None:
    if not value or value.strip().lower() in {"n/a", "na", "-"}:
        return None
    match = _CONTEXT_RE.search(value)
    if not match:
        return None
    try:
        num = float(match.group(1).replace(",", ""))
    except ValueError:
        return None
    unit = (match.group(2) or "").lower()
    mult = {"k": 1_000, "m": 1_000_000, "b": 1_000_000_000}.get(unit, 1)
    return round(num * mult)


def _parse_in_out_prices(value: str) -> tuple[float | None, float | None]:
    if "/" not in value:
        return None, None
    left, right = value.split("/", 1)
    return _parse_first_float(left), _parse_first_float(right)


def _split_pipe_row(line: str) -> list[str]:
    stripped = line.strip().removeprefix("|").removesuffix("|")
    return [cell.strip() for cell in stripped.split("|")]


def parse_markdown_benchmark_tables(text: str, filename: str) -> list[BenchmarkMetricRow]:
    """Extract normalized metric rows from Markdown tables in a benchmark file."""
    source = infer_source_from_filename(filename)
    if source is None:
        return []

    lines = text.splitlines()
    section = filename
    rows_out: list[BenchmarkMetricRow] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        heading = _HEADING_RE.match(line.strip())
        if heading:
            section = heading.group(1).strip()
            i += 1
            continue

        if "|" in line and i + 1 < len(lines) and _TABLE_SEP_RE.match(lines[i + 1]):
            headers = _split_pipe_row(line)
            i += 2
            while i < len(lines) and lines[i].strip() and "|" in lines[i]:
                cells = _split_pipe_row(lines[i])
                i += 1
                if len(cells) != len(headers):
                    continue
                raw = dict(zip(headers, cells, strict=True))
                row = _row_from_cells(source, filename, section, raw)
                if row is not None:
                    rows_out.append(row)
            continue
        i += 1
    return rows_out


def _row_from_cells(
    source: BenchmarkSource,
    filename: str,
    section: str,
    raw: dict[str, str],
) -> BenchmarkMetricRow | None:
    lower_map = {k.lower(): v for k, v in raw.items()}

    def _get(*prefixes: str) -> str:
        for key, val in lower_map.items():
            if any(key.startswith(p) or p in key for p in prefixes):
                return val
        return ""

    model = _get("model")
    if not model:
        return None

    provider = _get("provider", "creator") or None
    rank = _parse_first_float(_get("observed rank", "rank"))
    context_tokens = _parse_context_tokens(_get("context"))

    score: float | None = None
    cost_per_task: float | None = None
    in_price: float | None = None
    out_price: float | None = None
    speed: float | None = None
    latency: float | None = None

    if source == "artificial_analysis":
        score = _parse_first_float(_get("intelligence index"))
        cost_per_task = _parse_first_float(_get("cost per task"))
        speed = _parse_first_float(_get("median output speed", "output speed"))
        latency = _parse_first_float(_get("latency"))
    elif source == "benchlm":
        score = _parse_first_float(_get("score"))
        in_price, out_price = _parse_in_out_prices(_get("input / output price"))
    elif source == "cursor_bench":
        score = _parse_first_float(_get("cursorbench"))
        cost_per_task = _parse_first_float(_get("cost / task"))
    elif source == "openrouter":
        in_price = _parse_first_float(_get("input $/1m", "input"))
        out_price = _parse_first_float(_get("output $/1m", "output"))

    return BenchmarkMetricRow(
        source=source,
        filename=filename,
        section=section,
        model=model,
        provider=provider,
        rank=rank,
        score=score,
        cost_per_task_usd=cost_per_task,
        input_price_per_1m=in_price,
        output_price_per_1m=out_price,
        speed_tok_s=speed,
        latency_s=latency,
        context_tokens=context_tokens,
        raw_cells=raw,
    )


@functools.lru_cache(maxsize=4)
def load_benchmark_rows(kb_dir: Path = KNOWLEDGE_BASE_DIR) -> tuple[BenchmarkMetricRow, ...]:
    """Load and cache all structured rows from Markdown files in ``kb_dir``."""
    if not kb_dir.exists():
        return ()
    all_rows: list[BenchmarkMetricRow] = []
    for path in sorted(kb_dir.glob("*.md")):
        all_rows.extend(
            parse_markdown_benchmark_tables(path.read_text(encoding="utf-8-sig"), path.name)
        )
    return tuple(all_rows)


def query_metrics(
    args: BenchmarkQueryArgs,
    rows: tuple[BenchmarkMetricRow, ...] | list[BenchmarkMetricRow] | None = None,
) -> BenchmarkQueryResult:
    """Filter, sort, and optionally aggregate structured benchmark metric rows."""
    dataset = load_benchmark_rows() if rows is None else rows
    filtered: list[BenchmarkMetricRow] = []
    prov_filter = args.provider.strip().lower() if args.provider else None
    model_filter = args.model_contains.strip().lower() if args.model_contains else None

    for row in dataset:
        if args.source and row.source != args.source:
            continue
        if prov_filter and prov_filter not in (row.provider or "").lower():
            continue
        if model_filter and model_filter not in row.model.lower():
            continue
        if args.max_cost_per_task is not None and (
            row.cost_per_task_usd is None or row.cost_per_task_usd > args.max_cost_per_task
        ):
            continue
        if args.max_input_price_per_1m is not None and (
            row.input_price_per_1m is None or row.input_price_per_1m > args.max_input_price_per_1m
        ):
            continue
        if args.min_score is not None and (row.score is None or row.score < args.min_score):
            continue
        filtered.append(row)

    metric_values = [
        float(val) for row in filtered if (val := getattr(row, args.sort_by)) is not None
    ]

    agg_val: float | None = None
    if args.aggregate == "count":
        agg_val = float(len(filtered))
    elif metric_values:
        if args.aggregate == "avg":
            agg_val = round(mean(metric_values), 4)
        elif args.aggregate == "min":
            agg_val = min(metric_values)
        elif args.aggregate == "max":
            agg_val = max(metric_values)

    with_metric = [r for r in filtered if getattr(r, args.sort_by) is not None]
    without_metric = [r for r in filtered if getattr(r, args.sort_by) is None]
    with_metric.sort(key=lambda r: float(getattr(r, args.sort_by)), reverse=args.descending)
    ordered = [*with_metric, *without_metric][: args.limit]

    return BenchmarkQueryResult(
        total_matches=len(filtered),
        aggregate_op=args.aggregate,
        aggregate_value=agg_val,
        rows=ordered,
    )


def format_metrics_markdown(result: BenchmarkQueryResult, sort_by: SortMetric) -> str:
    """Format query results as compact Markdown rows preserving original cell values."""
    if result.total_matches == 0:
        return "No structured benchmark rows matched those filters."

    lines: list[str] = [f"Matched {result.total_matches} benchmark entries (sorted by {sort_by}):"]
    if result.aggregate_op != "none" and result.aggregate_value is not None:
        lines.append(f"Aggregate {result.aggregate_op}({sort_by}) = {result.aggregate_value:g}")

    for row in result.rows:
        summary_pairs = [f"{k}: {v}" for k, v in row.raw_cells.items() if v and v != "n/a"]
        lines.append(f"- [{row.filename} | {row.section}] " + " | ".join(summary_pairs))
    return "\n".join(lines)
