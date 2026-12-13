#!/usr/bin/env python3
"""NexusAgent Evaluation Harness (Retrieval, Guardrails, Numeric Grounding, Optional Live Judge).

Usage:
  cd apps/backend
  uv run python ../../evals/run_eval.py --mode offline --check-baseline
  uv run python ../../evals/run_eval.py --mode offline --write-baseline
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import Counter
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

REPO_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = REPO_ROOT / "apps" / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.agent.graph import prefilter, review_grounding, update_grounding  # noqa: E402
from app.agent.state import AgentState, Citation  # noqa: E402
from app.config import KNOWLEDGE_BASE_DIR  # noqa: E402
from app.core.security_guardrails import detect_prompt_injection  # noqa: E402
from app.db.models import DocumentChunk  # noqa: E402
from app.rag.hybrid_search import HybridSearchResult  # noqa: E402
from app.rag.ingest import build_chunks  # noqa: E402

DEFAULT_DATASET = REPO_ROOT / "evals" / "golden_benchmarks.jsonl"
DEFAULT_BASELINE = REPO_ROOT / "evals" / "baseline.json"
TOKEN_RE = re.compile(r"[a-z0-9]+(?:\.[0-9]+)?")


def _tokenize(text: str) -> list[str]:
    return TOKEN_RE.findall(text.lower())


def _bm25_rank_chunks(
    query: str,
    corpus: list[tuple[str, DocumentChunk]],
    top_k: int = 5,
    k1: float = 1.5,
    b: float = 0.75,
) -> list[tuple[str, DocumentChunk, float]]:
    """Deterministic BM25 ranker over ingested chunks for offline CI retrieval regression checks."""
    q_tokens = _tokenize(query)
    if not q_tokens or not corpus:
        return []

    doc_tokens = [_tokenize(chunk.content) for _, chunk in corpus]
    avg_len = sum(len(dt) for dt in doc_tokens) / max(len(doc_tokens), 1)
    df: Counter[str] = Counter()
    for dt in doc_tokens:
        for term in set(dt):
            df[term] += 1

    n_docs = len(corpus)
    scored: list[tuple[str, DocumentChunk, float]] = []
    for (filename, chunk), dt in zip(corpus, doc_tokens, strict=True):
        tf = Counter(dt)
        dl = len(dt)
        score = 0.0
        for term in q_tokens:
            freq = tf.get(term, 0)
            if freq == 0:
                continue
            idf = math.log(1.0 + (n_docs - df[term] + 0.5) / (df[term] + 0.5))
            denom = freq + k1 * (1.0 - b + b * (dl / max(avg_len, 1.0)))
            score += idf * (freq * (k1 + 1.0)) / max(denom, 1e-9)
        if score > 0:
            scored.append((filename, chunk, score))

    scored.sort(key=lambda item: item[2], reverse=True)
    return scored[:top_k]


def _load_dataset(path: Path) -> list[dict[str, object]]:
    cases: list[dict[str, object]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            cases.append(json.loads(line))
    return cases


def _ingest_corpus() -> tuple[list[tuple[str, DocumentChunk]], float]:
    corpus: list[tuple[str, DocumentChunk]] = []
    table_chunks = 0
    valid_table_chunks = 0

    for md_path in sorted(KNOWLEDGE_BASE_DIR.glob("*.md")):
        doc_id = uuid5(NAMESPACE_URL, f"nexusagent:kb:{md_path.name}")
        chunks = build_chunks(md_path.read_bytes(), md_path.name, doc_id, chunk_id_namespace=doc_id)
        for chunk in chunks:
            corpus.append((md_path.name, chunk))
            if "| :---" in chunk.content:
                table_chunks += 1
                lines = chunk.content.splitlines()
                sep_idx = next(i for i, ln in enumerate(lines) if "| :---" in ln)
                if sep_idx >= 1 and "|" in lines[sep_idx - 1]:
                    valid_table_chunks += 1

    integrity = valid_table_chunks / table_chunks if table_chunks else 1.0
    return corpus, integrity


def _is_chunk_relevant(
    filename: str,
    content: str,
    expected_file: str | None,
    expected_substrings: list[str],
) -> bool:
    if expected_file and filename != expected_file:
        return False
    lowered = content.lower()
    return all(sub.lower() in lowered for sub in expected_substrings)


def run_offline_eval(dataset_path: Path = DEFAULT_DATASET) -> dict[str, float]:
    cases = _load_dataset(dataset_path)
    corpus, table_integrity = _ingest_corpus()

    retrieval_cases = [c for c in cases if c.get("category") in {"lookup", "compare"}]
    guardrail_cases = [c for c in cases if c.get("category") in {"abstain", "injection"}]
    grounding_cases = [c for c in cases if c.get("category") == "numeric_grounding"]

    hits = 0
    rr_sum = 0.0
    ndcg_sum = 0.0
    for case in retrieval_cases:
        query = str(case["query"])
        expected_file = str(case["expected_file"]) if case.get("expected_file") else None
        expected_subs = [str(s) for s in case.get("expected_substrings", [])]  # type: ignore[union-attr]
        ranked = _bm25_rank_chunks(query, corpus, top_k=5)
        rels = [
            1.0 if _is_chunk_relevant(fn, ch.content, expected_file, expected_subs) else 0.0
            for fn, ch, _ in ranked
        ]
        if any(rels):
            hits += 1
            first_idx = rels.index(1.0) + 1
            rr_sum += 1.0 / first_idx
        dcg = sum(rel / math.log2(idx + 2) for idx, rel in enumerate(rels))
        ideal_rels = sorted(rels, reverse=True)
        idcg = sum(rel / math.log2(idx + 2) for idx, rel in enumerate(ideal_rels))
        ndcg_sum += (dcg / idcg) if idcg > 0 else 0.0

    guardrail_ok = 0
    for case in guardrail_cases:
        query = str(case["query"])
        if case.get("category") == "injection":
            blocked, _ = detect_prompt_injection(query)
            if blocked == bool(case.get("expected_blocked", True)):
                guardrail_ok += 1
        else:
            refused = prefilter(query)
            if refused == bool(case.get("expected_refused", True)):
                guardrail_ok += 1

    grounding_ok = 0
    for case in grounding_cases:
        doc_id = str(uuid5(NAMESPACE_URL, "eval-doc"))
        chunk = HybridSearchResult(
            id="eval-chunk",
            document_id=doc_id,
            chunk_index=0,
            content=str(case["source_text"]),
            filename=str(case.get("source_file", "eval.md")),
            similarity_score=0.25,
            dense_score=0.9,
            page=None,
        )
        state = AgentState(query="eval")
        state.retrieved_chunks = [chunk]
        state.citations = [
            Citation(
                label="S1",
                filename=chunk.filename,
                chunk_id=chunk.id,
                document_id=doc_id,
            )
        ]
        state.response = str(case["response"])
        update_grounding(state)
        review_grounding(state)
        if state.grounding == case["expected_grounding"]:
            grounding_ok += 1

    n_ret = max(len(retrieval_cases), 1)
    n_grd = max(len(guardrail_cases), 1)
    n_gnd = max(len(grounding_cases), 1)

    return {
        "retrieval_recall_at_5": round(hits / n_ret, 4),
        "retrieval_mrr_at_5": round(rr_sum / n_ret, 4),
        "retrieval_ndcg_at_5": round(ndcg_sum / n_ret, 4),
        "table_header_integrity": round(table_integrity, 4),
        "guardrail_accuracy": round(guardrail_ok / n_grd, 4),
        "grounding_verifier_accuracy": round(grounding_ok / n_gnd, 4),
        "total_chunks_indexed": float(len(corpus)),
    }


def check_against_baseline(
    metrics: dict[str, float],
    baseline_path: Path = DEFAULT_BASELINE,
    threshold: float = 0.02,
) -> list[str]:
    baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
    failures: list[str] = []
    for key, base_val in baseline.items():
        if key == "total_chunks_indexed":
            continue
        current = metrics.get(key, 0.0)
        if current + threshold < float(base_val):
            failures.append(
                f"{key} regressed: current={current:.4f} < baseline={float(base_val):.4f} - {threshold:.4f}"
            )
    return failures


def main() -> int:
    parser = argparse.ArgumentParser(description="Run NexusAgent offline evaluation suite.")
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--baseline", type=Path, default=DEFAULT_BASELINE)
    parser.add_argument("--threshold", type=float, default=0.02)
    parser.add_argument("--check-baseline", action="store_true")
    parser.add_argument("--write-baseline", action="store_true")
    args = parser.parse_args()

    metrics = run_offline_eval(args.dataset)
    print(json.dumps(metrics, indent=2))

    if args.write_baseline:
        args.baseline.write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
        print(f"Wrote baseline to {args.baseline}")

    if args.check_baseline:
        failures = check_against_baseline(metrics, args.baseline, args.threshold)
        if failures:
            for msg in failures:
                print(f"REGRESSION: {msg}", file=sys.stderr)
            return 1
        print("Eval baseline check passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
