"""MariaDB dialect definition."""

from ..base import Dialect
from ..capabilities import DialectCapabilities
from ..renderers.mariadb import MariaDBRenderer
from ..rewriters.mariadb import MariaDBRewriter
from ..functions.mariadb import MariaDBFunctionMapper
from ..connectors.mariadb import MariaDBConnector


class MariaDBDialect(Dialect):
    def __init__(self):
        from ..parsing.parsers.mariadb import MariaDBParser

        super().__init__(
            name="MARIADB",
            renderer=MariaDBRenderer(),
            rewriter=MariaDBRewriter(),
            capabilities=DialectCapabilities(
                supports_share_lock_mode=True,
                supports_native_json=False,
                supports_math_equivalence_transformations=False,
                # INTERSECT/EXCEPT require MariaDB 10.3 or later.
                supports_except_operator=True,
                supports_intersect_operator=True,
                unsupported_functions={
                    "ST_IsValidDetail",
                    "ST_Buffer_Strategy",
                    "ST_GeomCollFromText",
                    "ST_GeomCollFromTxt",
                    "ST_HausdorffDistance",
                    "ST_Latitude",
                    "ST_LineInterpolatePoints",
                    "ST_LineInterpolatePoint",
                    "ST_MakeEnvelope",
                    "ST_NumInteriorRing",
                    "ST_NumInteriorRings",
                    "ST_PointAtDistance",
                    "ST_SwapXY",
                    "ST_Transform",
                    "ST_Validate",
                    "ST_FrechetDistance",
                    "ST_Longitude",
                },
            ),
            parser=MariaDBParser(),
            functions=MariaDBFunctionMapper(),
            connector=MariaDBConnector(),
        )

