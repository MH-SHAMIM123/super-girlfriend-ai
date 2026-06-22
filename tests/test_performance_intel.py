"""Performance and intelligence upgrades."""

from __future__ import annotations

import time
from unittest.mock import MagicMock

from girlfriend.ai_models.model_router import ModelRouter
from girlfriend.services.orchestration_service import _build_memory_context


def test_model_router_caches_local_status() -> None:
    router = ModelRouter()
    calls: list[int] = []

    def _fake_health() -> dict:
        calls.append(1)
        return {"ok": False, "reachable": False, "model_available": False}

    router.local.health_check = _fake_health  # type: ignore[method-assign]
    assert router._local_ready() is False
    assert router._local_ready() is False
    assert len(calls) == 1


def test_build_memory_context_includes_facts(tmp_path, monkeypatch) -> None:
    from girlfriend.core.memory_system import MemorySystem

    monkeypatch.setenv("GIRLFRIEND_DATA_DIR", str(tmp_path))
    mem = MemorySystem()
    mem.upsert_fact("hobby", "coding", confidence=90)
    facts, enriched = _build_memory_context(mem, "hello")
    assert "hobby" in facts
    assert "hello" in enriched


def test_health_checker_lightweight_skips_deep_llm(monkeypatch) -> None:
    from girlfriend.core.health_checker import HealthChecker

    checker = HealthChecker()
    router = MagicMock()
    router.probe_providers.return_value = {
        "local": {"ok": False},
        "gemini": {"ok": False, "configured": True},
    }
    checker.attach_router(router)
    report = checker.run_lightweight_checks()
    router.probe_providers.assert_called_once_with(deep=False)
    assert "llm_providers" in report
