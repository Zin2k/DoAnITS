"""Consistent console and file logging."""
import logging
from pathlib import Path


def get_logger(
    name: str = "DoAnITS",
    log_dir: str | Path = "outputs/logs",
    level: int = logging.INFO
) -> logging.Logger:
    """Create a logger with console and rotating-by-run file output.

    Existing handlers are reused to prevent duplicate log messages.
    """
    logger = logging.getLogger(name)
    logger.setLevel(level)
    logger.propagate = False

    if logger.handlers:
        return logger

    directory = Path(log_dir)
    directory.mkdir(parents=True, exist_ok=True)
    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )

    console = logging.StreamHandler()
    console.setFormatter(formatter)
    logger.addHandler(console)

    file_handler = logging.FileHandler(
        directory / "doan_its.log", encoding="utf-8"
    )
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)
    return logger
