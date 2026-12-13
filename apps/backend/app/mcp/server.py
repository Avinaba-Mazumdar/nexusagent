"""Public, read-only MCP server (Streamable HTTP at /mcp, or stdio with `python -m app.mcp.server`).

Tools follow the search/fetch shape ChatGPT connectors expect; Claude and other clients use them too.
"""

import json
import time
from uuid import UUID

from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings

from app.config import KNOWLEDGE_BASE_DIR, settings
from app.core.audit_log import default_audit_logger
from app.core.rate_limiter import mcp_embedding_budget
from app.core.security_events import security_event
from app.core.security_guardrails import (
    WITHHELD_PASSAGE,
    detect_prompt_injection,
    sanitize_retrieved_chunks,
    screen_passage,
    scrub_sensitive_information,
)
from app.db.neon import neon_db
from app.rag.hybrid_search import default_hybrid_search_engine
from app.rag.structured_metrics import (
    BenchmarkQueryArgs,
    BenchmarkSource,
    SortMetric,
    load_benchmark_rows,
    query_metrics,
)

MCP_AUDIT_SOURCE = "mcp-public"

mcp = MCPServer(
    "nexusagent",
    instructions="Search LLM benchmark documents (Artificial Analysis, BenchLM, CursorBench, OpenRouter).",
)


async def _db():
    if not neon_db.pool:
        _ = await neon_db.connect()


def _url(document_id: str, chunk_id: str) -> str:
    return f"https://{settings.PUBLIC_SITE_HOST}/?doc={document_id}&chunk={chunk_id}"


@mcp.tool()
async def search(query: str) -> dict[str, object]:
    """Search the LLM benchmark knowledge base. Returns up to 8 matching passages (id, title, url)."""
    started = time.perf_counter()
    await _db()
    # Chat quota does not cover this public endpoint. After the daily embedding budget, search
    # stays available on the lexical index and stops calling the embedding API.
    use_embeddings = mcp_embedding_budget.hit("mcp")
    if not use_embeddings:
        security_event("quota.exceeded", ip="mcp", kind="mcp_embedding")
    results, _ = sanitize_retrieved_chunks(
        await default_hybrid_search_engine.search(
            query=query[:1000], limit=8, use_embeddings=use_embeddings
        )
    )
    result_data: dict[str, object] = {
        "results": [
            {
                "id": f"{r.document_id}:{r.id}",
                "title": f"{r.filename} - {' > '.join(r.header_path) or 'passage'}",
                "url": _url(r.document_id, r.id),
            }
            for r in results
        ]
    }
    _ = await default_audit_logger.log_tool_audit(
        tool_name="mcp.search",
        input_args={"query": query[:200]},
        output_summary={"results": len(results)},
        duration_ms=max(int((time.perf_counter() - started) * 1000), 1),
        mcp_server=MCP_AUDIT_SOURCE,
    )
    return result_data


@mcp.tool()
async def fetch(id: str) -> dict[str, object]:
    """Fetch the full text of a passage returned by `search` (id is `document_id:chunk_id`)."""
    started = time.perf_counter()
    parts = id.split(":", 1)
    if len(parts) != 2:
        raise ValueError(f"Invalid id format: {id}. Expected 'document_id:chunk_id'")
    doc_str, chunk_str = parts
    try:
        doc_id = UUID(doc_str)
        chunk_id = UUID(chunk_str)
    except ValueError as exc:
        raise ValueError(f"Invalid UUID in id: {id}") from exc

    await _db()
    chunk = await neon_db.get_document_chunk(doc_id, chunk_id)
    if not chunk:
        raise ValueError(f"Passage not found: {id}")

    doc = await neon_db.get_document_by_id(doc_id)
    filename = doc.filename if doc else "document"

    safe, _reason = screen_passage(chunk.content)
    result_data: dict[str, object] = {
        "id": id,
        "title": filename,
        "text": safe if safe is not None else WITHHELD_PASSAGE,
        "url": _url(str(doc_id), str(chunk_id)),
        "metadata": chunk.metadata,
    }
    _ = await default_audit_logger.log_tool_audit(
        tool_name="mcp.fetch",
        input_args={"id": id[:100]},
        output_summary={"chars": len(chunk.content)},
        duration_ms=max(int((time.perf_counter() - started) * 1000), 1),
        mcp_server=MCP_AUDIT_SOURCE,
    )
    return result_data


