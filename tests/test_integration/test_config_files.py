from pathlib import Path
from src.utils.config_loader import load_project_config


PROJECT_ROOT = Path(__file__).resolve().parents[2]


def test_project_config_files_are_valid():
    result = load_project_config(
        PROJECT_ROOT / "config" / "simulation_config.yaml",
        PROJECT_ROOT / "config" / "controller_config.yaml",
    )
    assert result["simulation"]["simulation"]["step_length"] > 0
