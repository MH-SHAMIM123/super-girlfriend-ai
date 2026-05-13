# Super Girlfriend — production-oriented Python 3.12 runtime for AI + PyQt6 workloads
# -----------------------------------------------------------------------------
# Architecture (in-container): Qt UI + ``AIOrchestrator`` hosts ``OrchestrationService``
# (commands, plugins, LLM routing) with optional ``EventBus`` subscribers for decoupled UX.
#
# Stateful paths (mount a volume on /app/girlfriend/data; optional bind ``.env`` at /app/.env):
#   - SQLite + JSON sidecars live under ``girlfriend/data`` unless ``SGF_DATA_DIR`` is set.
# Design goals:
#   - Reproducible Debian bookworm base with security updates channel
#   - Layer caching: system packages → pip dependencies → application source
#   - Headless-friendly GUI via xvfb-run (CI, cloud agents, Docker Desktop Linux)
#   - UTF-8 locale, unbuffered logs, no bytecode writes
# -----------------------------------------------------------------------------
ARG PYTHON_VERSION=3.12.8
FROM python:${PYTHON_VERSION}-slim-bookworm AS runtime

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONHASHSEED=random \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1 \
    QT_QPA_PLATFORM=offscreen \
    LANG=C.UTF-8 \
    LC_ALL=C.UTF-8

WORKDIR /app

# Runtime libraries for PyQt6, audio (PortAudio), cryptography, and image I/O
RUN apt-get update \
    && apt-get upgrade -y \
    && apt-get install -y --no-install-recommends \
        ca-certificates \
        curl \
        xvfb \
        libegl1 \
        libgl1 \
        libglib2.0-0 \
        libxkbcommon0 \
        libxkbcommon-x11-0 \
        libxcb1 \
        libxcb-xinerama0 \
        libxcb-cursor0 \
        libxcb-icccm4 \
        libxcb-image0 \
        libxcb-keysyms1 \
        libxcb-render0 \
        libxcb-render-util0 \
        libxcb-shape0 \
        libxcb-shm0 \
        libxcb-util1 \
        libxcb-xfixes0 \
        libx11-6 \
        libx11-xcb1 \
        libfontconfig1 \
        libfreetype6 \
        libdbus-1-3 \
        libnss3 \
        libnspr4 \
        libasound2 \
        libpulse0 \
        libportaudio2 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt /app/requirements.txt

RUN python -m pip install --upgrade pip setuptools wheel \
    && pip install --no-cache-dir -r /app/requirements.txt

COPY girlfriend /app/girlfriend
COPY verify.py /app/verify.py
COPY .env.example /app/.env.example

RUN mkdir -p /app/girlfriend/data/logs /app/girlfriend/data/vectors \
    && chmod -R a+rX /app/girlfriend

ENV PYTHONPATH=/app \
    SGF_DATA_DIR=/app/girlfriend/data

HEALTHCHECK --interval=60s --timeout=15s --start-period=60s --retries=3 \
    CMD python -c "import girlfriend.core.security as s; import girlfriend.services.event_bus as b; import sys; from pathlib import Path; sys.exit(0 if Path('/app/girlfriend/data').is_dir() else 1)"

# xvfb-run provides a virtual framebuffer for Qt without a host GPU session
ENTRYPOINT ["xvfb-run", "-a", "-s", "-screen", "0", "1920x1080x24"]
CMD ["python", "-m", "girlfriend"]
