# Dialect Extension Guide

Each database dialect must provide its own parser, renderer, rewriter, function mapper, connector, and dialect definition. Register the dialect in `sql_generation/dialects/registry.py` and export public components from the relevant package modules.

## Components

- **Parser** converts database SQL into the shared `ast_nodes` representation.
- **Renderer** emits database-specific SQL, types, literals, identifiers, and DDL.
- **Rewriter** changes AST structure when a renderer-only substitution cannot express the target syntax.
- **Function mapper** defines function names, argument rules, supported functions, and target-specific rendering.
- **Connector** owns driver imports, connection lifecycle, session setup, timeouts, reconnect behavior, and metadata access.
- **Dialect definition** combines these components and declares capabilities.

Concrete database components must depend on public base classes or stateless protocol helpers. A dialect must not import or inherit another concrete database dialect. Shared behavior belongs in common base, utility, or protocol modules.

## Registration

Add the dialect to the registry with its canonical name and any documented aliases:

```python
_DIALECTS["FOODB"] = FooDBDialect
```

The complete integration must cover parsing, rendering, rewriting, function mapping, connection setup, schema discovery, seed validation, comparison, and plan capture. A registration entry alone does not complete a dialect integration.

## Validation

Run parser and renderer round trips for SELECT, WHERE, JOIN, subqueries, CTEs, set operations, aggregates, windows, and dialect-specific syntax. Then run schema creation, seed validation, original/mutated comparison, and plan capture against the target database.
