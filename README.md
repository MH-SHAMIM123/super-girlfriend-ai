# Super Girlfriend

**Super Girlfriend** is a production-grade, multimodal AI companion for Windows, Linux, and containerized environments. She combines wake-word voice control, a threaded PyQt6 interface, a multi-provider model router (Ollama, Gemini, OpenAI, Claude), durable SQLite memory, plugin hooks, and a deterministic command surface for system automation.

This repository is engineered for clarity, observability, and safe defaults: API keys are optional (offline-first paths exist), long-running work never blocks the UI thread, and persistence is explicit via `girlfriend/data/`.

---

## Features

| Area | Capability |
|------|------------|
| **Voice** | Wake phrases, background listening with acoustic ducking during TTS, `pyttsx3` on a dedicated worker thread, SpeechRecognition with Google → Whisper → Sphinx fallbacks. |
| **Chat UI** | Glass-morphism shell, animated vector avatar (blink, lip-sync, emotion sprites, particles), chat bubbles, live waveform visualization. |
| **AI routing** | Local Ollama first when healthy; Gemini; complexity-biased OpenAI; romantic/creative Claude bias; structured offline copy if all providers fail. |
| **Memory** | SQLite schema for profile, conversations, facts, preferences, and custom commands; JSON mirrors for tooling; short-term trim (50 turns). |
| **Commands** | Natural-language system, app, web, file, media, social, smart-home (HTTP webhook), and girlfriend-mode emotional responses. |
| **Self-learning** | Reinforcement via “good girl / bad girl” and thumbs signals; persisted `learning_state.json`; tone hints fed back into LLM system prompts. |
| **Plugins** | Priority-ordered message handlers (examples: Open-Meteo weather, BBC RSS headlines). |
| **Operations** | Rotating logs, health probes, Docker image with `xvfb-run` for headless Qt, Compose volume for durable `/app/girlfriend/data`. |

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────────────┐
│  PyQt6 MainWindow (GUI thread)                                           │
│  ├── GirlfriendAnimationWidget (SVG, timers, particles)                 │
│  ├── Chat stream + WaveformWidget                                       │
│  └── BackgroundTaskRunner (QThreadPool / signals → slots)               │
└───────────────────────────────┬─────────────────────────────────────┘
                                │ user text / voice callbacks
                                ▼
