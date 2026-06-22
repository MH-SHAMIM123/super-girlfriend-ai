"""Tests for Chroma-backed semantic memory (VectorMemory)."""

from __future__ import annotations

import importlib.util
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from girlfriend.core.memory_system import MemorySystem
from girlfriend.core.vector_memory import RecallHit, VectorMemory, format_recall_hits
from girlfriend.services.orchestration_service import _build_memory_context


def test_format_recall_hits_dedupes() -> None:
    hits = [
        RecallHit(text="favorite_food: biryani", source="fact", score=0.9, metadata={}),
        RecallHit(text="favorite_food: biryani", source="fact", score=0.8, metadata={}),
    ]
    block = format_recall_hits(hits)
    assert block.count("biryani") == 1


def test_vector_memory_disabled_without_chromadb() -> None:
    with patch.dict("sys.modules", {"chromadb": None}):
        with tempfile.TemporaryDirectory() as tmp:
            vm = VectorMemory(persist_dir=Path(tmp) / "vectors")
            assert not vm.enabled
            assert vm.search("hello") == []
            vm.index_turn("hi", "hey")
            assert vm.healthcheck()["enabled"] is False


def test_build_memory_context_includes_recall_block() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        mem = MemorySystem(db_path=Path(tmp) / "mem.db")
        mem.initialize()
        mock_vector = MagicMock()
        mock_vector.enabled = True
        mock_vector.search.return_value = [
            RecallHit(
                text="User: I love pizza\nAssistant: Me too!",
                source="turn",
                score=0.95,
                metadata={},
            )
        ]
        facts_block, _, _fact_lines = _build_memory_context(mem, "what food do I like?", mock_vector)
        assert "semantic recall" in facts_block.lower()
        mock_vector.search.assert_called_once()
        mem._engine.dispose()


@pytest.mark.skipif(
    importlib.util.find_spec("chromadb") is None,
    reason="chromadb not installed",
)
def test_vector_memory_index_and_search() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        vm = VectorMemory(persist_dir=Path(tmp) / "vectors")
        if not vm.enabled:
            pytest.skip("VectorMemory could not initialize (missing deps or model)")
        vm.index_turn("My favorite color is blue", "Blue looks great on you!")
        vm.index_fact("favorite_color", "blue", confidence=90)
        hits = vm.search("what is my favorite color", limit=5)
        assert hits
        texts = " ".join(h.text.lower() for h in hits)
        assert "blue" in texts or "color" in texts
        report = vm.healthcheck()
        assert report["ok"] is True
        assert report["counts"]["aura_turns"] >= 1


@pytest.mark.skipif(
    importlib.util.find_spec("chromadb") is None,
    reason="chromadb not installed",
)
def test_vector_memory_backfill() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        mem = MemorySystem(db_path=Path(tmp) / "mem.db")
        mem.initialize()
        mem.add_conversation("hello", "hi there")
        mem.upsert_fact("pet_name", "Luna", confidence=80)
        vm = VectorMemory(persist_dir=Path(tmp) / "vectors")
        if not vm.enabled:
            mem._engine.dispose()
            pytest.skip("VectorMemory could not initialize")
        count = vm.backfill(mem)
        assert count >= 2
        assert vm.healthcheck()["counts"]["aura_facts"] >= 1
        mem._engine.dispose()
