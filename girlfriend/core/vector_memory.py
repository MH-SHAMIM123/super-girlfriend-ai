"""
Semantic memory via ChromaDB + multilingual sentence-transformers.

Indexes conversation turns, user facts, and Q&A corpus entries for RAG recall.
Gracefully degrades when chromadb or sentence-transformers is unavailable.
"""

from __future__ import annotations

import hashlib
import logging
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from girlfriend.core.memory_system import MemorySystem

logger = logging.getLogger(__name__)

_EMBED_MODEL = "paraphrase-multilingual-MiniLM-L12-v2"
_COLL_TURNS = "aura_turns"
_COLL_FACTS = "aura_facts"
_COLL_CORPUS = "aura_corpus"


@dataclass(frozen=True)
class RecallHit:
    """One semantic recall result."""

    text: str
    source: str  # turn | fact | corpus
    score: float
    metadata: dict[str, Any]


def _stable_id(prefix: str, *parts: str) -> str:
    raw = "|".join((prefix, *parts))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def format_recall_hits(hits: list[RecallHit], *, existing_fact_keys: set[str] | None = None) -> str:
    """Format recall hits for injection into the system prompt."""
    if not hits:
        return ""
    seen: set[str] = set()
    lines: list[str] = []
    skip_keys = existing_fact_keys or set()
    for hit in hits:
        key = hit.text.strip().lower()
        if key in seen:
            continue
        if hit.source == "fact":
            fact_key = str(hit.metadata.get("fact_key", ""))
            if fact_key and fact_key in skip_keys:
                continue
        seen.add(key)
        lines.append(f"- [{hit.source}] {hit.text}")
    if not lines:
        return ""
    return "Relevant memories (semantic recall):\n" + "\n".join(lines)


