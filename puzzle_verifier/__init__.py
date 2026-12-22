"""Laser-mirror puzzle generation and solvability verification."""
from .core import Level, trace_beam, solve, generate_level, generate_batch, benchmark
__all__ = ["Level", "trace_beam", "solve", "generate_level", "generate_batch", "benchmark"]
__version__ = "0.1.0"
