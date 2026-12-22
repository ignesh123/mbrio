"""CLI entry point: python3 -m mbrio"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from .core import Assistant, Memory, default_data_dir, load_personality


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="mbrio", description="Mbrio — privacy-first local AI assistant")
    parser.add_argument("--data-dir", default=None, help="Directory for local memory (default: ~/.mbrio or $MBRIO_DATA_DIR)")
    parser.add_argument("--personality", default=None, help="Path to a personality JSON file")
    parser.add_argument("--no-api", action="store_true", help="Never call the OpenAI API, even if a key is set")
    parser.add_argument("message", nargs="*", help="Optional one-shot message instead of interactive mode")
    args = parser.parse_args(argv)

    data_dir = Path(args.data_dir).expanduser() if args.data_dir else default_data_dir()
    data_dir.mkdir(parents=True, exist_ok=True)

    personality_path = args.personality
    if personality_path is None and (data_dir / "personality.json").exists():
        personality_path = str(data_dir / "personality.json")

    assistant = Assistant(
        memory=Memory(data_dir / "memory.json"),
        personality=load_personality(personality_path),
        use_openai=not args.no_api,
    )

    if args.message:
        print(assistant.reply(" ".join(args.message)))
        return 0

    api_note = "Optional OpenAI replies: on (key found)." if (os.environ.get("OPENAI_API_KEY") and not args.no_api) else "Running fully locally (no API key needed)."
    print(f"{assistant.name} — privacy-first local assistant. {api_note}")
    print("Type 'help' for commands, 'exit' to quit.")
    while True:
        try:
            line = input("you> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if line.lower() in {"exit", "quit"}:
            print(f"{assistant.name}> Bye! Your memory stays saved locally.")
            break
        if line:
            print(f"{assistant.name}> {assistant.reply(line)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
