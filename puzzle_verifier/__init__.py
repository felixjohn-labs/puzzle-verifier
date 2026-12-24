"""Laser-mirror puzzle generation and solvability verification."""
from .core import (
    Level,
    trace_beam,
    solve,
    generate_level,
    generate_batch,
    benchmark,
    render_level,
    analyze_level,
    hint,
    generate_pack,
    write_pack,
    read_pack,
    verify_pack,
)

__all__ = [
    "Level",
    "trace_beam",
    "solve",
    "generate_level",
    "generate_batch",
    "benchmark",
    "render_level",
    "analyze_level",
    "hint",
    "generate_pack",
    "write_pack",
    "read_pack",
    "verify_pack",
]
__version__ = "0.3.0"
