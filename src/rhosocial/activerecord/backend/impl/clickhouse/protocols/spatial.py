# src/rhosocial/activerecord/backend/impl/clickhouse/protocols/spatial.py
"""ClickHouse spatial data type protocol.

Split out of the former single-module ``clickhouse/protocols.py``; one
concern per module so the protocol surface stays legible.
"""

from typing import Protocol, runtime_checkable, Tuple, TYPE_CHECKING

if TYPE_CHECKING:
    from ..expression.functions.spatial import (
        ClickHouseCreateSpatialIndexStatement,
        ClickHouseSpatialLiteralExpression,
        ClickHouseSTAsGeoJSONExpression,
        ClickHouseSTAsTextExpression,
        ClickHouseSTContainsExpression,
        ClickHouseSTDistanceExpression,
        ClickHouseSTGeomFromTextExpression,
        ClickHouseSTGeomFromWKBExpression,
        ClickHouseSTWithinExpression,
    )

@runtime_checkable
class ClickHouseSpatialSupport(Protocol):
    """ClickHouse spatial data type protocol.

    Feature Source: ClickHouse 5.7+ with InnoDB, all versions with MyISAM

    ClickHouse spatial features:
    - SPATIAL data types: GEOMETRY, POINT, LINESTRING, POLYGON, etc.
    - Spatial indexes (only for MyISAM with NOT NULL)
    - SPATIAL KEY/MULTIPLE KEY for indexes

    Official Documentation:
    - Spatial Data Types: https://dev.clickhouse.com/doc/refman/8.0/en/spatial-type.html

    Version Requirements:
    - Basic spatial types: ClickHouse 5.7+ (InnoDB), all versions (MyISAM)
    - Spatial index restrictions: ClickHouse 5.7.5+ for correct SRID handling
    """

    def supports_spatial_index(self) -> bool:
        """Whether SPATIAL index is supported."""
        ...

    def supports_geojson(self) -> bool:
        """Whether GeoJSON functions (ST_AsGeoJSON) are supported (ClickHouse 5.7+)."""
        ...

    def supports_geometry_type(self) -> bool:
        """Whether GEOMETRY type is supported."""
        ...

    def supports_point_type(self) -> bool:
        """Whether POINT type is supported."""
        ...

    def supports_curve_type(self) -> bool:
        """Whether curve types (LINESTRING, MULTILINESTRING) are supported."""
        ...

    def supports_surface_type(self) -> bool:
        """Whether surface types (POLYGON, MULTIPOLYGON) are supported."""
        ...

    def supports_geometry_collection_type(self) -> bool:
        """Whether GEOMETRYCOLLECTION is supported."""
        ...

    def format_spatial_literal_expression(self, expr: "ClickHouseSpatialLiteralExpression") -> Tuple[str, tuple]:
        """Format spatial literal from WKT."""
        ...

    def format_st_geom_from_text_expression(self, expr: "ClickHouseSTGeomFromTextExpression") -> Tuple[str, tuple]:
        """Format ST_GeomFromText function call."""
        ...

    def format_st_geom_from_wkb_expression(self, expr: "ClickHouseSTGeomFromWKBExpression") -> Tuple[str, tuple]:
        """Format ST_GeomFromWKB function call."""
        ...

    def format_st_as_text_expression(self, expr: "ClickHouseSTAsTextExpression") -> Tuple[str, tuple]:
        """Format ST_AsText function call."""
        ...

    def format_st_as_geo_json_expression(self, expr: "ClickHouseSTAsGeoJSONExpression") -> Tuple[str, tuple]:
        """Format ST_AsGeoJSON function call."""
        ...

    def format_st_distance_expression(self, expr: "ClickHouseSTDistanceExpression") -> Tuple[str, tuple]:
        """Format ST_Distance function call."""
        ...

    def format_st_within_expression(self, expr: "ClickHouseSTWithinExpression") -> Tuple[str, tuple]:
        """Format ST_Within function call."""
        ...

    def format_st_contains_expression(self, expr: "ClickHouseSTContainsExpression") -> Tuple[str, tuple]:
        """Format ST_Contains function call."""
        ...

    def format_create_spatial_index_statement(self, expr: "ClickHouseCreateSpatialIndexStatement") -> Tuple[str, tuple]:
        """Format CREATE SPATIAL INDEX statement."""
        ...
