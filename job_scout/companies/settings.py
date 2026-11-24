"""Loads sources.toml (the source config) once."""

import tomllib
from functools import lru_cache
from pathlib import Path

CONFIG_PATH = Path(__file__).resolve().parents[2] / "sources.toml"


@lru_cache(maxsize=1)
def load() -> dict:
    with CONFIG_PATH.open("rb") as f:  # tomllib wants bytes
        return tomllib.load(f)
