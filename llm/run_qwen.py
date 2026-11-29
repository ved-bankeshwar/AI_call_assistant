"""Chat with local Qwen3-1.7B on CPU.

Uses the official llama.cpp build in llm/llama. The model file is
llm/models/Qwen3-1.7B-Q4_K_M.gguf (about 1.1 GB, 4-bit).

Examples, from the repo root:
  llm\\run_qwen.bat "Say hello in one sentence."
  llm\\run_qwen.bat
"""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LLAMA = ROOT / "llama" / "llama-cli.exe"
MODEL = ROOT / "models" / "Qwen3-1.7B-Q4_K_M.gguf"
SYSTEM = (
    "You are a concise voice assistant for a hackathon demo. "
    "Reply in one or two short spoken sentences. Do not use markdown or lists."
)


def ensure_files():
    if not LLAMA.is_file():
        raise SystemExit(f"llama-cli was not found at {LLAMA}")
    if not MODEL.is_file():
        raise SystemExit(f"Model file was not found at {MODEL}")


def answer_from_output(raw: str, prompt: str) -> str:
    lines = raw.splitlines()
    start = 0
    marker = f"> {prompt}"
    for i, line in enumerate(lines):
        if line.strip() == marker.strip():
            start = i + 1
            break
    body = []
    for line in lines[start:]:
        if line.startswith("[ Prompt:"):
            break
        body.append(line)
    return "\n".join(body).strip()


def run_once(prompt: str, max_tokens: int) -> str:
    cmd = [
        str(LLAMA),
        "-m", str(MODEL),
        "-sys", SYSTEM,
        "-p", prompt,
        "-st",
        "--reasoning", "off",
        "--no-display-prompt",
        "-n", str(max_tokens),
        "-c", "4096",
        "-t", "8",
        "--temp", "0.7",
    ]
    completed = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if completed.returncode != 0:
        raise SystemExit(completed.stderr.strip() or completed.stdout.strip() or f"llama-cli exited {completed.returncode}")
    return answer_from_output(completed.stdout, prompt)


def chat():
    cmd = [
        str(LLAMA),
        "-m", str(MODEL),
        "-sys", SYSTEM,
        "--reasoning", "off",
        "-c", "4096",
        "-t", "8",
        "--temp", "0.7",
    ]
    subprocess.run(cmd)


def main():
    ensure_files()
    if len(sys.argv) > 1 and sys.argv[1] in ("-h", "--help"):
        print(__doc__)
        return
    if len(sys.argv) == 1:
        chat()
        return
    prompt = " ".join(sys.argv[1:])
    print(run_once(prompt, 160))


if __name__ == "__main__":
    main()
