import pytest
import yaml

from src.utils.config_loader import (
    ConfigError, load_yaml, validate_simulation_config,
    validate_controller_config
)


def test_load_yaml_reads_mapping(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text("simulation:\n  step_length: 1\n  max_steps: 100\n", encoding="utf-8")
    assert load_yaml(path)["simulation"]["max_steps"] == 100


def test_load_yaml_missing_file():
    with pytest.raises(FileNotFoundError):
        load_yaml("file_that_does_not_exist.yaml")


def test_load_yaml_rejects_non_mapping(tmp_path):
    path = tmp_path / "bad.yaml"
    path.write_text("- one\n- two\n", encoding="utf-8")
    with pytest.raises(ConfigError):
        load_yaml(path)


def test_validate_simulation_config_rejects_zero_step():
    with pytest.raises(ConfigError):
        validate_simulation_config({"simulation": {"step_length": 0, "max_steps": 10}})


def test_validate_controller_config_rejects_green_range():
    config = {
        "controller": {"default": "fixed_time"},
        "fixed_time": {"green_min": 20, "green_max": 10, "yellow": 3, "all_red": 1}
    }
    with pytest.raises(ConfigError):
        validate_controller_config(config)
