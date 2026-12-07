"""SQL function metadata used by configurable SQL generation."""

from typing import List

from data_structures.function import Function


def create_sample_functions() -> List[Function]:
    """Create sample functions based on the MySQL 8.4 aggregate function specification."""
    #Get the current database dialect
    from data_structures.db_dialect import DBDialectFactory
    current_dialect = DBDialectFactory.get_current_dialect()
    
    #Set the maximum number of parameters for the lag and lead functions according to the dialect
    lag_max_params = 3
    lead_max_params = 3
    if current_dialect.name == "MARIADB":
        lag_max_params = 2
        lead_max_params = 2
    
    functions = [
        #Aggregate functions - based on official MySQL 8.4 documentation
        #Basic Aggregation Functions
        Function("COUNT", 1, 1, ["any"], "INT", "aggregate"),
        Function("COUNT_DISTINCT", 1, 1, ["any"], "INT", "aggregate"),
        #Sum return type: return decimal for exact value parameter, return double for approximate value parameter
        Function("SUM", 1, 1, ["numeric"], "numeric", "aggregate"),
        Function("SUM_DISTINCT", 1, 1, ["numeric"], "numeric", "aggregate"),
        #AVG return type: return decimal for exact value parameter, return double for approximate value parameter
        Function("AVG", 1, 1, ["numeric"], "numeric", "aggregate"),
        #Max/min accepts various types of parameters
        Function("MAX", 1, 1, ["any"], "any", "aggregate"),
        Function("MIN", 1, 1, ["any"], "any", "aggregate"),
        
        #Bit-operation aggregate function - supports binary strings and numeric types
        Function("BIT_AND", 1, 1, ["numeric"], "numeric", "aggregate"),
        Function("BIT_OR", 1, 1, ["numeric"], "numeric", "aggregate"),
        Function("BIT_XOR", 1, 1, ["numeric"], "numeric", "aggregate"),
        
        #String aggregation function - group_concat supports multiple parameters and various types
        Function("GROUP_CONCAT", 1, None, ["any"], "string", "aggregate"),
        
        #Statistical Analysis Aggregation Function - Logarithmic Value Parameter Returns double Value
        Function("STD", 1, 1, ["numeric"], "DOUBLE", "aggregate"),
        Function("STDDEV", 1, 1, ["numeric"], "DOUBLE", "aggregate"),
        Function("STDDEV_POP", 1, 1, ["numeric"], "DOUBLE", "aggregate"),
        Function("STDDEV_SAMP", 1, 1, ["numeric"], "DOUBLE", "aggregate"),
        Function("VARIANCE", 1, 1, ["numeric"], "DOUBLE", "aggregate"),
        #Function("VAR_POP", 1, 1, ["numeric"], "DOUBLE", "aggregate"),
        Function("VAR_SAMP", 1, 1, ["numeric"], "DOUBLE", "aggregate"),
        
        #JSON aggregate function
        Function("JSON_ARRAYAGG", 1, 1, ["string"], "json", "aggregate"),
        Function("JSON_OBJECTAGG", 2, 2, ["string", "string"], "json", "aggregate"),
        
        #Window Functions
        #Function("FIRST_VALUE", 1, 1, ["any"], "any", "window"),
        #Function("LAST_VALUE", 1, 1, ["any"], "any", "window"),

        #Scalar function
        #String function
        Function("CONCAT", 2, None, ["string", "string"], "string", "scalar"),
        Function("CONCAT_WS", 2, None, ["string", "string"], "string", "scalar"),
        Function("SUBSTRING", 2, 3, ["string", "numeric"], "string", "scalar"),
        Function("SUBSTRING_INDEX", 3, 3, ["string", "string", "numeric"], "string", "scalar"),
        Function("LEFT", 2, 2, ["string", "numeric"], "string", "scalar"),
        Function("RIGHT", 2, 2, ["string", "numeric"], "string", "scalar"),
        Function("TRIM", 1, 3, ["string"], "string", "scalar"),
        Function("LTRIM", 1, 1, ["string"], "string", "scalar"),
        Function("RTRIM", 1, 1, ["string"], "string", "scalar"),
        Function("LOWER", 1, 1, ["string"], "string", "scalar"),
        Function("UPPER", 1, 1, ["string"], "string", "scalar"),
        Function("LENGTH", 1, 1, ["string"], "INT", "scalar"),
        Function("CHAR_LENGTH", 1, 1, ["string"], "INT", "scalar"),
        Function("REPLACE", 3, 3, ["string", "string", "string"], "string", "scalar"),
        Function("REPEAT", 2, 2, ["string", "numeric"], "string", "scalar"),
        Function("REVERSE", 1, 1, ["string"], "string", "scalar"),
        #Function("SPLIT_STR", 3, 3, ["string", "string", "numeric"], "string", "scalar"),
        
        #Math function
        Function("ABS", 1, 1, ["numeric"], "numeric", "scalar"),
        Function("ROUND", 1, 2, ["numeric"], "numeric", "scalar"),
        Function("CEIL", 1, 1, ["numeric"], "numeric", "scalar"),
        Function("CEILING", 1, 1, ["numeric"], "numeric", "scalar"),
        Function("FLOOR", 1, 1, ["numeric"], "numeric", "scalar"),
        Function("DEGREES", 1, 1, ["numeric"], "numeric", "scalar"),
        Function("MOD", 2, 2, ["numeric", "numeric"], "numeric", "scalar"),
        Function("DIV", 2, 2, ["numeric", "numeric"], "INT", "scalar"),
        Function("POWER", 2, 2, ["numeric", "numeric"], "DOUBLE", "scalar"),
        Function("SQRT", 1, 1, ["numeric"], "DOUBLE", "scalar"),
        Function("LOG", 1, 2, ["numeric"], "DOUBLE", "scalar"),
        Function("LOG10", 1, 1, ["numeric"], "DOUBLE", "scalar"),
        Function("LN", 1, 1, ["numeric"], "DOUBLE", "scalar"),
        Function("EXP", 1, 1, ["numeric"], "DOUBLE", "scalar"),
        Function("PI", 0, 0, [], "DOUBLE", "scalar"),
        
        # 
        Function("SIN", 1, 1, ["numeric"], "numeric", "scalar"),
        Function("COS", 1, 1, ["numeric"], "numeric", "scalar"),
        Function("TAN", 1, 1, ["numeric"], "numeric", "scalar"),
        Function("ASIN", 1, 1, ["numeric"], "numeric", "scalar"),
        Function("ACOS", 1, 1, ["numeric"], "numeric", "scalar"),
        Function("ATAN", 1, 2, ["numeric"], "numeric", "scalar"),
        Function("ATAN2", 2, 2, ["numeric", "numeric"], "numeric", "scalar"),
        
        #Time date function (keep deterministic function only)
        Function("YEAR", 1, 1, ["datetime"], "INT", "scalar"),
        Function("MONTH", 1, 1, ["datetime"], "INT", "scalar"),
        Function("DAY", 1, 1, ["datetime"], "INT", "scalar"),
        Function("DAYNAME", 1, 1, ["datetime"], "string", "scalar"),
        Function("DAYOFMONTH", 1, 1, ["datetime"], "INT", "scalar"),
        Function("DAYOFWEEK", 1, 1, ["datetime"], "INT", "scalar"),
        Function("DAYOFYEAR", 1, 1, ["datetime"], "INT", "scalar"),
        Function("HOUR", 1, 1, ["datetime"], "INT", "scalar"),
        Function("MINUTE", 1, 1, ["datetime"], "INT", "scalar"),
        Function("SECOND", 1, 1, ["datetime"], "INT", "scalar"),
        Function("DATE", 1, 1, ["datetime"], "date", "scalar"),
        Function("TIME", 1, 1, ["datetime"], "time", "scalar"),
        #Function("DATETIME", 1, 1, ["numeric"], "datetime", "scalar"),
        Function("DATE_ADD", 3, 3, ["datetime", "string", "numeric"], "datetime", "scalar"),
        Function("DATE_SUB", 3, 3, ["datetime", "string", "numeric"], "datetime", "scalar"),
        Function("ADDDATE", 2, 3, ["datetime", "numeric"], "datetime", "scalar"),
        Function("SUBDATE", 2, 3, ["datetime", "numeric"], "datetime", "scalar"),
        Function("DATEDIFF", 2, 2, ["date", "date"], "INT", "scalar"),
        Function("TIMEDIFF", 2, 2, ["datetime", "datetime"], "time", "scalar"),
        Function("TIMESTAMPDIFF", 3, 3, ["string", "datetime", "datetime"], "INT", "scalar"),
        Function("DATE_FORMAT", 2, 2, ["datetime", "string"], "string", "scalar", format_string_required=True),
        Function("STR_TO_DATE", 2, 2, ["string", "string"], "datetime", "scalar", format_string_required=True),
        
        #Type conversion function
        Function("CAST", 2, 2, ["any", "string"], "any", "scalar"),
        Function("CONVERT", 2, 2, ["any", "string"], "any", "scalar"),
        
        #Conditional Functions
        Function("IF", 3, 3, ["any", "any", "any"], "any", "scalar"),
        Function("IFNULL", 2, 2, ["any", "any"], "string", "scalar"),
        Function("NULLIF", 2, 2, ["any", "any"], "string", "scalar"),
        
        #JSON function
        Function("JSON_ARRAY", 0, None, [], "json", "scalar"),
        Function("JSON_OBJECT", 2, 2, ["string", "any"], "json", "scalar"),
        Function("JSON_EXTRACT", 2, None, ["json", "string"], "json", "scalar"),
        Function("JSON_VALUE", 2, 2, ["json", "string"], "any", "scalar"),
        Function("JSON_SET", 3, None, ["json", "string", "any"], "json", "scalar"),
        Function("JSON_INSERT", 3, None, ["json", "string", "any"], "json", "scalar"),
        Function("JSON_REPLACE", 3, None, ["json", "string", "any"], "json", "scalar"),
        Function("JSON_REMOVE", 2, None, ["json", "string"], "json", "scalar"),
        
        #Coordinate
        Function("POINT", 2, 2, ["numeric", "numeric"], "binary", "scalar"),
        
        # ST functions
        Function("ST_Area", 1, 1, ["binary"], "DOUBLE", "scalar"),
        Function("ST_AsBinary", 1, 2, ["binary", "numeric"], "string", "scalar"),
        Function("ST_AsGeoJSON", 1, 3, ["binary", "numeric", "numeric"], "string", "scalar"),
        Function("ST_AsText", 1, 2, ["binary", "numeric"], "string", "scalar"),
        Function("ST_AsWKB", 1, 2, ["binary", "numeric"], "string", "scalar"),
        Function("ST_AsWKT", 1, 2, ["binary", "numeric"], "string", "scalar"),
        Function("ST_Buffer", 2, 5, ["binary", "numeric", "string", "string", "string"], "binary", "scalar"),
        Function("ST_Buffer_Strategy", 1, 2, ["string", "numeric"], "string", "scalar"),
        Function("ST_Centroid", 1, 1, ["binary"], "binary", "scalar"),
        Function("ST_Collect", 1, 1, ["binary"], "binary", "aggregate"),
        Function("ST_Contains", 2, 2, ["binary", "binary"], "INT", "scalar"),
        Function("ST_ConvexHull", 1, 1, ["binary"], "binary", "scalar"),
        Function("ST_Crosses", 2, 2, ["binary", "binary"], "INT", "scalar"),
        Function("ST_Difference", 2, 2, ["binary", "binary"], "binary", "scalar"),
        Function("ST_Dimension", 1, 1, ["binary"], "INT", "scalar"),
        Function("ST_Disjoint", 2, 2, ["binary", "binary"], "INT", "scalar"),
        Function("ST_Distance", 2, 3, ["binary", "binary", "string"], "DOUBLE", "scalar"),
        Function("ST_Distance_Sphere", 2, 3, ["binary", "binary", "numeric"], "DOUBLE", "scalar"),
        Function("ST_EndPoint", 1, 1, ["binary"], "binary", "scalar"),
        Function("ST_Envelope", 1, 1, ["binary"], "binary", "scalar"),
        Function("ST_Equals", 2, 2, ["binary", "binary"], "INT", "scalar"),
        Function("ST_ExteriorRing", 1, 1, ["binary"], "binary", "scalar"),
        Function("ST_FrechetDistance", 2, 3, ["binary", "binary", "numeric"], "DOUBLE", "scalar"),
        Function("ST_GeoHash", 3, 3, ["numeric", "numeric", "numeric"], "string", "scalar"),
        Function("ST_GeomCollFromText", 1, 3, ["string", "numeric", "numeric"], "binary", "scalar"),
        Function("ST_GeomCollFromTxt", 1, 3, ["string", "numeric", "numeric"], "binary", "scalar"),
        Function("ST_GeomCollFromWKB", 1, 3, ["binary", "numeric", "numeric"], "binary", "scalar"),
        Function("ST_GeomFromGeoJSON", 1, 3, ["json", "numeric", "numeric"], "binary", "scalar"),
        Function("ST_GeomFromText", 1, 3, ["string", "numeric", "numeric"], "binary", "scalar"),
        Function("ST_GeomFromWKB", 1, 3, ["binary", "numeric", "numeric"], "binary", "scalar"),
        Function("ST_GeometryCollectionFromText", 1, 3, ["string", "numeric", "numeric"], "binary", "scalar"),
        Function("ST_GeometryCollectionFromWKB", 1, 3, ["binary", "numeric", "numeric"], "binary", "scalar"),
        Function("ST_GeometryFromText", 1, 3, ["string", "numeric", "numeric"], "binary", "scalar"),
        Function("ST_GeometryFromWKB", 1, 3, ["binary", "numeric", "numeric"], "binary", "scalar"),
        Function("ST_GeometryN", 2, 2, ["binary", "numeric"], "binary", "scalar"),
        Function("ST_GeometryType", 1, 1, ["binary"], "string", "scalar"),
        Function("ST_HausdorffDistance", 2, 3, ["binary", "binary", "numeric"], "DOUBLE", "scalar"),
        Function("ST_InteriorRingN", 2, 2, ["binary", "numeric"], "binary", "scalar"),
        Function("ST_Intersection", 2, 2, ["binary", "binary"], "binary", "scalar"),
        Function("ST_Intersects", 2, 2, ["binary", "binary"], "INT", "scalar"),
        Function("ST_IsClosed", 1, 1, ["binary"], "INT", "scalar"),
        Function("ST_IsEmpty", 1, 1, ["binary"], "INT", "scalar"),
        Function("ST_IsSimple", 1, 1, ["binary"], "INT", "scalar"),
        Function("ST_IsValid", 1, 1, ["binary"], "INT", "scalar"),
        Function("ST_IsValidDetail", 1, 1, ["binary"], "json", "scalar"),
        Function("ST_LatFromGeoHash", 1, 1, ["string"], "DOUBLE", "scalar"),
        Function("ST_Latitude", 1, 2, ["binary", "numeric"], "DOUBLE", "scalar"),
        Function("ST_Length", 1, 2, ["binary", "string"], "DOUBLE", "scalar"),
        Function("ST_LineFromText", 1, 3, ["string", "numeric", "numeric"], "binary", "scalar"),
        Function("ST_LineFromWKB", 1, 3, ["binary", "numeric", "numeric"], "binary", "scalar"),
        Function("ST_LineInterpolatePoint", 2, 2, ["binary", "numeric"], "binary", "scalar"),
        Function("ST_LineInterpolatePoints", 2, 2, ["binary", "numeric"], "binary", "scalar"),
        Function("ST_LineStringFromText", 1, 3, ["string", "numeric", "numeric"], "binary", "scalar"),
        Function("ST_LineStringFromWKB", 1, 3, ["binary", "numeric", "numeric"], "binary", "scalar"),
        Function("ST_LongFromGeoHash", 1, 1, ["string"], "DOUBLE", "scalar"),
        Function("ST_Longitude", 1, 2, ["binary", "numeric"], "DOUBLE", "scalar"),
        Function("ST_MLineFromText", 1, 3, ["string", "numeric", "numeric"], "binary", "scalar"),
        Function("ST_MLineFromWKB", 1, 3, ["binary", "numeric", "numeric"], "binary", "scalar"),
        Function("ST_MPointFromText", 1, 3, ["string", "numeric", "numeric"], "binary", "scalar"),
        Function("ST_MPointFromWKB", 1, 3, ["binary", "numeric", "numeric"], "binary", "scalar"),
        Function("ST_MPolyFromText", 1, 3, ["string", "numeric", "numeric"], "binary", "scalar"),
        Function("ST_MPolyFromWKB", 1, 3, ["binary", "numeric", "numeric"], "binary", "scalar"),
        Function("ST_MakeEnvelope", 2, 2, ["binary", "binary"], "binary", "scalar"),
        Function("ST_MultiLineStringFromText", 1, 3, ["string", "numeric", "numeric"], "binary", "scalar"),
        Function("ST_MultiLineStringFromWKB", 1, 3, ["binary", "numeric", "numeric"], "binary", "scalar"),
        Function("ST_MultiPointFromText", 1, 3, ["string", "numeric", "numeric"], "binary", "scalar"),
        Function("ST_MultiPointFromWKB", 1, 3, ["binary", "numeric", "numeric"], "binary", "scalar"),
        Function("ST_MultiPolygonFromText", 1, 3, ["string", "numeric", "numeric"], "binary", "scalar"),
        Function("ST_MultiPolygonFromWKB", 1, 3, ["binary", "numeric", "numeric"], "binary", "scalar"),
        Function("ST_NumGeometries", 1, 1, ["binary"], "INT", "scalar"),
        Function("ST_NumInteriorRing", 1, 1, ["binary"], "INT", "scalar"),
        Function("ST_NumInteriorRings", 1, 1, ["binary"], "INT", "scalar"),
        Function("ST_NumPoints", 1, 1, ["binary"], "INT", "scalar"),
        Function("ST_Overlaps", 2, 2, ["binary", "binary"], "INT", "scalar"),
        Function("ST_PointAtDistance", 2, 2, ["binary", "numeric"], "binary", "scalar"),
        Function("ST_PointFromGeoHash", 2, 2, ["string", "numeric"], "binary", "scalar"),
        Function("ST_PointFromText", 1, 3, ["string", "numeric", "numeric"], "binary", "scalar"),
        Function("ST_PointFromWKB", 1, 3, ["binary", "numeric", "numeric"], "binary", "scalar"),
        Function("ST_PointN", 2, 2, ["binary", "numeric"], "binary", "scalar"),
        Function("ST_PolyFromText", 1, 3, ["string", "numeric", "numeric"], "binary", "scalar"),
        Function("ST_PolyFromWKB", 1, 3, ["binary", "numeric", "numeric"], "binary", "scalar"),
        Function("ST_PolygonFromText", 1, 2, ["string", "numeric"], "binary", "scalar"),
        Function("ST_PolygonFromWKB", 1, 2, ["binary", "numeric"], "binary", "scalar"),
        Function("ST_SRID", 1, 2, ["binary", "numeric"], "any", "scalar"),
        Function("ST_Simplify", 2, 2, ["binary", "numeric"], "binary", "scalar"),
        Function("ST_StartPoint", 1, 1, ["binary"], "binary", "scalar"),
        Function("ST_SwapXY", 1, 1, ["binary"], "binary", "scalar"),
        Function("ST_SymDifference", 2, 2, ["binary", "binary"], "binary", "scalar"),
        Function("ST_Touches", 2, 2, ["binary", "binary"], "INT", "scalar"),
        Function("ST_Transform", 2, 2, ["binary", "numeric"], "binary", "scalar"),
        Function("ST_Union", 2, 2, ["binary", "binary"], "binary", "scalar"),
        Function("ST_Validate", 1, 1, ["binary"], "string", "scalar"),
        Function("ST_Within", 2, 2, ["binary", "binary"], "INT", "scalar"),
        Function("ST_X", 1, 2, ["binary", "numeric"], "DOUBLE", "scalar"),
        Function("ST_Y", 1, 2, ["binary", "numeric"], "DOUBLE", "scalar"),

        
        #System functions (only deterministic functions are retained)
        Function("DATABASE", 0, 0, [], "string", "scalar"),
        Function("SCHEMA", 0, 0, [], "string", "scalar"),
        Function("VERSION", 0, 0, [], "string", "scalar"),
        
        #Other scalar functions
        Function("MD5", 1, 1, ["string"], "string", "scalar"),
        Function("SHA1", 1, 1, ["string"], "string", "scalar"),
        Function("SHA2", 2, 2, ["string", "numeric"], "string", "scalar"),
        
        #Window Functions
        Function("ROW_NUMBER", 0, 0, [], "INT", "window"),
        Function("RANK", 0, 0, [], "INT", "window"),
        Function("DENSE_RANK", 0, 0, [], "INT", "window"),
        Function("NTILE", 1, 1, ["numeric"], "INT", "window"),
        Function("CUME_DIST", 0, 0, [], "DOUBLE", "window"),
        Function("PERCENT_RANK", 0, 0, [], "DOUBLE", "window"),
        Function("LAG", 1, lag_max_params, ["any"], "any", "window"),
        Function("LEAD", 1, lead_max_params, ["any", "numeric", "any"], "any", "window"),
        Function("NTH_VALUE", 2, 2, ["any", "numeric"], "any", "window"),
        Function("FIRST_VALUE", 1, 1, ["any"], "any", "window"),
        Function("LAST_VALUE", 1, 1, ["any"], "any", "window"),
        
    ]
    unsupported_functions = current_dialect.capabilities.unsupported_functions
    if unsupported_functions:
        exact_unsupported = {
            name for name in unsupported_functions if not name.endswith("*")
        }
        prefix_unsupported = [
            name[:-1] for name in unsupported_functions if name.endswith("*")
        ]
        functions = [
            function
            for function in functions
            if function.name not in exact_unsupported
            and not any(function.name.startswith(prefix) for prefix in prefix_unsupported)
        ]
    function_mapper = getattr(current_dialect, "functions", None)
    if function_mapper is not None:
        functions = [
            function for function in functions
            if function_mapper.is_supported(function.name)
        ]
    return functions
