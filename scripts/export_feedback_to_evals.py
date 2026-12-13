#!/usr/bin/env python3
"""Export downvoted assistant turns from `message_feedback` into candidate golden eval cases.

Usage:
  cd apps/backend
  uv run python ../../scripts/export_feedback_to_evals.py --limit 50
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

REPO_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = REPO_ROOT / "apps" / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.security_guardrails import detect_prompt_injection  # noqa: E402
from app.db.neon import neon_db  # noqa: E402

DEFAULT_OUT = REPO_ROOT / "evals" / "feedback_candidates.jsonl"


async def export_downvoted_feedback(out_path: Path, limit: int) -> int:
    if not await neon_db.connect() or not neon_db.pool:
        print("Neon DB unavailable; cannot export feedback.", file=sys.stderr)
        return 0
    try:
        async with neon_db.pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT id, query, response, reason, created_at
                FROM message_feedback
                WHERE rating = 'down'
                ORDER BY created_at DESC
                LIMIT $1
                """,
                limit,
            )
    finally:
        await neon_db.disconnect()

    seen_queries: set[str] = set()
    if out_path.exists():
        for line in out_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                seen_queries.add(str(json.loads(line).get("query", "")).strip().lower())

    added = 0
    lines_to_append: list[str] = []
    for row in rows:
        query = str(row["query"]).strip()
        if not query or query.lower() in seen_queries:
            continue
        injected, _ = detect_prompt_injection(query)
        if injected:
            continue
        seen_queries.add(query.lower())
        case = {
            "id": f"feedback-{uuid5(NAMESPACE_URL, str(row['id'])).hex[:8]}",
            "category": "lookup",
            "query": query,
            "expected_file": None,
            "expected_substrings": [],
            "feedback_reason": row["reason"],
            "previous_response_preview": str(row["response"])[:240],
        }
        lines_to_append.append(json.dumps(case))
        added += 1

    if lines_to_append:
        with out_path.open("a", encoding="utf-8") as fh:
            for ln in lines_to_append:
                _ = fh.write(ln + "\n")
    print(f"Exported {added} downvoted feedback cases to {out_path}")
    return added


def main() -> int:
    parser = argparse.ArgumentParser(description="Export downvoted chat feedback to eval candidates.")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--limit", type=int, default=50)
    args = parser.parse_args()
    _ = asyncio.run(export_downvoted_feedback(args.out, args.limit))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
