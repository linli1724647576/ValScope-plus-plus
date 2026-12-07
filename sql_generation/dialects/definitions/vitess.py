"""Vitess dialect definition."""

from ..base import Dialect
from ..capabilities import DialectCapabilities
from ..connectors.vitess import VitessConnector
from ..functions.vitess import VitessFunctionMapper
from ..renderers.vitess import VitessRenderer
from ..rewriters.vitess import VitessRewriter


class VitessDialect(Dialect):
    def __init__(self):
        from ..parsing.parsers.vitess import VitessParser

        unsupported = {"ST_IsValidDetail"}
        super().__init__(
            name="VITESS",
            parser=VitessParser(),
            renderer=VitessRenderer(),
            rewriter=VitessRewriter(),
            functions=VitessFunctionMapper(),
            connector=VitessConnector(),
            capabilities=DialectCapabilities(
                supports_temporary_table_as=False,
                supports_foreign_keys=True,
                supports_quantified_subqueries=False,
                supports_share_lock_mode=True,
                supports_except_operator=False,
                supports_intersect_operator=False,
                unsupported_functions=unsupported,
            ),
        )
