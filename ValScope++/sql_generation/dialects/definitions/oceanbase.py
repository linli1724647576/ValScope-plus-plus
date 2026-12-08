"""OceanBase dialect definition."""

from ..base import Dialect
from ..capabilities import DialectCapabilities
from ..renderers.oceanbase import OceanBaseRenderer
from ..rewriters.oceanbase import OceanBaseRewriter
from ..functions.oceanbase import OceanBaseFunctionMapper
from ..connectors.oceanbase import OceanBaseConnector


class OceanBaseDialect(Dialect):
    def __init__(self):
        from ..parsing.parsers.oceanbase import OceanBaseParser

        super().__init__(
            name="OCEANBASE",
            renderer=OceanBaseRenderer(),
            rewriter=OceanBaseRewriter(),
            capabilities=DialectCapabilities(
                supports_share_lock_mode=True,
                supports_except_operator=False,
                supports_intersect_operator=False,
                unsupported_functions={"ST_IsValidDetail", "ST_Buffer_Strategy"},
            ),
            parser=OceanBaseParser(),
            functions=OceanBaseFunctionMapper(),
            connector=OceanBaseConnector(),
        )

