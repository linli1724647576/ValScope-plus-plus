"""YAML-based SQL generation with local schema and dialect support."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from data_structures.db_dialect import set_dialect
from .pipeline.generate import Generate


@dataclass
class YamlSqlGenerator:
    dialect: str = "MYSQL"
    db_config: dict | None = None
    grammar_path: str = "grammars/logic_pushdown.yaml"

    def generate(self, output_dir: str | Path = "generated_sql", *, num_queries: int = 100,
                 database_name: str | None = None) -> Path:
        config = dict(self.db_config or {})
        config.setdefault("dialect", self.dialect.upper())
        set_dialect(self.dialect, config)
        output = Path(output_dir)
        output.mkdir(parents=True, exist_ok=True)
        Generate(
            num_queries=num_queries,
            query_type="default",
            use_database_tables=False,
            db_config=config,
            output_dir=str(output),
            database_name=database_name or config.get("database", "test"),
            generator_mode="configurable",
            grammar_path=self.grammar_path,
        )
        return output / "queries.sql"
