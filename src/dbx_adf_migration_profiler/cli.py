"""Local configuration commands for the ADF migration profiler."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Sequence

from dbx_adf_migration_profiler.config import CONFIG_DEFAULTS, load_config_document, write_config_template


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="adf-migration-profiler")
    subcommands = parser.add_subparsers(dest="command", required=True)

    initialize = subcommands.add_parser("init-config", help="write an update-safe local configuration template")
    initialize.add_argument("--output", default="config/adf-profiler.local.json")

    validate = subcommands.add_parser("validate-config", help="validate a configuration file without printing values")
    validate.add_argument("--config", required=True)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "init-config":
        path = write_config_template(args.output)
        print(f"Configuration template written to {path}")
        return 0
    if args.command == "validate-config":
        path = Path(args.config).expanduser()
        document = load_config_document(path)
        summary = {
            "config_path": str(path),
            "sections": {
                section: sorted(document.get(section, {}).keys())
                for section in CONFIG_DEFAULTS
            },
            "valid": True,
        }
        print(json.dumps(summary, indent=2))
        return 0
    raise RuntimeError(f"Unhandled command: {args.command}")


if __name__ == "__main__":
    raise SystemExit(main())
