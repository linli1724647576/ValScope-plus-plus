"""Public propagation facade; each call owns an isolated analysis engine."""
from .proof.context import ProofContext
from .proof.schema import SchemaFacts
from .semantic.groups import GroupIndex
from .engine import AnalysisEngine

class PropagationAnalyzer:
    """Stateless facade; each analysis owns its group index and trace.

    Trusted facts are static schema/domain facts, never inferred from the
    original query result.
    """

    def __init__(self, *, facts=None, schema=None):
        self.proof = ProofContext(facts)
        self.schema = schema if isinstance(schema, SchemaFacts) else SchemaFacts(schema or ())

    def with_schema(self, columns):
        return PropagationAnalyzer(facts=self.proof.columns, schema=columns)

    def groups(self, mutation):
        return tuple(GroupIndex(mutation.original_ast).groups.values())

    def analyze(self, mutation):
        return AnalysisEngine(mutation, self.proof, self.schema).run()

