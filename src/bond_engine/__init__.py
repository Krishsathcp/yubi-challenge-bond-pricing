"""Deterministic high-precision bond pricing engine package."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("yubi-challenge-bond-pricing")
except PackageNotFoundError:
    __version__ = "0.1.0"

__all__ = ["__version__"]
