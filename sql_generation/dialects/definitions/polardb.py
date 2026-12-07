"""PolarDB dialect definition."""

from ..base import Dialect
from ..capabilities import DialectCapabilities
from ..renderers.polardb import PolarDBRenderer
from ..rewriters.polardb import PolarDBRewriter
from ..functions.polardb import PolarDBFunctionMapper
from ..connectors.polardb import PolarDBConnector


class PolarDBDialect(Dialect):
    def __init__(self):
        from ..parsing.parsers.polardb import PolarDBParser

        super().__init__(
            name="POLARDB",
            renderer=PolarDBRenderer(),
            rewriter=PolarDBRewriter(),
            capabilities=DialectCapabilities(
                supports_foreign_keys=False,
                supports_subqueries_in_join=False,
                supports_subqueries_in_join_condition=False,
                supports_share_lock_mode=True,
                supports_except_operator=False,
                supports_intersect_operator=False,
                unsupported_functions={
                    "JSON_VALUE",
                    "ST_Collect",
                    "ST_FrechetDistance",
                    "ST_Buffer_Strategy",
                    "ST_AsWKT",
                    "ST_AsText",
                    "ST_GeomFromText",
                    "ST_GeometryCollectionFromText",
                    "ST_HausdorffDistance",
                    "ST_IsValidDetail",
                    "ST_Latitude",
                    "ST_LineInterpolatePoint",
                    "ST_LineInterpolatePoints",
                    "ST_Longitude",
                    "ST_PointFromText",
                    "ST_PointAtDistance",
                    "ST_PolygonFromText",
                    "ST_SwapXY",
                    "ST_Transform",
                },
            ),
            parser=PolarDBParser(),
            functions=PolarDBFunctionMapper(),
            connector=PolarDBConnector(),
        )

