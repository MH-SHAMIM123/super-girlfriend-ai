# Super Girlfriend

**Super Girlfriend** is a production-oriented, multimodal AI desktop companion for **Windows**, **Linux**, and **containerized** environments. The codebase is structured as a **layered, event-driven application**: typed orchestration, SQLAlchemy persistence, a thread-safe **event bus**, and strict **environment-based configuration**—while preserving a polished PyQt6 experience, wake-word voice control, and multi-provider LLM routing (Ollama, Gemini, OpenAI, Claude).

For a **chronological record** of major refactors (Phases A–D), see **[`PROJECT_EVOLUTION_LOG.md`](PROJECT_EVOLUTION_LOG.md)**. For **runtime services and env vars**, see **[`SYSTEM_SUMMARY.md`](SYSTEM_SUMMARY.md)**.

---

## System overview

The application separates **presentation**, **orchestration**, **persistence**, and **observability**. User input enters through the UI or the voice pipeline; a single **`OrchestrationService`** turn executes deterministic steps before optional cloud inference; outcomes are published to subscribers via an **`EventBus`** without tying core logic to Qt.

### Architecture (text diagram)

```
┌────────────────────────────────────────────────────────────────────────────┐
│  Presentation layer (PyQt6)                                               │
│  MainWindow · GirlfriendAnimationWidget · chat · waveform · task runner    │
│       │ uses EventBus + Qt signals (_EventUiBridge) for thread-safe UI      │
└───────┼────────────────────────────────────────────────────────────────────┘
        │  OrchestrationRequest (Pydantic)                                    │
        ▼                                                                     │
┌────────────────────────────────────────────────────────────────────────────┐
│  Application host: AIOrchestrator                                         │
│  VoiceEngine · PluginManager · injects speak / emotion / optional EventBus  │
└───────┬────────────────────────────────────────────────────────────────────┘
        │
        ▼
┌────────────────────────────────────────────────────────────────────────────┐
│  Service layer: OrchestrationService (transport-agnostic)                   │
│  SelfLearner → PluginManager → CommandCenter → ModelRouter                    │
│  RLock-serialized process(); optional ProcessRateLimiter                    │
│  publishes: MessageReceived, AssistantResponseGenerated, CommandExecuted,   │
│             EmotionChanged, (SystemHealthAlert reserved)                    │
└───────┬────────────────────────────────────────────────────────────────────┘
        │
        ▼
┌────────────────────────────────────────────────────────────────────────────┐
│  Persistence: MemorySystem (SQLAlchemy ORM façade)                          │
│  Default SQLite under runtime data dir; optional SGF_DATABASE_URL           │
│  JSON sidecars (profile, history, settings) for tooling and legacy readers  │
└────────────────────────────────────────────────────────────────────────────┘
```

**Threading:** Long-running and blocking work is kept off the GUI thread where practical; the event bus may invoke subscribers from worker contexts—**UI-facing subscribers must marshal to the Qt main thread** (as implemented in `MainWindow` via `_EventUiBridge`).

---

## Core modules

### Event bus

- **Location:** `girlfriend/services/event_bus.py`, event types in `girlfriend/services/events.py`.
- **Role:** Decoupled **publish/subscribe** bus for domain events (`MessageReceived`, `AssistantResponseGenerated`, `CommandExecuted`, `EmotionChanged`, `SystemHealthAlert`).
- **Behavior:** Thread-safe delivery; subscriber exceptions are logged and do not cancel other subscribers.

### Service layer

- **Location:** `girlfriend/services/orchestration_service.py`.
- **Role:** **Single entry point** `process(OrchestrationRequest) -> OrchestrationResponse` for one conversational turn: reinforcement feedback, plugins, natural-language commands, then LLM routing with persistence and speech side effects behind injected callables.
- **Contracts:** Pydantic models define a stable boundary for future HTTP APIs, workers, or automation without importing PyQt.

### ORM (persistence)

- **Location:** `girlfriend/core/database.py`, `girlfriend/core/models.py`, `girlfriend/core/memory_system.py`.
- **Role:** **SQLAlchemy** engine and `scoped_session` for multi-threaded desktop use; **`MemorySystem`** exposes the same repository-style API used across commands and plugins.
- **Deployment:** Default database file lives under the configured data directory (`girlfriend/data` in dev, or `SGF_DATA_DIR` / frozen-install paths). Optional **`SGF_DATABASE_URL`** allows a full SQLAlchemy URL for advanced deployments.

### Security configuration

- **Location:** `girlfriend/core/security.py` — **`SecurityManager`** (environment-only secrets and URLs) and **`ProcessRateLimiter`** (orchestration rate limits via `SGF_ORCH_RATE_MAX` / `SGF_ORCH_RATE_WINDOW_SEC`).

