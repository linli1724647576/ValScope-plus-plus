"""Unified operator order; classification never controls candidate traversal."""
from .operators.aggregates import aggregate_operators
from .operators.joins import join_operators
from .operators.predicates import predicate_operators
from .operators.projection import projection_operators
from .operators.set_operations import set_operation_operators


def default_operators():
    return (*projection_operators(), *predicate_operators(), *join_operators(),
            *set_operation_operators(), *aggregate_operators())
