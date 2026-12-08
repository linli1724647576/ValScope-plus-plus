"""Transfer rules for expressions."""
from __future__ import annotations
from dataclasses import replace
from ..semantic.groups import edge_role
from ..models import Requirement
from ..semantic.output_lineage import is_window
from ..context import AnalysisContext

class ExpressionRules(AnalysisContext):
    def arithmetic_sign(self, parent, child):
        op = parent.operator
        if len(parent.children) == 1 and op in {"+", "-"}:
            return 1 if op == "+" else -1
        if len(parent.children) != 2:
            self.reject("unsupported_arithmetic", parent)
        if op == "+":
            return 1
        if op == "-":
            return 1 if child is parent.left else -1
        if op == "*" or (op == "/" and child is parent.left):
            other = parent.right if child is parent.left else parent.left
            facts = self.proof.facts(other)
            if op == "*" and facts.lower == facts.upper == 0:
                return 0
            if facts.lower is not None and (facts.lower > 0 or op == "*" and facts.lower >= 0):
                self.requirements.append(Requirement("positive" if op == "/" else "nonnegative",
                                                     "other operand", "proved"))
                return 1
            if facts.upper is not None and (facts.upper < 0 or op == "*" and facts.upper <= 0):
                self.requirements.append(Requirement("negative" if op == "/" else "nonpositive",
                                                     "other operand", "proved"))
                return -1
            self.reject("unproved_multiplier_sign", parent,
                        requirements=(Requirement("known_sign", "other operand", "unknown"),))
        self.reject("unsupported_arithmetic", parent)

    def function_sign(self, parent, child):
        name = parent.name.upper()
        if is_window(parent):
            # Its entire output column will be omitted, including wrappers.
            return 0
        if name in {"SUM", "AVG", "MIN", "MAX"} and not parent.distinct:
            self.require(child, "nonnull", "changed aggregate argument", parent)
            return 1
        if name == "COUNT" and not parent.distinct:
            self.require(child, "nonnull", "changed COUNT argument", parent)
            return 0
        if name in {"CEIL", "CEILING", "FLOOR"}:
            return 1
        if name == "SQRT" and len(parent.arguments) == 1:
            self.require(child, "nonnegative", "SQRT argument", parent)
            return 1
        if name == "ABS":
            facts = self.proof.facts(child)
            if facts.lower is not None and facts.lower >= 0:
                self.require(child, "nonnegative", "ABS argument", parent)
                return 1
            if facts.upper is not None and facts.upper <= 0:
                self.require(child, "nonpositive", "ABS argument", parent)
                return -1
        self.reject("unsupported_function:" + name, parent)

    def arithmetic(self, parent, child, state):
        role = edge_role(parent, child)
        if state.domain != "scalar":
            self.reject("unsupported_arithmetic_input", parent, role)
        sign = self.arithmetic_sign(parent, child)
        return replace(state, value_direction=(state.value_direction * sign
                       if state.value_direction is not None and sign else None))

    def function(self, parent, child, state):
        role = edge_role(parent, child)
        if state.domain != "scalar" or state.set_direction is not None:
            self.reject("unsupported_function_input", parent, role)
        sign = self.function_sign(parent, child)
        return replace(state, value_direction=(state.value_direction * sign
                       if state.value_direction is not None and sign else None))
