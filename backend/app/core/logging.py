"""Structured logging setup for PolicyPilot backend."""

import logging
import sys


def configure_logging(debug: bool = False) -> logging.Logger:
    """Configure root application logging and return the app logger."""
    level = logging.DEBUG if debug else logging.INFO
    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(formatter)

    root_logger = logging.getLogger("policypilot")
    root_logger.setLevel(level)
    root_logger.handlers.clear()
    root_logger.addHandler(handler)
    root_logger.propagate = False

    return root_logger


def get_logger(name: str) -> logging.Logger:
    """Return a namespaced child logger under policypilot."""
    return logging.getLogger(f"policypilot.{name}")
