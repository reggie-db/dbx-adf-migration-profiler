import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from dbx_adf_migration_profiler.config import (
    CONFIG_ENV_VAR,
    default_config_path,
    example_config_document,
    load_config_document,
    resolve_config,
    write_config_template,
)
from dbx_adf_migration_profiler.cli import main


class ConfigTest(unittest.TestCase):
    def test_resolves_file_values_and_explicit_overrides(self) -> None:
        with TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            document = example_config_document()
            document["profile"]["mode"] = "arm_template"
            document["profile"]["history_days"] = 12
            path.write_text(json.dumps(document))

            resolved = resolve_config(
                "profile",
                config_path=path,
                overrides={"mode": "git_export", "history_days": ""},
            )

            self.assertEqual(resolved["mode"], "git_export")
            self.assertEqual(resolved["history_days"], "12")

    def test_rejects_unknown_keys_and_safety_confirmations(self) -> None:
        with TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            document = example_config_document()
            document["fixtures"]["confirm_create"] = "CREATE"
            path.write_text(json.dumps(document))

            with self.assertRaisesRegex(ValueError, "confirm_create"):
                load_config_document(path)

    def test_initializes_and_validates_config_without_overwrite(self) -> None:
        with TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            self.assertEqual(main(["init-config", "--output", str(path)]), 0)
            self.assertEqual(main(["validate-config", "--config", str(path)]), 0)
            with self.assertRaises(FileExistsError):
                write_config_template(path)

    def test_environment_path_precedes_checkout_local_path(self) -> None:
        with patch.dict(os.environ, {CONFIG_ENV_VAR: "/external/config.json"}):
            self.assertEqual(default_config_path(), "/external/config.json")


if __name__ == "__main__":
    unittest.main()