---

## Key features

| Capability | Description |
|------------|-------------|
| **Vision (webcam + Gemini)** | Capture path flows through OpenCV (`girlfriend/commands/system_commands.py`); when **Gemini** is configured, scene understanding uses **`GeminiBridge.describe_scene_from_image`** (vision model overridable via `GEMINI_VISION_MODEL`). |
| **WhatsApp automation** | Browser-based flows via **`pywhatkit`** (`girlfriend/commands/social_media.py`): multi-turn “send to …” drafting, optional saved contacts, and honest limits (no unofficial scraping of WhatsApp Web). |
| **GIF animation (avatar)** | **`GirlfriendAnimationWidget`** (`girlfriend/ui/girlfriend_animation.py`) prefers **`idle.gif`** / **`talking.gif`** via **`QMovie`**, with PNG sprite fallbacks for emotion and lip-sync. |
| **Scalability & extensibility** | **Service + DTO** boundary, **event bus** for observers, **ORM** for data growth, **optional rate limiting**, **Docker** with durable data volume, and **plugin entrypoints**—supporting additional UIs, analytics, or headless workers without rewriting the core pipeline. |

Additional capabilities (wake-word voice, multi-provider routing, self-learning tone hints, smart-home webhooks, system/media commands) remain first-class; see command modules under `girlfriend/commands/`.

---

## Quick start

### Prerequisites

