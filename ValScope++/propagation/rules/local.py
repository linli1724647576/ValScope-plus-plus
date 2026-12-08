"""Transfer rules for local."""
from __future__ import annotations
from dataclasses import replace
from ast_nodes.function_call_node import FunctionCallNode
from contracts.mutation import Direction
from ..models import Requirement
from ..context import AnalysisContext

class LocalRules(AnalysisContext):
    def local_direction(self, target):
        direction = self.mutation.direction
        if direction != Direction.CONDITIONAL:
            return 1 if direction == Direction.INCREASE else -1
        # Replace prose conditions with static, machine-checked proofs.
        if isinstance(target, FunctionCallNode) and target.name.upper() == "SUM":
            arg = target.arguments[0]
            facts = self.proof.facts(arg)
            sign = 1 if target.distinct else -1
            if facts.lower is not None and facts.lower >= 0:
                self.require(arg, "nonnegative", "SUM argument", target)
                return sign
            if facts.upper is not None and facts.upper <= 0:
                self.require(arg, "nonpositive", "SUM argument", target)
                return -sign
        self.reject("unproved_local_direction", target,
                    requirements=(Requirement("local_direction", self.mutation.name, "unknown"),))

    def validate_local_value(self, target):
        if not isinstance(target, FunctionCallNode):
            self.reject("unsupported_local_value", target)
        if self.mutation.name not in {"avg_to_max", "min_to_max", "max_to_min",
                                     "count_to_count_distinct", "count_distinct_to_count",
                                     "sum_to_sum_distinct", "sum_distinct_to_sum"}:
            self.reject("unsupported_local_value", target)

    def query_local(self, query, state):
        self.guard_query(query)
        if self.mutation.name != "remove_distinct":
            self.reject("unsupported_query_local_mutation", query)
        return replace(state, domain="relation", alignment="identical_values",
                       excluded_columns=self.windows.outputs(query))
