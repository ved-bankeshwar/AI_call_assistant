"""Shared paths, cache locations, and the side-by-side comparison page."""

import html
import json
import os
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / ".cache"
OUTPUTS = ROOT / "outputs"
SAMPLE_TEXT = ROOT / "sample_text.txt"
MANIFEST = OUTPUTS / "manifest.json"
COMPARE_HTML = ROOT / "compare.html"

# Keep model downloads off the nearly full C: drive.
os.environ.setdefault("HF_HOME", str(CACHE / "huggingface"))
os.environ.setdefault("HUGGINGFACE_HUB_CACHE", str(CACHE / "huggingface" / "hub"))
os.environ.setdefault("TORCH_HOME", str(CACHE / "torch"))
os.environ.setdefault("XDG_CACHE_HOME", str(CACHE))
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
# Large Qwen/F5/Chatterbox files are served from the Xet CDN, which hangs
# in huggingface_hub on this machine. Plain HTTPS downloads still work.
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")

_threads = str(max(1, (os.cpu_count() or 4) - 1))
os.environ.setdefault("OMP_NUM_THREADS", _threads)
os.environ.setdefault("MKL_NUM_THREADS", _threads)

MODELS = [
    {
        "id": "kokoro",
        "title": "Kokoro",
        "file": "kokoro.wav",
        "blurb": "82M Apache-licensed model. Default voice is af_heart. Runs well on CPU.",
    },
    {
        "id": "piper",
        "title": "Piper",
        "file": "piper.wav",
        "blurb": "Small ONNX model. Default voice is en_US-lessac-high. Usually the fastest of the five.",
    },
    {
        "id": "qwen",
        "title": "Qwen3-TTS",
        "file": "qwen.wav",
        "blurb": "Qwen3-TTS 0.6B CustomVoice, speaker aiden (American English). Heavier on CPU.",
    },
    {
        "id": "chatterbox",
        "title": "Chatterbox",
        "file": "chatterbox.wav",
        "blurb": "Resemble AI Chatterbox English model with its built-in voice. About 0.5B parameters.",
    },
    {
        "id": "f5",
        "title": "F5-TTS",
        "file": "f5.wav",
        "blurb": "Voice clone of the official English demo clip (F5TTS v1 Base). Weights are non-commercial.",
    },
]


def load_text(text=None, text_file=None) -> str:
    if text and text.strip():
        return text.strip()
    path = Path(text_file) if text_file else SAMPLE_TEXT
    if not path.is_file():
        raise SystemExit(f"No text given and {path} does not exist.")
    value = path.read_text(encoding="utf-8").strip()
    if not value:
        raise SystemExit(f"{path} is empty.")
    return value


def prepare_output(path, default_name) -> Path:
    out = Path(path) if path else (OUTPUTS / default_name)
    out.parent.mkdir(parents=True, exist_ok=True)
    return out


def torch_device() -> str:
    import torch

    return "cuda" if torch.cuda.is_available() else "cpu"


class Timer:
    def __enter__(self):
        self.started = time.perf_counter()
        return self

    def __exit__(self, *exc):
        self.seconds = time.perf_counter() - self.started


def audio_stats(path: Path):
    import soundfile as sf

    info = sf.info(str(path))
    data, _sr = sf.read(str(path), always_2d=False)
    import numpy as np

    arr = np.asarray(data, dtype=np.float32)
    peak = float(np.max(np.abs(arr))) if arr.size else 0.0
    return info.duration, info.samplerate, peak


