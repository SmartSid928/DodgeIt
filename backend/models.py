from sqlalchemy import (
    DateTime,
    Float,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.orm import mapped_column
from geoalchemy2 import Geometry

from database import Base


class RoadReport(Base):
    __tablename__ = "road_reports"

    # Unique report ID
    id = mapped_column(
        Integer,
        primary_key=True,
        index=True,
    )

    # Type of road issue
    category = mapped_column(
        String(50),
        nullable=False,
    )

    # Low, Medium or High
    severity = mapped_column(
        String(20),
        nullable=False,
    )

    # Additional information
    description = mapped_column(
        Text,
        nullable=True,
    )

    # GPS coordinates
    latitude = mapped_column(
        Float,
        nullable=False,
    )

    longitude = mapped_column(
        Float,
        nullable=False,
    )

    # PostGIS geographical point: longitude, latitude
    location = mapped_column(
        Geometry(
            geometry_type="POINT",
            srid=4326,
            spatial_index=True,
        ),
        nullable=False,
    )

    # Image file reference
    image_path = mapped_column(
        String(500),
        nullable=True,
    )

    # Report status
    status = mapped_column(
        String(30),
        nullable=False,
        default="pending",
        server_default="pending",
    )

    # Automatically recorded submission time
    created_at = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
