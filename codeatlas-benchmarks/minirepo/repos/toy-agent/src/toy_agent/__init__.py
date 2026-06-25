"""Toy agent fixture for retrieval benchmarks."""

from .router import route_task
from .patching import validate_patch
from .reporting import render_report

__all__ = ["route_task", "validate_patch", "render_report"]
