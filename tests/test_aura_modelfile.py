"""Tests for Ollama aura model baked-system handling."""

from __future__ import annotations

from girlfriend.ai_models.local_llm_bridge import LocalLLMBridge, _memory_only_system


def test_memory_only_system_extracts_facts_block() -> None:
    full = (
        "You are AURA.\n\n"
        "Known facts about Shamim:\n- pet: Luna\n\n"
        "Relevant memories (semantic recall):\n- [turn] User: hi"
    )
    slim = _memory_only_system(full)
    assert "Known facts" in slim
    assert "You are AURA" not in slim


def test_aura_model_uses_baked_system() -> None:
    bridge = LocalLLMBridge(model="aura")
    assert bridge.uses_baked_system() is True


def test_llama_model_not_baked_by_default() -> None:
    bridge = LocalLLMBridge(model="llama3.2")
    assert bridge.uses_baked_system() is False