_SOURCE_FILES: dict[str, str] = {
    "artificial_analysis": "artificial_analysis.md",
    "benchlm": "benchlm_evals.md",
    "cursor_bench": "cursor_bench.md",
    "openrouter": "openrouter_metrics.md",
}


@mcp.tool()
async def compare_models(
    models: list[str], source: BenchmarkSource | None = None
) -> dict[str, object]:
    """Compare 2 to 4 LLM models side by side across structured benchmark tables."""
    if not settings.MCP_EXTENDED_TOOLS_ENABLED:
        raise ValueError("Extended MCP tools are disabled.")
    if not (2 <= len(models) <= 4):
        raise ValueError("Provide between 2 and 4 model names to compare.")

    started = time.perf_counter()
    clean_models: list[str] = []
    for m in models:
        name = m.strip()[:80]
        if not name:
            raise ValueError("Model names must be non-empty.")
        injected, _ = detect_prompt_injection(name)
        if injected:
            raise ValueError("Model name rejected by security guardrails.")
        clean_models.append(name)

    rows = load_benchmark_rows()
    comparisons: dict[str, list[dict[str, object]]] = {}
    for model_name in clean_models:
        needle = model_name.lower()
        matched = [
            {
                "source": r.source,
                "model": r.model,
                "provider": r.provider,
                "rank": r.rank,
                "score": r.score,
                "costPerTaskUsd": r.cost_per_task_usd,
                "inputPricePer1M": r.input_price_per_1m,
                "outputPricePer1M": r.output_price_per_1m,
                "speedTokS": r.speed_tok_s,
                "latencyS": r.latency_s,
                "contextTokens": r.context_tokens,
            }
            for r in rows
            if needle in r.model.lower() and (source is None or r.source == source)
        ][:10]
        comparisons[model_name] = matched

    _ = await default_audit_logger.log_tool_audit(
        tool_name="mcp.compare_models",
        input_args={"models": clean_models, "source": source},
        output_summary={"matched_counts": {k: len(v) for k, v in comparisons.items()}},
        duration_ms=max(int((time.perf_counter() - started) * 1000), 1),
        mcp_server=MCP_AUDIT_SOURCE,
    )
    return {"source": source, "comparisons": comparisons}


@mcp.tool()
async def filter_leaderboard(
    source: BenchmarkSource | None = None,
    provider: str | None = None,
    max_cost_per_task: float | None = None,
    min_score: float | None = None,
    sort_by: SortMetric = "score",
    descending: bool = True,
    limit: int = 10,
) -> dict[str, object]:
    """Filter and rank structured LLM benchmark rows by score, cost, speed, or context."""
    if not settings.MCP_EXTENDED_TOOLS_ENABLED:
        raise ValueError("Extended MCP tools are disabled.")

    started = time.perf_counter()
    for text_filter in (provider,):
        if text_filter:
            injected, _ = detect_prompt_injection(text_filter)
            if injected:
                raise ValueError("Filter rejected by security guardrails.")

    args = BenchmarkQueryArgs(
        source=source,
        provider=provider,
        max_cost_per_task=max_cost_per_task,
        min_score=min_score,
        sort_by=sort_by,
        descending=descending,
        limit=limit,
    )
    result = query_metrics(args)
    _ = await default_audit_logger.log_tool_audit(
        tool_name="mcp.filter_leaderboard",
        input_args=args.model_dump(exclude_none=True),
        output_summary={"total_matches": result.total_matches, "returned": len(result.rows)},
        duration_ms=max(int((time.perf_counter() - started) * 1000), 1),
        mcp_server=MCP_AUDIT_SOURCE,
    )
    return {
        "totalMatches": result.total_matches,
        "rows": [r.model_dump(exclude={"raw_cells"}) for r in result.rows],
    }


