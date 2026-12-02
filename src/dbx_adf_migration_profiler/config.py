"""Update-safe configuration for notebooks and local CLI workflows."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Mapping


CONFIG_SCHEMA_VERSION = 1
CONFIG_ENV_VAR = "ADF_MIGRATION_PROFILER_CONFIG"
LOCAL_CONFIG_RELATIVE_PATH = Path("config/adf-profiler.local.json")

PROFILE_CONFIG_DEFAULTS = {
    "mode": "factory",
    "subscription_id": "",
    "resource_group_name": "",
    "factory_name": "",
    "arm_template_path": "",
    "git_export_path": "",
    "output_directory": "/tmp/dbx-adf-migration-profiler",
    "history_days": "30",
    "max_pipeline_runs": "200",
    "max_activity_runs": "1000",
    "model_endpoint": "",
    "model_max_tokens": "12000",
    "model_chunk_characters": "120000",
    "generate_plan": "true",
    "secret_scope": "",
    "tenant_id_secret_key": "",
    "client_id_secret_key": "",
    "client_secret_secret_key": "",
}

FIXTURE_CONFIG_DEFAULTS = {
    "subscription_id": "",
    "location": "",
    "resource_group_prefix": "dbx-adf-profiler",
    "existing_resource_group_name": "",
    "run_id": "",
    "expires_hours": "8",
    "output_directory": "/tmp/dbx-adf-migration-profiler",
    "secret_scope": "",
    "tenant_id_secret_key": "",
    "client_id_secret_key": "",
    "client_secret_secret_key": "",
    "access_token_secret_key": "",
}

CONFIG_DEFAULTS = {
    "profile": PROFILE_CONFIG_DEFAULTS,
    "fixtures": FIXTURE_CONFIG_DEFAULTS,
}


def example_config_document() -> dict[str, Any]:
    """Return a complete non-secret configuration template."""

    return {
        "schema_version": CONFIG_SCHEMA_VERSION,
        "profile": dict(PROFILE_CONFIG_DEFAULTS),
        "fixtures": dict(FIXTURE_CONFIG_DEFAULTS),
    }


def find_project_root(start: str | Path | None = None) -> Path | None:
    """Find a source checkout containing this package."""

    start_path = Path(start or Path.cwd()).expanduser().resolve()
    for candidate in (start_path, *start_path.parents):
        if (candidate / "src" / "dbx_adf_migration_profiler").is_dir():
            return candidate
    return None


def default_config_path(start: str | Path | None = None) -> str:
    """Resolve an explicit environment path or an ignored checkout-local config."""

    environment_path = os.environ.get(CONFIG_ENV_VAR, "").strip()
    if environment_path:
        return environment_path
    project_root = find_project_root(start)
    if project_root is None:
        return ""
    local_path = project_root / LOCAL_CONFIG_RELATIVE_PATH
    return str(local_path) if local_path.is_file() else ""


def load_config_document(config_path: str | Path) -> dict[str, Any]:
    """Load and validate a JSON configuration document."""

    path = Path(config_path).expanduser()
    if not path.is_file():
        raise FileNotFoundError(f"Configuration file does not exist: {path}")
    document = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(document, dict):
        raise ValueError("Configuration root must be a JSON object")

    allowed_top_level = {"schema_version", *CONFIG_DEFAULTS}
    unknown_top_level = sorted(set(document) - allowed_top_level)
    if unknown_top_level:
        raise ValueError(f"Unknown configuration sections: {', '.join(unknown_top_level)}")
    if document.get("schema_version") != CONFIG_SCHEMA_VERSION:
        raise ValueError(f"schema_version must be {CONFIG_SCHEMA_VERSION}")

    for section, defaults in CONFIG_DEFAULTS.items():
        values = document.get(section, {})
        if not isinstance(values, dict):
            raise ValueError(f"Configuration section {section!r} must be a JSON object")
        unknown_keys = sorted(set(values) - set(defaults))
        if unknown_keys:
            raise ValueError(f"Unknown {section} settings: {', '.join(unknown_keys)}")
    return document


def resolve_config(
    section: str,
    *,
    config_path: str | Path = "",
    overrides: Mapping[str, Any] | None = None,
) -> dict[str, str]:
    """Merge package defaults, an external file, and non-empty explicit overrides."""

    if section not in CONFIG_DEFAULTS:
        raise ValueError(f"Unknown configuration section: {section}")
    defaults = CONFIG_DEFAULTS[section]
    resolved = {key: _as_text(value) for key, value in defaults.items()}
    if str(config_path).strip():
        document = load_config_document(config_path)
        resolved.update({key: _as_text(value) for key, value in document.get(section, {}).items()})

    for key, value in (overrides or {}).items():
        if key not in defaults:
            raise ValueError(f"Unknown {section} setting override: {key}")
        text = _as_text(value)
        if text:
            resolved[key] = text
    return resolved


def write_config_template(output_path: str | Path) -> Path:
    """Write a complete config template without overwriting an existing file."""

    path = Path(output_path).expanduser()
    if path.exists():
        raise FileExistsError(f"Configuration file already exists: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(example_config_document(), indent=2) + "\n", encoding="utf-8")
    return path


def _as_text(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return ""
    return str(value).strip()
