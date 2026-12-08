"""Duplicate-preserving comparison of propagated result contracts."""

from contracts.comparison import ComparisonContract, ComparisonResult
from contracts.execution import QueryResult
from .comparator import compare_results

__all__ = ["QueryResult", "ComparisonContract", "ComparisonResult", "compare_results"]