- **Python 3.10+** (3.12 recommended for Docker and CI parity)
- Microphone and speakers for full voice mode
- Optional: **[Ollama](https://ollama.com/)** for local LLM routing

### Windows

1. Clone the repository; open a terminal at the repo root.
2. Run **`setup.bat`** (creates `.venv`, installs `requirements.txt`, prepares data paths).
3. Copy **`.env.example`** → **`.env`** and set any provider keys you need.
4. Launch with **`run.bat`** or `python -m girlfriend` (with the venv activated).

### Linux / macOS

```bash
chmod +x setup.sh run.sh
./setup.sh
cp .env.example .env
./run.sh
```

### Verification

```bash
python verify.py
```

---

## Build and deployment

### Windows manual production build (`deploy_windows.cmd`)

From **Explorer** (double-click) or **CMD** at the repository root (the script `cd`s to its own folder):

1. Upgrades **pip** and installs **`requirements.txt`** (with an extended timeout for large wheels).
2. Runs **`verify.py`**.
3. Runs **`build_exe.py`** (PyInstaller; high CPU/RAM—close heavy apps first).

**Output:** `dist\SuperGirlfriend\SuperGirlfriend.exe` (onedir layout).  
Set **`SGF_PYI_CLEAN=0`** before running the script to skip PyInstaller `--clean` for faster iterative rebuilds.

Equivalent manual steps:

```bat
py -3 -m pip install -r requirements.txt
py -3 verify.py
py -3 build_exe.py
```

Frozen installs write user data under **`runtime_data_dir()`** / **`SGF_DATA_DIR`**, not inside the read-only bundle. See **`FINAL_BUILD_INSTRUCTIONS.txt`** and **`build_instructions.txt`** for hidden-import and platform notes.

### Docker

```bash
cp .env.example .env
docker compose up --build
```

- **Stateful data:** named volume **`supergirlfriend_data`** → **`/app/girlfriend/data`** (SQLite, JSON mirrors, logs, vectors).
- **Secrets file:** Compose bind-mounts **`./.env`** to **`/app/.env`** (create `.env` before first `up` so the mount exists).
- **Host Ollama:** set **`OLLAMA_BASE_URL=http://host.docker.internal:11434`** in `.env`; Compose adds **`extra_hosts`** for Linux Docker 20.10+.

Image details: **`Dockerfile`** (Python 3.12, Qt runtime libs, **`xvfb-run`** for headless Qt), **`SGF_DATA_DIR`** defaulted for in-container paths.

---

## Extensibility (plugins without breaking the core)

Plugins are **optional message handlers** registered on **`PluginManager`** (`girlfriend/plugins/plugin_manager.py`). They run **after** self-learning feedback and **before** the command center and LLM, and return **`None`** if they do not own the utterance.

**How to add a plugin safely**

1. Implement a function **`(ctx: PluginContext, text: str) -> Optional[Tuple[str, str]]`** returning **`(reply, emotion)`** or **`None`**.
2. Expose a module-level **`register(manager: PluginManager) -> None`** that calls **`manager.register_message_handler(priority, handler)`** (lower **priority** numbers run first).
3. Load with **`PluginManager.load_entrypoint("your.package.module")`** from composition root (e.g. alongside **`load_builtin_examples()`** in `MainWindow`), or register handlers in tests without touching core orchestration code.

**Rules of thumb**

- Do **not** import PyQt from plugin logic if the handler may run off the UI thread; use **`ctx.speak`** and **`ctx.memory`** only as provided.
- Swallow or log your own failures; the manager already catches exceptions per handler.
- Prefer **narrow triggers** so you do not starve **`CommandCenter`** or the LLM path.

Built-in examples: **`girlfriend.plugins.examples.weather_plugin`**, **`girlfriend.plugins.examples.news_plugin`**.

---

## Environment variables

Secrets and integration endpoints are read from the **process environment** (and optionally **`.env`** via `python-dotenv` in `girlfriend.main` / router bootstrap). See **`.env.example`** and **`SYSTEM_SUMMARY.md`** for the full list.

| Variable | Purpose |
|----------|---------|
| `GEMINI_API_KEY`, `GEMINI_MODEL`, `GEMINI_VISION_MODEL` | Google Generative AI + optional vision override |
| `OPENAI_API_KEY`, `OPENAI_MODEL`, `OPENAI_ORG_ID` | OpenAI |
| `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL` | Anthropic Claude |
| `OLLAMA_BASE_URL`, `OLLAMA_MODEL` | Local Ollama |
| `HUGGINGFACE_API_TOKEN` | Reserved for HF tooling / fallbacks |
| `SMART_HOME_WEBHOOK_URL` | JSON POST for home automation scenes |
| `DEFAULT_USER_NAME` | First-run profile seed |
| `SGF_DATA_DIR` | Writable data root (DB, JSON, logs) |
| `SGF_DATABASE_URL` | Optional full SQLAlchemy database URL |
| `SGF_ORCH_RATE_MAX`, `SGF_ORCH_RATE_WINDOW_SEC` | Orchestration rate limit (0 = disabled) |
| `SGF_DEBUG` | Verbose logging when set to `1` / `true` |

---

## Voice and commands (reference)

Wake phrases include **“Super Girlfriend”**, **“Hey Girlfriend”**, and variants (see `WakeWordDetector`). After wake, speak naturally; **`CommandCenter`** dispatches to modules under `girlfriend/commands/` (profile, girlfriend mode, custom learner, system, apps, web, files, media, smart home, social).

**Examples:** profile updates (“My name is …”), custom phrases (“Learn: when I say … you do …”), system (“Take a screenshot”), web (“Weather in …”), smart home (“Turn on the lights”), social (“Send WhatsApp to …”).  
For a fuller utterance table, refer to the previous internal runbooks or expand this README in your fork as needed.

---

## Security and safety

- **Custom command actions** are constrained to approved prefixes (`say:`, `open:`, `launch:`, `notify:`).
- **Webhooks** must target infrastructure **you** control; never commit live secrets.
- **Docker:** do not expose the container broadly without a threat model; the stack targets trusted desktops and private networks.
- **Secrets:** use **`SecurityManager`** / environment variables only—no API keys in source.

---

## Troubleshooting

| Symptom | Check |
|---------|--------|
| PyQt6 import errors | `pip install -r requirements.txt` inside the project venv |
| No microphone | OS privacy settings; `python verify.py` |
| Ollama never selected | `ollama serve` running; model pulled; `OLLAMA_BASE_URL` reachable |
| Empty cloud replies | Keys, quotas, model availability in provider dashboards |
| Docker healthcheck / data | Volume mounted; `/app/girlfriend/data` exists; `.env` present if using bind mount |
| WhatsApp send fails | `pywhatkit` installed; browser automation permissions |

---

## Repository layout

| Path | Role |
|------|------|
| `girlfriend/services/` | Orchestration service, event bus, domain events |
| `girlfriend/core/` | Host orchestrator, voice, memory, DB, security, health, learning |
| `girlfriend/ai_models/` | Provider bridges, router, fallback handler |
| `girlfriend/commands/` | Natural-language command handlers |
| `girlfriend/ui/` | PyQt6 shell, avatar, styles |
| `girlfriend/plugins/` | Plugin manager and examples |
| `girlfriend/utils/` | Config, logging, helpers, background tasks |
| `girlfriend/data/` | Runtime DB and JSON (gitignored where appropriate) |

---

## License and ownership

Copyright © Code Synapse Technology LTD. All rights reserved unless otherwise stated in a separate **`LICENSE`** file provided by your organization.

---

**Super Girlfriend** is built for **daily use** with explicit persistence, observable events, and a UI that stays responsive while she listens, reasons, and remembers.