┌─────────────────────────────────────────────────────────────────────────┐
│  AIOrchestrator (serialized via RLock for voice + UI concurrency)       │
│  ├── SelfLearner (feedback short-circuit)                              │
│  ├── PluginManager (weather / news examples)                           │
│  ├── CommandCenter → commands/*                                        │
│  ├── ModelRouter → ai_models/* bridges + FallbackHandler                 │
│  └── VoiceEngine → Listener / Speaker / WakeWordDetector               │
└───────────────────────────────┬─────────────────────────────────────┘
                                │
                                ▼
┌─────────────────────────────────────────────────────────────────────────┐
│  MemorySystem (SQLite + JSON sidecars under girlfriend/data/)           │
└─────────────────────────────────────────────────────────────────────────┘
```

**Threading model:** UI submits work through `BackgroundTaskRunner`; `VoiceEngine` uses its own executor for STT callbacks; TTS runs on a single dedicated thread inside `Speaker`. Qt signals (`_TtsSignals`, `_EmotionSignals`) marshal TTS and emotion events onto the GUI thread for the avatar.

---

## Installation

### Prerequisites

- **Python 3.10+** (3.12 recommended)
- **Microphone** and speakers for voice mode
- **Optional:** [Ollama](https://ollama.com) for offline / local LLM routing

### Windows (recommended path)

1. Clone the repository and open a terminal in the project root.
2. Run **`setup.bat`** — creates `.venv`, installs `requirements.txt`, and prepares `girlfriend/data/`.
3. Copy **`.env.example`** to **`.env`** and fill in any cloud keys you plan to use.
4. Start the app with **`run.bat`** (or `python -m girlfriend` inside the activated venv).

Optional local models (host Ollama):

```bat
install_models.bat
```

### Linux / macOS

```bash
chmod +x setup.sh run.sh
./setup.sh
cp .env.example .env
./run.sh
```

### Docker

```bash
cp .env.example .env
docker compose up --build
```

- **Persistent memory:** the named volume `supergirlfriend_data` mounts at `/app/girlfriend/data` inside the container.
- **Ollama on the host:** set `OLLAMA_BASE_URL=http://host.docker.internal:11434` in `.env` (Compose already adds `extra_hosts: host.docker.internal:host-gateway` for Linux Docker 20.10+).

### Verification

```bash
python verify.py
```

---

## Voice commands (reference)

Wake phrases include **“Super Girlfriend”**, **“Hey Girlfriend”**, and variants (see `WakeWordDetector`). After the wake phrase, speak naturally; the command center matches patterns below.

### Personal profile

| Example utterance | Action |
|-------------------|--------|
| My name is … | Saves name to SQLite profile |
| What is my name? | Reads stored name |
| Remember my birthday is … | Stores birthday |
| When is my birthday? | Retrieves birthday |
| I am … years old | Stores age |
| My favorite color is … | Saves color preference |
| I love … (hobby) | Stores hobby fact (not “I love you”) |
| Tell me something about me | Recalls stored profile / facts |

### Girlfriend mode (emotional)

| Example | Response style |
|---------|----------------|
| How are you feeling? | Mood narration |
| I love you | Affectionate reply + particles |
| I missed you | Warm reassurance |
| You look beautiful today | Blush-style reply |
| Give me a hug | Comforting reply |
| Sing me a song | Short playful lyric |
| Tell me a bedtime story | Gentle micro-story |
| What do you think about me? | Positive recall |
| Are you angry at me? | Reassurance |
| Make me happy | Light humor |

### Learning custom phrases

| Example | Action |
|---------|--------|
| Learn: when I say … you do … | Stores trigger + action (`say:`, `open:`, `launch:`, `notify:`) |
| What happens when I say … | Recalls mapping |
| Forget the command … | Deletes mapping |
| Show all my custom commands | Lists triggers |
| Reset my commands | Confirms; say **reset my commands now** to clear |

### System

| Example | Action |
|---------|--------|
| Open … / Close … | Launches or terminates apps (OS-specific) |
| Take a screenshot | Saves PNG under `girlfriend/data/screenshots/` |
| Lock my computer | OS lock / suspend session |
| What time is it? | Speaks local time |
| Set a timer for … | Spoken timer via background thread |
| Remind me in … to … | Delayed reminder |
| Remind me at … to … | Clock-based reminder (parseable time) |
| Read my notifications | Windows: recent Application log excerpt via `wevtutil` (see in-app copy) |
| Volume up / down / mute | OS media / volume integration |

### Web & media

| Example | Action |
|---------|--------|
| Search Google for … | Opens browser search |
| Open YouTube / Play … on YouTube | Browser navigation |
| What’s the news today? | Headlines (RSS) |
| Weather in … | Open-Meteo (no API key) |
| What is …? | Opens search |
| Play / Pause / Next / Previous | Global media keys where supported |

### Files & smart home

| Example | Action |
|---------|--------|
| Open my downloads / documents | Opens user folders |
| Open folder … | Opens path |
| Create folder … | Creates directory |
| List files in … | Directory listing (capped) |
| Turn on/off the lights | POST JSON to `SMART_HOME_WEBHOOK_URL` or `settings.json` webhook |
| Smart home … | Sends `{ "scene": "...", "source": "super_girlfriend" }` |

### Social (browser-first)

| Example | Action |
|---------|--------|
| Send WhatsApp to … | Opens WhatsApp Web / `wa.me` when digits detected |
| Read my WhatsApp messages | Opens web client (no third-party scraping) |
| Post on Facebook: … | Opens share dialog |
| Check Facebook notifications | Opens notifications URL |

---

## How self-learning works

1. **Reinforcement phrases:** standalone utterances matching word-boundary patterns for **good girl**, **bad girl**, **thumbs up/down**, or emoji equivalents, are interpreted as feedback on the *last* assistant reply.
2. **Persistence:** counts and short notes append to `girlfriend/data/learning_state.json`; `user_facts` records a coarse `feedback_tone` (`positive` / `cautious`) for downstream prompting.
3. **Prompt shaping:** `SelfLearner.tone_hint_for_prompt()` injects a concise behavioral hint into the LLM system prompt so responses drift gently toward observed preferences—without overwriting your explicit commands or SQLite facts.

This is **not** unsupervised model fine-tuning; it is **transparent, reversible conditioning** layered on top of routed inference.

---

## Environment variables

| Variable | Purpose |
|----------|---------|
| `GEMINI_API_KEY` | Google Generative AI (Gemini) |
| `GEMINI_MODEL` | Gemini model id (default `gemini-1.5-flash`) |
| `OPENAI_API_KEY` | OpenAI API |
| `OPENAI_MODEL` | Chat model id (default `gpt-4o-mini`) |
| `OPENAI_ORG_ID` | Optional OpenAI organization |
| `ANTHROPIC_API_KEY` | Anthropic Claude |
| `ANTHROPIC_MODEL` | Claude model id |
| `OLLAMA_BASE_URL` | Ollama HTTP base (default `http://127.0.0.1:11434`) |
| `OLLAMA_MODEL` | Tag to pull / run (e.g. `llama3.2`) |
| `HUGGINGFACE_API_TOKEN` | Reserved for Hugging Face–based fallbacks / tooling |
| `SMART_HOME_WEBHOOK_URL` | JSON POST target for home automations |
| `DEFAULT_USER_NAME` | Seed display name for first-run profile (default **Shamim**) |
| `SGF_DEBUG` | Set to `1` / `true` for verbose logging |

Copy **`.env.example`** to **`.env`** and populate only what you need; the app remains usable in offline / degraded modes when keys are absent.

---

## Security & safety

- **Custom command actions** are sandboxed to prefixes `say:`, `open:`, `launch:`, and `notify:` only.
- **Webhook automations** should point to *your* trusted bridge; never commit live secrets.
- **Docker** runs the GUI under `xvfb-run` for portability; do not expose unrelated ports without a threat model.

---

## Troubleshooting

| Symptom | Check |
|---------|------|
| `PyQt6` import errors | Re-run `pip install -r requirements.txt` inside the project venv. |
| No microphone | OS privacy permissions; `python verify.py` for diagnostics. |
| Ollama never selected | Ensure `ollama serve` is running and `OLLAMA_MODEL` is pulled. |
| Empty Gemini / OpenAI replies | Keys, quotas, and model availability in provider dashboards. |
| Docker healthcheck failing | Ensure the `supergirlfriend_data` volume mounted and `/app/girlfriend/data` exists. |

---

## Repository layout (high level)

- `girlfriend/core/` — orchestration, voice, memory, health, learning  
- `girlfriend/ai_models/` — provider bridges and router  
- `girlfriend/commands/` — deterministic NL commands  
- `girlfriend/ui/` — PyQt6 shell, avatar, styles  
- `girlfriend/plugins/` — plugin manager + examples  
- `girlfriend/utils/` — logging, config, helpers, Qt task runner  
- `girlfriend/data/` — runtime database, JSON, logs (gitignored where appropriate)

---

## License & ownership

Copyright © Code Synapse Technology LTD. All rights reserved unless otherwise stated in a separate `LICENSE` file added by your organization.

---

**Super Girlfriend** is built for serious daily use: observable behavior, explicit persistence, and a UI that stays responsive while she thinks, speaks, and remembers.
