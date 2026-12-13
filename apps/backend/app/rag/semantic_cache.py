"""Semantic query cache backed by in-memory cosine similarity and Neon pgvector.

Cache entries are scoped by ``document_id`` and ``corpus_fingerprint``, so any
uploaded or deleted document automatically invalidates prior entries.
"""

from __future__ import annotations

import hashlib
import json
import logging
import time
from collections import OrderedDict
from uuid import UUID

import asyncpg
import numpy as np
from pydantic import BaseModel, Field

from app.agent.state import Citation, Grounding
from app.config import settings
from app.db.neon import NeonDatabase, neon_db
from app.rag.embeddings import EmbeddingService, default_embedding_service

logger = logging.getLogger("nexusagent.rag.semantic_cache")

MAX_MEMORY_CACHE_ENTRIES = 128


class SemanticCacheEntry(BaseModel):
    query_text: str
    response: str
    model: str
    citations: list[Citation] = Field(default_factory=list)
    grounding: Grounding = "grounded"
    grounding_feedback: str | None = None


class _MemoryRecord:
    __slots__ = ("corpus_fingerprint", "created_at", "document_id", "embedding", "entry")

    def __init__(
        self,
        *,
        corpus_fingerprint: str,
        document_id: str | None,
        embedding: np.ndarray,
        entry: SemanticCacheEntry,
        created_at: float,
    ) -> None:
        self.corpus_fingerprint = corpus_fingerprint
        self.document_id = document_id
        self.embedding = embedding
        self.entry = entry
        self.created_at = created_at


def _normalize_vector(vec: list[float]) -> np.ndarray | None:
    arr = np.asarray(vec, dtype=np.float32)
    norm = float(np.linalg.norm(arr))
    if norm <= 0.0:
        return None
    return arr / norm


