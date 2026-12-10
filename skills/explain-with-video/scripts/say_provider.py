"""Example narrate.py provider module: the macOS `say` command.

Pass it with --provider "$SKILL_DIR/scripts/say_provider.py" --voice Daniel. Any voice that `say -v '?'`
lists works. It needs no server, so it suits drafts and tests. `say` ignores the seed, so every retake of a
phrase is the same take. Copy this file as the starting point for a module around another speech engine.
"""
import subprocess
import tempfile
from pathlib import Path

NAME = "macos-say"
DEFAULT_VOICE = "Samantha"


def synthesize(text, voice, seed, args):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "phrase.wav"
        result = subprocess.run(["say", "-v", voice, "--file-format=WAVE", "--data-format=LEI16@24000", "-o", str(path), text],
                                timeout=args.timeout, capture_output=True, text=True)
        if result.returncode != 0 or not path.exists():
            raise RuntimeError(f"say failed for voice {voice}: {result.stderr.strip() or result.returncode}")
        return path.read_bytes()