def record(model_id, *, ok, output=None, elapsed=None, audio_seconds=None,
           sample_rate=None, voice=None, device=None, peak=None, error=None):
    OUTPUTS.mkdir(parents=True, exist_ok=True)
    rows = []
    if MANIFEST.is_file():
        try:
            rows = json.loads(MANIFEST.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            rows = []
    entry = {
        "id": model_id,
        "ok": ok,
        "file": Path(output).name if output else None,
        "elapsed_sec": None if elapsed is None else round(elapsed, 2),
        "audio_sec": None if audio_seconds is None else round(audio_seconds, 2),
        "sample_rate": sample_rate,
        "voice": voice,
        "device": device,
        "peak": None if peak is None else round(peak, 4),
        "error": error,
    }
    rows = [row for row in rows if row.get("id") != model_id]
    rows.append(entry)
    MANIFEST.write_text(json.dumps(rows, indent=2), encoding="utf-8")
    write_compare_page(rows)
    return entry


def write_compare_page(rows=None):
    if rows is None and MANIFEST.is_file():
        try:
            rows = json.loads(MANIFEST.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            rows = []
    by_id = {row.get("id"): row for row in (rows or [])}
    spoken = SAMPLE_TEXT.read_text(encoding="utf-8").strip() if SAMPLE_TEXT.is_file() else ""
    cards = []
    for model in MODELS:
        row = by_id.get(model["id"], {})
        wav = OUTPUTS / model["file"]
        if row.get("ok") and wav.is_file():
            stats = []
            if row.get("audio_sec") is not None:
                stats.append(f"{row['audio_sec']}s of audio")
            if row.get("elapsed_sec") is not None:
                stats.append(f"generated in {row['elapsed_sec']}s")
            if row.get("sample_rate"):
                stats.append(f"{row['sample_rate']} Hz")
            if row.get("voice"):
                stats.append(f"voice: {row['voice']}")
            if row.get("device"):
                stats.append(row["device"])
            body = (
                f'<audio controls preload="none" src="outputs/{html.escape(model["file"])}"></audio>'
                f'<p class="meta">{html.escape(" · ".join(stats))}</p>'
            )
        elif row.get("error"):
            body = f'<p class="err">{html.escape(row["error"])}</p>'
        else:
            body = '<p class="meta">Not generated yet. Run setup.bat, then run_all.bat.</p>'
        cards.append(
            "<article>"
            f"<h2>{html.escape(model['title'])}</h2>"
            f"<p>{html.escape(model['blurb'])}</p>"
            f"{body}"
            "</article>"
        )
    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>TTS comparison</title>
  <style>
    body {{ font-family: Segoe UI, sans-serif; margin: 2rem auto; max-width: 46rem;
           padding: 0 1rem; background: #f6f4ef; color: #1c1915; }}
    h1 {{ margin-bottom: 0.25rem; }}
    blockquote {{ background: white; border-left: 4px solid #c4552a; margin: 1rem 0 1.5rem;
                  padding: 0.8rem 1rem; }}
    article {{ background: white; border-radius: 10px; padding: 1rem 1.1rem; margin: 0.8rem 0; }}
    audio {{ width: 100%; margin-top: 0.4rem; }}
    .meta {{ color: #5c564e; font-size: 0.92rem; }}
    .err {{ color: #9b2c2c; white-space: pre-wrap; }}
  </style>
</head>
<body>
  <h1>TTS comparison</h1>
  <p>Same sentence from Kokoro, Piper, Qwen3-TTS, Chatterbox, and F5-TTS. Press play on each clip.</p>
  <blockquote>{html.escape(spoken)}</blockquote>
  {''.join(cards)}
</body>
</html>
"""
    COMPARE_HTML.write_text(page, encoding="utf-8")


def finish(model_id, path, elapsed, voice, device):
    duration, sample_rate, peak = audio_stats(path)
    record(
        model_id,
        ok=True,
        output=path,
        elapsed=elapsed,
        audio_seconds=duration,
        sample_rate=sample_rate,
        voice=voice,
        device=device,
        peak=peak,
    )
    print(f"Saved {path}")
    print(
        f"  {duration:.2f}s audio | generated in {elapsed:.1f}s | "
        f"{sample_rate} Hz | voice {voice} | {device} | peak {peak:.3f}"
    )
    if peak < 1e-3:
        print("  WARNING: this file looks silent. Check the log above.")
    print(f"Listen: {COMPARE_HTML}")