class SemanticCache:
    """Two-tier (process LRU + Neon pgvector) semantic cache for standalone benchmark answers."""

    def __init__(
        self,
        db: NeonDatabase | None = None,
        embedding_service: EmbeddingService | None = None,
        max_memory_entries: int = MAX_MEMORY_CACHE_ENTRIES,
    ) -> None:
        self.db: NeonDatabase = db or neon_db
        self.embedding_service: EmbeddingService = embedding_service or default_embedding_service
        self._max_entries: int = max_memory_entries
        self._memory: OrderedDict[str, _MemoryRecord] = OrderedDict()

    def clear_memory(self) -> None:
        self._memory.clear()

    async def corpus_fingerprint(self) -> str:
        """Return a stable fingerprint of the active document corpus; invalidates on upload/delete."""
        if not self.db or not self.db.pool:
            return "no-db"
        try:
            async with self.db.pool.acquire() as conn:
                rows = await conn.fetch(
                    "SELECT sha256_hash FROM documents ORDER BY sha256_hash ASC"
                )
            joined = "|".join(str(r["sha256_hash"]) for r in rows)
            return hashlib.sha256(joined.encode("utf-8")).hexdigest()[:16]
        except (asyncpg.PostgresError, OSError, RuntimeError, ValueError, TypeError) as exc:
            logger.debug("Could not compute DB corpus fingerprint: %s", exc)
            return "fallback"

    def _memory_lookup(
        self,
        *,
        fingerprint: str,
        doc_key: str | None,
        unit_vec: np.ndarray,
        threshold: float,
        ttl_seconds: int,
    ) -> SemanticCacheEntry | None:
        now = time.time()
        best_score = -1.0
        best_key: str | None = None
        expired: list[str] = []

        for key, rec in self._memory.items():
            if now - rec.created_at > ttl_seconds:
                expired.append(key)
                continue
            if rec.corpus_fingerprint != fingerprint or rec.document_id != doc_key:
                continue
            sim = float(np.dot(unit_vec, rec.embedding))
            if sim >= threshold and sim > best_score:
                best_score = sim
                best_key = key

        for key in expired:
            _ = self._memory.pop(key, None)

        if best_key is None:
            return None
        self._memory.move_to_end(best_key)
        return self._memory[best_key].entry

    def _memory_store(
        self,
        *,
        fingerprint: str,
        doc_key: str | None,
        unit_vec: np.ndarray,
        entry: SemanticCacheEntry,
    ) -> None:
        key = hashlib.sha256(
            f"{fingerprint}:{doc_key or ''}:{entry.query_text.strip().lower()}".encode()
        ).hexdigest()
        self._memory[key] = _MemoryRecord(
            corpus_fingerprint=fingerprint,
            document_id=doc_key,
            embedding=unit_vec,
            entry=entry,
            created_at=time.time(),
        )
        self._memory.move_to_end(key)
        while len(self._memory) > self._max_entries:
            _ = self._memory.popitem(last=False)

    async def lookup(
        self,
        query: str,
        document_id: UUID | None = None,
    ) -> SemanticCacheEntry | None:
        clean = query.strip()
        if not clean or not settings.SEMANTIC_CACHE_ENABLED:
            return None
        if not self.db or not self.db.pool or not settings.GEMINI_API_KEY:
            return None

        try:
            raw_vec = await self.embedding_service.get_embedding(clean)
        except (RuntimeError, ValueError, OSError) as exc:
            logger.debug("Semantic cache lookup skipped: embedding failed (%s)", exc)
            return None

        unit_vec = _normalize_vector(raw_vec)
        if unit_vec is None:
            return None

        fingerprint = await self.corpus_fingerprint()
        doc_key = str(document_id) if document_id else None
        threshold = settings.SEMANTIC_CACHE_SIMILARITY_THRESHOLD
        ttl = settings.SEMANTIC_CACHE_TTL_SECONDS

        mem_hit = self._memory_lookup(
            fingerprint=fingerprint,
            doc_key=doc_key,
            unit_vec=unit_vec,
            threshold=threshold,
            ttl_seconds=ttl,
        )
        if mem_hit is not None:
            return mem_hit

        return await self._db_lookup(
            fingerprint=fingerprint,
            document_id=document_id,
            unit_vec=unit_vec,
            raw_vec=raw_vec,
            threshold=threshold,
            ttl_seconds=ttl,
        )

    async def _db_lookup(
        self,
        *,
        fingerprint: str,
        document_id: UUID | None,
        unit_vec: np.ndarray,
        raw_vec: list[float],
        threshold: float,
        ttl_seconds: int,
    ) -> SemanticCacheEntry | None:
        if not self.db or not self.db.pool:
            return None
        vec_literal = "[" + ",".join(f"{x:.8f}" for x in raw_vec) + "]"
        try:
            async with self.db.pool.acquire() as conn:
                row = await conn.fetchrow(
                    """
                    SELECT query_text, response, model, citations, grounding, grounding_feedback,
                           1 - (query_embedding <=> $1::vector) AS similarity
                    FROM semantic_cache
                    WHERE corpus_fingerprint = $2
                      AND document_id IS NOT DISTINCT FROM $3
                      AND created_at >= NOW() - ($4::int * INTERVAL '1 second')
                      AND 1 - (query_embedding <=> $1::vector) >= $5
                    ORDER BY query_embedding <=> $1::vector ASC
                    LIMIT 1
                    """,
                    vec_literal,
                    fingerprint,
                    document_id,
                    ttl_seconds,
                    threshold,
                )
        except asyncpg.UndefinedTableError:
            logger.debug("semantic_cache table unavailable yet; skipping DB cache lookup")
            return None
        except (asyncpg.PostgresError, OSError, RuntimeError, ValueError, TypeError) as exc:
            logger.warning("Semantic cache DB lookup failed: %s", exc)
            return None

        if not row:
            return None

        raw_citations = row["citations"]
        if isinstance(raw_citations, str):
            raw_citations = json.loads(raw_citations)
        citations = [Citation.model_validate(c) for c in (raw_citations or [])]
        entry = SemanticCacheEntry(
            query_text=str(row["query_text"]),
            response=str(row["response"]),
            model=str(row["model"]),
            citations=citations,
            grounding=row["grounding"],
            grounding_feedback=row["grounding_feedback"],
        )
        self._memory_store(
            fingerprint=fingerprint,
            doc_key=str(document_id) if document_id else None,
            unit_vec=unit_vec,
            entry=entry,
        )
        return entry

    async def store(
        self,
        *,
        query: str,
        document_id: UUID | None,
        entry: SemanticCacheEntry,
    ) -> None:
        clean = query.strip()
        if not clean or not settings.SEMANTIC_CACHE_ENABLED:
            return
        if not self.db or not self.db.pool or not settings.GEMINI_API_KEY:
            return

        try:
            raw_vec = await self.embedding_service.get_embedding(clean)
        except (RuntimeError, ValueError, OSError) as exc:
            logger.debug("Semantic cache store skipped: embedding failed (%s)", exc)
            return

        unit_vec = _normalize_vector(raw_vec)
        if unit_vec is None:
            return

        fingerprint = await self.corpus_fingerprint()
        doc_key = str(document_id) if document_id else None
        self._memory_store(
            fingerprint=fingerprint,
            doc_key=doc_key,
            unit_vec=unit_vec,
            entry=entry,
        )

        vec_literal = "[" + ",".join(f"{x:.8f}" for x in raw_vec) + "]"
        citations_json = json.dumps([c.model_dump(mode="json") for c in entry.citations])
        try:
            async with self.db.pool.acquire() as conn:
                _ = await conn.execute(
                    """
                    INSERT INTO semantic_cache (
                        corpus_fingerprint, document_id, query_text, query_embedding,
                        response, model, citations, grounding, grounding_feedback
                    ) VALUES ($1, $2, $3, $4::vector, $5, $6, $7::jsonb, $8, $9)
                    """,
                    fingerprint,
                    document_id,
                    clean,
                    vec_literal,
                    entry.response,
                    entry.model,
                    citations_json,
                    entry.grounding,
                    entry.grounding_feedback,
                )
        except asyncpg.UndefinedTableError:
            logger.debug("semantic_cache table unavailable yet; kept entry in memory only")
        except (asyncpg.PostgresError, OSError, RuntimeError, ValueError, TypeError) as exc:
            logger.warning("Semantic cache DB store failed: %s", exc)


default_semantic_cache = SemanticCache()
