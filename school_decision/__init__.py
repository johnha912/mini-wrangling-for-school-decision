"""Shortlist universities for an IT/MIS student by safety, urbanity and startup ecosystem."""

from .config import Config
from .pipeline import Result, run

__all__ = ["Config", "Result", "run"]
