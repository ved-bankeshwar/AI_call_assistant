"""Run every TTS script on the same sentence and refresh compare.html.

Uses .venvs\\tts for Kokoro, Piper, Qwen, and F5, and .venvs\\chatterbox
for Chatterbox, when those environments exist.
"""

import subprocess
import sys

import tts_common

JOBS = [
    ("kokoro", "run_kokoro_tts.py", "tts"),
    ("piper", "run_piper_tts.py", "tts"),
    ("qwen", "run_qwen_tts.py", "tts"),
    ("chatterbox", "run_chatterbox_tts.py", "chatterbox"),
    ("f5", "run_f5_tts.py", "tts"),
]


def stream(cmd, log_path):
    lines = []
    with log_path.open("w", encoding="utf-8") as log:
        proc = subprocess.Popen(
            cmd,
            cwd=tts_common.ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        assert proc.stdout is not None
        for line in proc.stdout:
            print(line, end="")
            log.write(line)
            lines.append(line)
        proc.wait()
    return proc, "".join(lines)


def python_for(venv_name: str) -> str:
    candidate = tts_common.ROOT / ".venvs" / venv_name / "Scripts" / "python.exe"
    if candidate.is_file():
        return str(candidate)
    return sys.executable


def main():
    text_args = sys.argv[1:]
    failures = []
    for model_id, script, venv_name in JOBS:
        exe = python_for(venv_name)
        cmd = [exe, str(tts_common.ROOT / script), *text_args]
        print("\n" + "=" * 60)
        print(" ".join(cmd))
        print("=" * 60)
        log_path = tts_common.OUTPUTS / f"{model_id}.log"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        proc, log_text = stream(cmd, log_path)
        if proc.returncode != 0:
            tail = "\n".join(log_text.strip().splitlines()[-12:])
            tts_common.record(model_id, ok=False, error=tail or f"exit code {proc.returncode}")
            failures.append(model_id)
    print("\nComparison page:", tts_common.COMPARE_HTML)
    wavs = sorted(tts_common.OUTPUTS.glob("*.wav"))
    if wavs:
        print("Audio files:")
        for wav in wavs:
            print(" ", wav)
    if failures:
        print("Failed:", ", ".join(failures))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
