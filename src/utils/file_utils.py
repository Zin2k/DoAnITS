"""File and directory helpers."""
from pathlib import Path
import json
from typing import Any


def ensure_directory(path: str | Path) -> Path:
    """Create a directory (including parents) if it does not exist."""
    directory = Path(path)
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def write_json(data: Any, path: str | Path) -> Path:
    """Write UTF-8 JSON and return the output path."""
    output = Path(path)
    ensure_directory(output.parent)
    with output.open("w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=4)
    return output
