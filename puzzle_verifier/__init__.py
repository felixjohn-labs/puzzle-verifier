"""Laser-mirror puzzle generation and solvability verification."""
from .core import (
    Level,
    trace_beam,
    solve,
    generate_level,
    generate_batch,
    benchmark,
    render_level,
)

__all__ = [
    "Level",
    "trace_beam",
    "solve",
    "generate_level",
    "generate_batch",
    "benchmark",
    "render_level",
]
__version__ = "0.2.0"
