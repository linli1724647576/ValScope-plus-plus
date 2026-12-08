# Dialect Extension Agent Guide

This guide applies to `sql_generation/dialects/**`. Agents adding or modifying a DBMS dialect must follow the component boundaries, call sequence, and validation requirements below.

## General principles

Every DBMS must be integrated through independent dialect components:

```text
Parser, Renderer, Rewriter, FunctionMapper, Connector, Capabilities, Dialect
```

Database-specific behavior belongs in the corresponding dialect directory. Do not scatter `if dialect == ...` branches through generators, mutators, or comparison code. The only direct generator switch is a capability check that decides whether a syntax family may be generated.

## Independence

Concrete DBMS dialects must not import, inherit, instantiate, or call another concrete DBMS component. Shared code must be stateless and belong to a public base class, utility, or wire-protocol helper. Each DBMS still needs its own component classes and files, even when behavior is currently identical.

Required components include independent Parser, Renderer, Rewriter, FunctionMapper, Connector, Capabilities, and Dialect classes. Update package exports and `registry.py` when adding a dialect.

## Component responsibilities

### Connector

The connector owns the complete connection lifecycle: driver imports, network or embedded connection paths, autocommit, timeout, reconnect, session and schema setup, container recovery, query cursors, and metadata cursors. Pipeline code may call only the public connector interface.

### Parser

The parser maps target SQL into the shared `ast_nodes` tree. It handles identifiers, parameters, keywords, operators, precedence, target-specific clauses, types, functions, SELECT, CTE, JOIN, subqueries, and set operations. It must not create a second AST or silently remove unsupported semantics.

### Renderer

The renderer handles SQL spelling differences that do not change AST structure: types, literals, identifiers, operators, DDL, indexes, session settings, and database helpers. Function name differences belong in the FunctionMapper.

### FunctionMapper

Keep function rules in `functions/<dbms>.py`. Use `target_name` for name-only differences, a dedicated renderer for argument or structural differences, and `supported=False` when no safe equivalent exists. Function rules and unsupported-function capabilities must agree.

### Rewriter

The rewriter handles AST transformations that a renderer cannot express. It must return the original node when no rewrite is needed, copy nodes before rewriting, use shared AST traversal APIs, preserve semantics, and document any target-specific restriction.

### Capabilities

Capabilities control whether syntax can be generated. Use a capability for generation eligibility, a rewriter for structural conversion, a renderer for SQL spelling, and a FunctionMapper for function behavior.

## Integration sequence

1. Read the target DBMS syntax and driver documentation.
2. Add the independent Parser, Renderer, Rewriter, FunctionMapper, Connector, and Dialect.
3. Register the dialect and package exports.
4. Declare capabilities and unsupported functions.
5. Integrate connection lifecycle, database setup, and session settings.
6. Integrate schema, inserts, indexes, and metadata.
7. Integrate seed validation, comparison, and plan capture.
8. Add unit tests and a real DBMS smoke test.
9. Run a generated batch and classify failures by error type.

## Minimum validation

Verify component independence, parse/render round trips for SELECT, WHERE, JOIN, subqueries, CTEs, set operations, aggregates, windows, and dialect-specific syntax. Verify that rewriting does not mutate the original AST. Against a real database, verify schema execution, index handling, seed validation, original/mutated comparison, and plan capture.

The completion report must include the DBMS version, driver version, new components, connection method, schema and query results, test commands, unsupported syntax, and known limitations.
