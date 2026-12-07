"""Geometry literal helpers for configurable DDL/DML generation."""

import random


def _random_point():
    return random.randint(-100, 100), random.randint(-100, 100)


def _random_bbox():
    x1, y1 = _random_point()
    x2, y2 = _random_point()
    min_x, max_x = sorted((x1, x2))
    min_y, max_y = sorted((y1, y2))
    if min_x == max_x:
        max_x += 1
    if min_y == max_y:
        max_y += 1
    return min_x, min_y, max_x, max_y


def create_geometry_wkt(geom_type: str) -> str:
    geom_type = geom_type.upper()
    if geom_type == "POINT":
        x, y = _random_point()
        return f"POINT({x} {y})"
    if geom_type == "LINESTRING":
        points = [_random_point() for _ in range(3)]
        return "LINESTRING(" + ", ".join([f"{x} {y}" for x, y in points]) + ")"
    if geom_type == "POLYGON":
        min_x, min_y, max_x, max_y = _random_bbox()
        points = [
            (min_x, min_y),
            (max_x, min_y),
            (max_x, max_y),
            (min_x, max_y),
            (min_x, min_y),
        ]
        return "POLYGON((" + ", ".join([f"{x} {y}" for x, y in points]) + "))"
    if geom_type == "MULTIPOINT":
        points = [_random_point() for _ in range(3)]
        return "MULTIPOINT(" + ", ".join([f"({x} {y})" for x, y in points]) + ")"
    if geom_type == "MULTILINESTRING":
        line1 = [_random_point() for _ in range(2)]
        line2 = [_random_point() for _ in range(2)]
        return (
            "MULTILINESTRING(("
            + ", ".join([f"{x} {y}" for x, y in line1])
            + "),("
            + ", ".join([f"{x} {y}" for x, y in line2])
            + "))"
        )
    if geom_type == "MULTIPOLYGON":
        min_x, min_y, max_x, max_y = _random_bbox()
        poly1 = [
            (min_x, min_y),
            (max_x, min_y),
            (max_x, max_y),
            (min_x, max_y),
            (min_x, min_y),
        ]
        min_x2, min_y2, max_x2, max_y2 = _random_bbox()
        poly2 = [
            (min_x2, min_y2),
            (max_x2, min_y2),
            (max_x2, max_y2),
            (min_x2, max_y2),
            (min_x2, min_y2),
        ]
        p1 = ", ".join([f"{x} {y}" for x, y in poly1])
        p2 = ", ".join([f"{x} {y}" for x, y in poly2])
        return "MULTIPOLYGON(((" + p1 + ")),((" + p2 + ")))"
    if geom_type == "GEOMETRYCOLLECTION":
        return (
            "GEOMETRYCOLLECTION("
            + create_geometry_wkt("POINT")
            + ","
            + create_geometry_wkt("LINESTRING")
            + ")"
        )
    return create_geometry_wkt("POINT")
