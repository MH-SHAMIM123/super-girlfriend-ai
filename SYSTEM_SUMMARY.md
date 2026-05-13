# Super Girlfriend — system summary

Production-oriented desktop assistant: **PyQt6 UI**, **voice pipeline**, **SQLAlchemy persistence**, and a **service + event bus** layer for decoupled behavior.

## Active services (runtime)

| Component | Module | Role |
|-----------|--------|------|
| **OrchestrationService** | `girlfriend.services.orchestration_service` | Single entry `process(OrchestrationRequest)` — self-learner → plugins → commands → LLM; optional `EventBus` and TTS/emotion callbacks. |
| **AIOrchestrator** | `girlfriend.core.ai_orchestrator` | Desktop host: constructs `OrchestrationService`, `VoiceEngine`, `ModelRouter`, `MemorySystem`, `CommandCenter`, `SelfLearner`, optional `PluginManager` and `EventBus`. |
| **EventBus** | `girlfriend.services.event_bus` | Thread-safe pub/sub: `subscribe` / `publish`. |
| **MemorySystem** | `girlfriend.core.memory_system` | ORM façade over SQLite (default) or `SGF_DATABASE_URL`; JSON sidecars under the data directory. |
| **ModelRouter** | `girlfriend.ai_models.model_router` | Provider ordering and `FallbackHandler` integration. |
| **SecurityManager** | `girlfriend.core.security` | Env-only configuration helpers; optional `ProcessRateLimiter` wired into orchestration. |

## Event channels (dataclasses)

Defined in `girlfriend.services.events` and published from `OrchestrationService` / UI bridges:

| Event | When emitted |
|-------|----------------|
| `MessageReceived` | After a non-empty user turn enters `_process_core`. |
| `AssistantResponseGenerated` | After a completed turn (reply, emotion, source, router metadata). |
| `CommandExecuted` | After command/plugin/LLM path success or LLM failure. |
| `EmotionChanged` | When emotion updates (commands, plugins, LLM, feedback). |
| `SystemHealthAlert` | Reserved for health/diagnostic subscribers (publish where needed). |

Subscribers should catch their own errors; the bus logs subscriber failures without stopping others.

## Environment variables (secrets & paths)

All API keys and URLs are read from the **process environment** (and optionally `.env` via `python-dotenv` in `girlfriend.main` / router bootstrap). See `.env.example`.

Notable keys:

- **Cloud / integrations:** `GEMINI_API_KEY`, `OPENAI_API_KEY`, `OPENAI_ORG_ID`, `ANTHROPIC_API_KEY`, `HUGGINGFACE_API_TOKEN`, `SMART_HOME_WEBHOOK_URL`, `OLLAMA_BASE_URL`, `OLLAMA_MODEL`, model overrides (`GEMINI_MODEL`, etc.).
- **Data:** `SGF_DATA_DIR` — writable root for SQLite, JSON, logs, vectors (Docker Compose sets `/app/girlfriend/data`).
- **Database override:** `SGF_DATABASE_URL` — full SQLAlchemy URL (optional; default is SQLite under the data dir).
- **Rate limiting:** `SGF_ORCH_RATE_MAX` (default `0` = off), `SGF_ORCH_RATE_WINDOW_SEC` (default `60`).

## Docker

- **Image:** `Dockerfile` — Python 3.12, PyQt6 libs, `xvfb-run` entrypoint, `SGF_DATA_DIR=/app/girlfriend/data`.
- **Compose:** `docker-compose.yml` — named volume on `girlfriend/data`, bind-mount `./.env` → `/app/.env` (create `.env` from `.env.example` before `docker compose up`), `env_file` for variable injection, `host.docker.internal` for host Ollama.

## Manual build (Windows executable)

From the repository root (after `pip install -r requirements.txt`):

```bash
python build_exe.py
```

Output: `dist/SuperGirlfriend/` (onedir). Frozen installs write user data outside the bundle per `runtime_data_dir()` / `SGF_DATA_DIR`. See `FINAL_BUILD_INSTRUCTIONS.txt` and `build_instructions.txt` for hidden-import and DLL notes.

## Verification

```bash
python verify.py
```

Checks layout, syntax, `MemorySystem` health, optional imports (PyQt6, SQLAlchemy, pydantic, etc.), and security module import.
