"""Shared single-node mutation operations."""
from ast_nodes.comparison_node import ComparisonNode
from ast_nodes.literal_node import LiteralNode

def _set_attr(name, value):
    def apply(node):
        setattr(node, name, value)
    return apply

def _true(node):
    return ComparisonNode("=", LiteralNode(1, "INTEGER"), LiteralNode(1, "INTEGER"))
