"""Export conversations + Q&A corpus for future local model fine-tuning (Ollama Modelfile / LoRA)."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from girlfriend.ai_models.qa_corpus import all_entries
from girlfriend.utils.helpers import runtime_data_dir


def export_training_bundle(out_dir: Path | None = None) -> Path:
    """Write JSONL + summary for fine-tuning pipelines."""
    data = runtime_data_dir()
    dest = out_dir or (data / "training_export")
    dest.mkdir(parents=True, exist_ok=True)

    conv_path = data / "conversation_history.json"
    turns: list[dict] = []
    try:
        blob = json.loads(conv_path.read_text(encoding="utf-8"))
        turns = list(blob.get("turns", []))
    except (OSError, json.JSONDecodeError):
        pass

    chat_lines: list[str] = []
    for t in turns:
        user = (t.get("user") or "").strip()
        assistant = (t.get("assistant") or "").strip()
        if user and assistant:
            chat_lines.append(
                json.dumps(
                    {"messages": [{"role": "user", "content": user}, {"role": "assistant", "content": assistant}]},
                    ensure_ascii=False,
                )
            )

    corpus_lines: list[str] = []
    for entry in all_entries():
        for pat in entry.patterns[:1]:
            corpus_lines.append(
                json.dumps(
                    {
                        "messages": [
                            {"role": "user", "content": pat},
                            {"role": "assistant", "content": entry.bn},
                        ],
                        "category": entry.category,
                    },
                    ensure_ascii=False,
                )
            )

    ts = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    chat_file = dest / f"conversations_{ts}.jsonl"
    corpus_file = dest / f"qa_corpus_{ts}.jsonl"
    chat_file.write_text("\n".join(chat_lines), encoding="utf-8")
    corpus_file.write_text("\n".join(corpus_lines), encoding="utf-8")

    summary = {
        "exported_at": ts,
        "conversation_turns": len(chat_lines),
        "corpus_pairs": len(corpus_lines),
        "chat_file": str(chat_file),
        "corpus_file": str(corpus_file),
    }
    (dest / f"summary_{ts}.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return dest


if __name__ == "__main__":
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    path = export_training_bundle()
    print(f"Exported to {path}")