@mcp.resource("benchmark://corpus")
def benchmark_corpus_manifest() -> str:
    """JSON manifest of available benchmark datasets and structured row counts."""
    rows = load_benchmark_rows()
    counts: dict[str, int] = {}
    for row in rows:
        counts[row.source] = counts.get(row.source, 0) + 1
    manifest = {
        "datasets": [
            {
                "source": src,
                "filename": fname,
                "uri": f"benchmark://{src}",
                "rows": counts.get(src, 0),
            }
            for src, fname in _SOURCE_FILES.items()
        ]
    }
    return json.dumps(manifest, indent=2)


@mcp.resource("benchmark://{source}")
def benchmark_dataset_resource(source: str) -> str:
    """Read-only sanitized Markdown content for a named benchmark dataset."""
    filename = _SOURCE_FILES.get(source.strip().lower())
    if not filename:
        raise ValueError(f"Unknown benchmark source: {source}")
    path = KNOWLEDGE_BASE_DIR / filename
    if not path.exists():
        raise ValueError(f"Benchmark file missing: {filename}")
    return scrub_sensitive_information(path.read_text(encoding="utf-8-sig"), preserve_lines=True)


@mcp.prompt()
def evaluate_model_tradeoffs(use_case: str, max_cost_per_task: float | None = None) -> str:
    """Prompt template guiding external assistants to evaluate LLM quality/cost/latency tradeoffs."""
    budget = (
        f" staying under ${max_cost_per_task:.2f} per task" if max_cost_per_task is not None else ""
    )
    return (
        f"Evaluate frontier LLM tradeoffs for use case '{use_case}'{budget}. "
        "First call `filter_leaderboard` across `cursor_bench`, `artificial_analysis`, and `benchlm`, "
        "then call `compare_models` on the top 3 candidates and cite exact figures from `search`/`fetch`."
    )


def mcp_transport_security() -> TransportSecuritySettings:
    """DNS rebinding allowlist for the public MCP endpoint.

    Host must be this site, the API host, localhost, or a host named explicitly in
    EXTRA_ALLOWED_HOSTS / RENDER_EXTERNAL_HOSTNAME (exact names, validated in config; no wildcards).
    Origin may be absent: Claude, ChatGPT, and Cursor connectors call the server without a browser
    Origin. A present Origin must be one we already allow for the web app, or a localhost port.
    """
    site = settings.PUBLIC_SITE_HOST
    api = f"api.{site}"
    hosts = [
        site,
        f"{site}:*",
        api,
        f"{api}:*",
        "localhost",
        "localhost:*",
        "127.0.0.1",
        "127.0.0.1:*",
    ]
    for extra in settings.extra_allowed_hosts:
        for entry in (extra, f"{extra}:*"):
            if entry not in hosts:
                hosts.append(entry)
    if settings.is_dev:
        hosts.extend(["testserver", "testserver:*"])
    configured = settings.CORS_ORIGINS
    origins = list(configured) if isinstance(configured, list) else [str(configured)]
    for extra in ("http://localhost:*", "http://127.0.0.1:*"):
        if extra not in origins:
            origins.append(extra)
    return TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=hosts,
        allowed_origins=origins,
    )


def create_streamable_http_app():
    return mcp.streamable_http_app(
        streamable_http_path="/mcp",
        stateless_http=True,
        json_response=True,
        transport_security=mcp_transport_security(),
    )


mcp_http_app = create_streamable_http_app()


if __name__ == "__main__":
    mcp.run()  # stdio
