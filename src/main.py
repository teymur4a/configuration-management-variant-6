"""CLI entry point for the Variant 6 configuration language translator."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .translator import TranslationError, translate


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Translate the educational configuration language to JSON."
    )
    parser.add_argument(
        "-o", "--output",
        required=True,
        help="Path to the JSON output file.",
    )
    return parser


def main() -> int:
    args = build_parser().parse_args()
    source = sys.stdin.read()
    try:
        result = translate(source)
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(
            json.dumps(result, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    except (TranslationError, OSError) as exc:
        print(f"Ошибка: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
