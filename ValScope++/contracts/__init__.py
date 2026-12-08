"""Data exchanged between mutation, propagation, execution and comparison."""
from .comparison import ComparisonContract, ComparisonResult
from .candidate import CandidateRecord
from .execution import QueryResult
from .mutation import Direction, Mutation, MutationOperator, MutationType
