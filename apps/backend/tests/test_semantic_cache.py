"""Tests for semantic query caching and bounded grounding self-correction."""

from contextlib import asynccontextmanager
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from app.agent.graph import AgentGraph
from app.agent.state import AgentState, Citation
from app.rag.hybrid_search import HybridSearchResult
from app.rag.semantic_cache import SemanticCache, SemanticCacheEntry
from tests.conftest import FakeLLM, StaticSearch


class _FakeConn:
    def __init__(self, hashes: list[str], *, table_missing: bool = False):
        self._hashes = hashes
        self._table_missing = table_missing

    async def fetch(self, _sql: str, *_args: object) -> list[dict[str, str]]:
        return [{"sha256_hash": h} for h in self._hashes]

    async def fetchrow(self, _sql: str, *_args: object):
        if self._table_missing:
            raise RuntimeError('relation "semantic_cache" does not exist')

    async def execute(self, _sql: str, *_args: object) -> str:
        if self._table_missing:
            raise RuntimeError('relation "semantic_cache" does not exist')
        return "INSERT 0 1"


class _FakePool:
    def __init__(self, hashes: list[str], *, table_missing: bool = False):
        self.hashes = hashes
        self.table_missing = table_missing

    @asynccontextmanager
    async def acquire(self):
        yield _FakeConn(self.hashes, table_missing=self.table_missing)


class _FakeDb:
    def __init__(self, hashes: list[str], *, table_missing: bool = False):
        self.pool = _FakePool(hashes, table_missing=table_missing)


class _FakeEmbeddings:
    def __init__(self, vectors: dict[str, list[float]]):
        self._vectors = vectors

    async def get_embedding(self, text: str) -> list[float]:
        return self._vectors[text]


@pytest.mark.asyncio
async def test_semantic_cache_hit_miss_and_corpus_invalidation(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr("app.rag.semantic_cache.settings.GEMINI_API_KEY", "test-key")
    monkeypatch.setattr("app.rag.semantic_cache.settings.SEMANTIC_CACHE_ENABLED", True)

    db = _FakeDb(["hash-v1"], table_missing=True)
    emb = _FakeEmbeddings(
        {
            "What is Claude Fable 5.2 cost?": [1.0, 0.0, 0.0],
            "Cost of Claude Fable 5.2?": [0.99, 0.14, 0.0],  # cosine ~0.99
            "What is DeepSeek speed?": [0.0, 1.0, 0.0],  # cosine 0.0
        }
    )
    cache = SemanticCache(db=db, embedding_service=emb)  # type: ignore[arg-type]

    entry = SemanticCacheEntry(
        query_text="What is Claude Fable 5.2 cost?",
        response="Claude Fable 5.2 costs $26.54 per task [S1].",
        model="gemini-3.5-flash-lite",
        citations=[Citation(label="S1", filename="aa.md", chunk_id="c1", document_id="d1")],
        grounding="grounded",
    )
    await cache.store(query=entry.query_text, document_id=None, entry=entry)

    # Semantically equivalent query hits memory cache even if DB table doesn't exist yet.
    hit = await cache.lookup("Cost of Claude Fable 5.2?")
    assert hit is not None
    assert hit.response == entry.response

    # Orthogonal query misses.
    assert await cache.lookup("What is DeepSeek speed?") is None

    # Scoped document_id misses global cache.
    assert await cache.lookup("Cost of Claude Fable 5.2?", document_id=uuid4()) is None

    # Corpus update changes fingerprint -> automatic invalidation.
    db.pool.hashes = ["hash-v1", "hash-v2"]
    assert await cache.lookup("Cost of Claude Fable 5.2?") is None


@pytest.mark.asyncio
async def test_agent_graph_serves_cache_hit_from_preload(
    monkeypatch: pytest.MonkeyPatch, fake_llm: FakeLLM
):
    _ = fake_llm(structured_route="benchmark")
    monkeypatch.setattr("app.agent.graph.settings.SEMANTIC_CACHE_ENABLED", True)
    cached_entry = SemanticCacheEntry(
        query_text="Claude Fable cost?",
        response="Claude Fable 5.2 costs $26.54 [S1].",
        model="gemini-3.5-flash-lite",
        citations=[Citation(label="S1", filename="aa.md", chunk_id="c1", document_id="d1")],
        grounding="grounded",
    )
    monkeypatch.setattr(
        "app.agent.graph.default_semantic_cache.lookup",
        AsyncMock(return_value=cached_entry),
    )

    graph = AgentGraph(search_engine=StaticSearch([]))
    final_state = await graph.invoke(AgentState(query="Claude Fable cost?", user_id=uuid4()))

    assert final_state.cache_hit is True
    assert final_state.node_history == ["router", "preload"]
    assert final_state.response == cached_entry.response
    assert final_state.model == "gemini-3.5-flash-lite"
    # Only router usage recorded; 0 inference tokens spent on agent.
    assert [u.step for u in final_state.usage] == ["router"]


@pytest.mark.asyncio
async def test_grounding_self_correction_fixes_hallucinated_number(
    monkeypatch: pytest.MonkeyPatch, fake_llm: FakeLLM
):
    monkeypatch.setattr("app.agent.graph.settings.GROUNDING_SELF_CORRECTION_ENABLED", True)
    monkeypatch.setattr("app.agent.graph.settings.SEMANTIC_CACHE_ENABLED", False)

    _ = fake_llm(
        structured_route="benchmark",
        script=[
            {"text": ["Gemini 4 Neon scores 62 and costs $9.99 per task [S1]."]},
            {"text": ["Gemini 4 Neon scores 62 and costs $6.44 per task [S1]."]},
        ],
    )
    chunk = HybridSearchResult(
        id="c-aa-1",
        document_id=str(uuid4()),
        chunk_index=0,
        content="| 2 | Gemini 4 Neon (Xhigh) | Google | 1M | 62 | $6.44 | 105 |",
        filename="artificial_analysis.md",
        similarity_score=0.3,
        dense_score=0.92,
    )
    graph = AgentGraph(search_engine=StaticSearch([chunk]))
    final_state = await graph.invoke(
        AgentState(query="Gemini 4 Neon score and cost", user_id=uuid4())
    )

    assert final_state.correction_applied is True
    assert "$6.44" in final_state.response
    assert final_state.grounding == "grounded"
