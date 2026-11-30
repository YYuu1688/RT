from __future__ import annotations

import pytest

from core.config_loader import Config


@pytest.mark.unit
def test_config_loads_current_environment(tmp_path):
    config_file = tmp_path / "config.yaml"
    config_file.write_text(
        """
default_env: dev
environments:
  dev:
    base_url: https://example.test
    timeout: "3"
logging:
  level: DEBUG
""".strip(),
        encoding="utf-8",
    )

    config = Config.load(config_file)

    assert config.current_env == "dev"
    assert config.get("logging.level") == "DEBUG"
    assert config.get_env("base_url") == "https://example.test"
    assert config.get_env("timeout", cast=float) == 3.0


@pytest.mark.unit
def test_config_missing_file_points_to_example(tmp_path):
    config_file = tmp_path / "config.yaml"
    (tmp_path / "config.example.yaml").write_text(
        "default_env: dev\nenvironments:\n  dev: {}\n",
        encoding="utf-8",
    )

    with pytest.raises(FileNotFoundError, match="config.example.yaml"):
        Config.load(config_file)
