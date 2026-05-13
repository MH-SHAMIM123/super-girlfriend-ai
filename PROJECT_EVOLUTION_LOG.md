# Super Girlfriend — Project Evolution Log

This document records the architectural evolution from a monolithic desktop assistant to a layered, event-driven, deployment-aware platform. Phases are cumulative: each phase builds on the previous.

---

## Phase A — Service layer and typed orchestration

**Objective:** Separate conversation logic from the PyQt host and establish a stable, testable API for one “turn” of interaction.

**What changed**

- Introduced **`OrchestrationService`** (`girlfriend/services/orchestration_service.py`) as the single pipeline for a user utterance: self-learner feedback → **plugins** → **commands** → **LLM** routing, with persistence and TTS side effects encapsulated behind injected callables.
- Adopted **Pydantic** models **`OrchestrationRequest`** / **`OrchestrationResponse`** for request/response contracts suitable for future HTTP or worker transports.
- Refactored **`AIOrchestrator`** (`girlfriend/core/ai_orchestrator.py`) into a thin host: owns **`VoiceEngine`**, **`ModelRouter`**, **`MemorySystem`**, **`CommandCenter`**, **`SelfLearner`**, and delegates typed turns to **`OrchestrationService.process(...)`**.
- **`MainWindow`** and worker paths were aligned to call the service for the chat pipeline while preserving voice dispatch via **`handle_text`** / **`_voice_dispatch`** where appropriate.

**Outcome**

- Clear boundary between **transport** (UI, voice threads) and **domain orchestration** (service).
- Reduced risk of UI-thread blocking by keeping orchestration logic free of PyQt imports in the service module.

---

## Phase B — ORM migration (SQLAlchemy)

**Objective:** Replace ad hoc SQLite access with a maintainable persistence layer that scales to richer schemas and optional non-SQLite backends.

**What changed**

- Centralized engine and session lifecycle in **`girlfriend/core/database.py`**: SQLAlchemy **`Engine`**, **`scoped_session`** factory, and **`init_db`** / **`Base`** for declarative models.
- Defined ORM models in **`girlfriend/core/models.py`** (e.g. user profile, conversations, facts, preferences, custom commands) mapped to normalized table names.
- Refactored **`MemorySystem`** into a **repository-style façade** over the ORM while preserving the existing public method names used by commands, plugins, and health checks.
- Startup and health checks were updated to treat **`SQLAlchemyError`** (rather than raw **`sqlite3`**) as the persistence failure mode.
- **`requirements.txt`** gained a pinned **`SQLAlchemy`** dependency range.

**Outcome**

- Single source of truth for schema and queries; easier migrations and auditing.
- Thread-safe session usage aligned with desktop + background listener concurrency.

---

## Phase C — Event bus and decoupled observers

**Objective:** Enable extensible, side-effect-free observation of the conversation lifecycle without coupling the core pipeline to the Qt widget graph.

**What changed**

- Defined immutable domain events in **`girlfriend/services/events.py`**: e.g. **`MessageReceived`**, **`AssistantResponseGenerated`**, **`CommandExecuted`**, **`EmotionChanged`**, **`SystemHealthAlert`**.
- Implemented a thread-safe **`EventBus`** (`girlfriend/services/event_bus.py`) with **`subscribe`** / **`publish`**, per-subscriber isolation (failures logged, other subscribers continue).
- **`OrchestrationService`** optionally accepts an **`EventBus`**, publishing events at meaningful points in the turn (including emotion and outcome metadata).
- **`MainWindow`** constructs the bus, passes it into **`AIOrchestrator`**, and uses a small **`_EventUiBridge`** (Qt signals) so UI updates for assistant text and emotion remain on the **GUI thread**.

**Outcome**

- **Observer pattern** at the application core: logging, analytics, secondary UIs, or future services can subscribe without modifying orchestration code.
- Clear threading contract: bus callbacks may run off the UI thread; bridge marshals to Qt where needed.

---

## Phase D — Security, rate limiting, and deployment polish

**Objective:** Harden configuration and abuse resistance for production and containerized runs; document the system for operators and integrators.

**What changed**

- Added **`SecurityManager`** and **`ProcessRateLimiter`** in **`girlfriend/core/security.py`**: secrets and URLs read **only** from environment variables (with **`SecurityManager`** used consistently across bridges and integrations where applicable).
- Optional **`SGF_DATABASE_URL`** (full SQLAlchemy URL) and **`create_engine_from_database_url`** in **`database.py`**; **`MemorySystem`** respects explicit test **`db_path`**, else env URL, else default SQLite under the data directory.
- **`OrchestrationService.process`** integrates a configurable **rate limiter** (**`SGF_ORCH_RATE_MAX`**, **`SGF_ORCH_RATE_WINDOW_SEC`**) for future API-style exposure.
- **Docker** / **Compose** aligned with **`SGF_DATA_DIR`**, named volume for **`girlfriend/data`**, optional **`.env`** bind mount at **`/app/.env`**, and health check imports that validate core modules plus data directory presence.
- **`SYSTEM_SUMMARY.md`**, **`verify.py`** extensions (including security smoke checks), and **`build_exe.py`** hidden imports updated for new modules.

**Outcome**

- **Enterprise-oriented** defaults: no secrets in source; explicit data paths; optional rate limits; reproducible containers and frozen builds.

---

## Current integration snapshot

| Layer | Primary components |
|-------|---------------------|
| Presentation | PyQt6 **`MainWindow`**, avatar animation, chat UI, background task runner |
| Application host | **`AIOrchestrator`**, **`VoiceEngine`**, **`PluginManager`** |
| Services | **`OrchestrationService`**, **`EventBus`**, Pydantic DTOs |
| Domain / persistence | **`MemorySystem`**, SQLAlchemy **`models`**, JSON sidecars |
| Integrations | **`ModelRouter`**, provider bridges, commands (`CommandCenter`) |
| Cross-cutting | **`SecurityManager`**, rate limiting, logging, health checks |

---

## Maintenance notes

- **Backward compatibility:** Voice and legacy **`handle_text`** paths remain supported while the UI prefers the service + bus pattern.
- **Operational truth:** **`SYSTEM_SUMMARY.md`** lists active services, event types, and environment variables for day-two operations.
- **Verification:** Run **`python verify.py`** after dependency or schema changes.

---

*Copyright © Code Synapse Technology LTD. Internal architecture log for engineering onboarding.*