class VectorMemory:
    """Chroma-backed semantic store for AURA perfect recall."""

    def __init__(self, persist_dir: Path | None = None) -> None:
        from girlfriend.utils.helpers import runtime_data_dir

        self._persist_dir = persist_dir or (runtime_data_dir() / "vectors")
        self._persist_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._enabled = False
        self._client: Any = None
        self._embed_fn: Any = None
        self._collections: dict[str, Any] = {}
        self._init_error: Optional[str] = None
        self._try_init()

    @property
    def enabled(self) -> bool:
        return self._enabled

    def _try_init(self) -> None:
        try:
            import chromadb
            from chromadb.utils import embedding_functions
        except ImportError as exc:
            self._init_error = f"chromadb not installed: {exc}"
            logger.info("VectorMemory disabled: %s", self._init_error)
            return
        try:
            self._embed_fn = embedding_functions.SentenceTransformerEmbeddingFunction(
                model_name=_EMBED_MODEL,
            )
        except Exception as exc:  # noqa: BLE001
            self._init_error = f"embedding model unavailable: {exc}"
            logger.info("VectorMemory disabled: %s", self._init_error)
            return
        try:
            self._client = chromadb.PersistentClient(path=str(self._persist_dir))
            for name in (_COLL_TURNS, _COLL_FACTS, _COLL_CORPUS):
                self._collections[name] = self._client.get_or_create_collection(
                    name=name,
                    embedding_function=self._embed_fn,
                    metadata={"hnsw:space": "cosine"},
                )
            self._enabled = True
            logger.info("VectorMemory ready at %s", self._persist_dir)
        except Exception as exc:  # noqa: BLE001
            self._init_error = str(exc)
            logger.warning("VectorMemory init failed: %s", exc)

    def _coll(self, name: str) -> Any:
        if not self._enabled:
            return None
        return self._collections.get(name)

    def search(self, query: str, *, limit: int = 5) -> list[RecallHit]:
        cleaned = (query or "").strip()
        if not self._enabled or not cleaned:
            return []
        per_coll = max(2, limit)
        hits: list[RecallHit] = []
        with self._lock:
            for coll_name, source in (
                (_COLL_TURNS, "turn"),
                (_COLL_FACTS, "fact"),
                (_COLL_CORPUS, "corpus"),
            ):
                coll = self._coll(coll_name)
                if coll is None:
                    continue
                try:
                    count = coll.count()
                    if count == 0:
                        continue
                    result = coll.query(
                        query_texts=[cleaned],
                        n_results=min(per_coll, count),
                    )
                except Exception as exc:  # noqa: BLE001
                    logger.debug("VectorMemory search %s failed: %s", coll_name, exc)
                    continue
                docs = (result.get("documents") or [[]])[0]
                metas = (result.get("metadatas") or [[]])[0]
                dists = (result.get("distances") or [[]])[0]
                for doc, meta, dist in zip(docs, metas, dists):
                    if not doc:
                        continue
                    score = 1.0 - float(dist) if dist is not None else 0.0
                    hits.append(
                        RecallHit(
                            text=str(doc),
                            source=source,
                            score=score,
                            metadata=dict(meta or {}),
                        )
                    )
        hits.sort(key=lambda h: h.score, reverse=True)
        return hits[:limit]

    def index_turn(
        self,
        user: str,
        assistant: str,
        *,
        conv_id: int | None = None,
        emotion: str | None = None,
        ts: str | None = None,
    ) -> None:
        user_c = (user or "").strip()
        assistant_c = (assistant or "").strip()
        if not self._enabled or not user_c or not assistant_c:
            return
        doc = f"User: {user_c}\nAssistant: {assistant_c}"
        doc_id = _stable_id("turn", str(conv_id or ""), user_c[:80], assistant_c[:80])
        meta: dict[str, Any] = {"type": "turn"}
        if conv_id is not None:
            meta["conv_id"] = int(conv_id)
        if emotion:
            meta["emotion"] = emotion
        if ts:
            meta["ts"] = ts
        self._upsert(_COLL_TURNS, doc_id, doc, meta)

    def index_fact(self, key: str, value: str, confidence: int = 80) -> None:
        k = (key or "").strip()
        v = (value or "").strip()
        if not self._enabled or not k or not v:
            return
        doc = f"{k}: {v}"
        doc_id = _stable_id("fact", k)
        self._upsert(
            _COLL_FACTS,
            doc_id,
            doc,
            {"type": "fact", "fact_key": k, "confidence": int(confidence)},
        )

    def index_corpus_entry(
        self,
        pattern: str,
        answer: str,
        *,
        category: str = "general",
        lang: str = "bn",
    ) -> None:
        pat = (pattern or "").strip()
        ans = (answer or "").strip()
        if not self._enabled or not pat or not ans:
            return
        doc = f"{pat} → {ans}"
        doc_id = _stable_id("corpus", pat, category)
        self._upsert(
            _COLL_CORPUS,
            doc_id,
            doc,
            {"type": "corpus", "category": category, "lang": lang},
        )

    def _upsert(self, coll_name: str, doc_id: str, document: str, metadata: dict[str, Any]) -> None:
        coll = self._coll(coll_name)
        if coll is None:
            return
        with self._lock:
            try:
                coll.upsert(ids=[doc_id], documents=[document], metadatas=[metadata])
            except Exception as exc:  # noqa: BLE001
                logger.debug("VectorMemory upsert %s failed: %s", coll_name, exc)

    def delete_turns_by_conv_ids(self, conv_ids: list[int]) -> int:
        """Remove indexed turns whose conv_id is in the given list."""
        if not self._enabled or not conv_ids:
            return 0
        coll = self._coll(_COLL_TURNS)
        if coll is None:
            return 0
        target = {int(x) for x in conv_ids}
        removed = 0
        with self._lock:
            try:
                batch = coll.get(include=["metadatas"])
                ids = batch.get("ids") or []
                metas = batch.get("metadatas") or []
                to_delete = [
                    doc_id
                    for doc_id, meta in zip(ids, metas)
                    if meta and int(meta.get("conv_id", -1)) in target
                ]
                if to_delete:
                    coll.delete(ids=to_delete)
                    removed = len(to_delete)
            except Exception as exc:  # noqa: BLE001
                logger.debug("VectorMemory delete turns failed: %s", exc)
        return removed

    def backfill(self, memory: MemorySystem) -> int:
        """Index existing SQL turns, facts, and Q&A corpus (idempotent)."""
        if not self._enabled:
            return 0
        indexed = 0
        turns_coll = self._coll(_COLL_TURNS)
        facts_coll = self._coll(_COLL_FACTS)
        corpus_coll = self._coll(_COLL_CORPUS)
        if turns_coll is None or facts_coll is None or corpus_coll is None:
            return 0

        with self._lock:
            try:
                if turns_coll.count() == 0:
                    for i, turn in enumerate(memory.recent_conversations(limit=500)):
                        user = turn.get("user_message") or ""
                        ai = turn.get("ai_response") or ""
                        if user and ai:
                            self.index_turn(
                                user,
                                ai,
                                conv_id=i,
                                emotion=turn.get("emotion"),
                                ts=str(turn.get("timestamp") or ""),
                            )
                            indexed += 1

                if facts_coll.count() == 0:
                    for fact in memory.list_facts(limit=200):
                        self.index_fact(
                            str(fact.get("key", "")),
                            str(fact.get("value", "")),
                            confidence=int(fact.get("confidence", 80)),
                        )
                        indexed += 1

                if corpus_coll.count() == 0:
                    from girlfriend.ai_models.qa_corpus import all_entries

                    for entry in all_entries():
                        answer = entry.bn or entry.en
                        for pat in entry.patterns[:3]:
                            self.index_corpus_entry(pat, answer, category=entry.category)
                            indexed += 1
            except Exception as exc:  # noqa: BLE001
                logger.warning("VectorMemory backfill partial failure: %s", exc)
        logger.info("VectorMemory backfill indexed %d items", indexed)
        return indexed

    def healthcheck(self) -> dict[str, Any]:
        if not self._enabled:
            return {
                "ok": False,
                "enabled": False,
                "error": self._init_error or "disabled",
                "path": str(self._persist_dir),
            }
        counts: dict[str, int] = {}
        with self._lock:
            for name in (_COLL_TURNS, _COLL_FACTS, _COLL_CORPUS):
                coll = self._coll(name)
                try:
                    counts[name] = int(coll.count()) if coll else 0
                except Exception:  # noqa: BLE001
                    counts[name] = -1
        return {
            "ok": True,
            "enabled": True,
            "path": str(self._persist_dir),
            "embed_model": _EMBED_MODEL,
            "counts": counts,
        }
