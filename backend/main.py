import logging
from contextlib import asynccontextmanager
from io import BytesIO
from pathlib import Path
from typing import Optional
from uuid import uuid4

from fastapi import (
    FastAPI,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from PIL import Image, UnidentifiedImageError

from sqlalchemy import select
from sqlalchemy.orm import Session

from geoalchemy2.elements import WKTElement

from database import Base, engine, get_db
from models import RoadReport
from schemas import RoadReportResponse


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Folder for uploaded report photographs
UPLOAD_DIR = Path(__file__).resolve().parent / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

MAX_IMAGE_SIZE = 5 * 1024 * 1024  # 5 MB

IMAGE_FORMATS = {
    "JPEG": ".jpg",
    "PNG": ".png",
    "WEBP": ".webp",
}

ALLOWED_CATEGORIES = {
    "Pothole",
    "Damaged Road",
    "Waterlogging",
    "Road Blockage",
    "Accident-prone Area",
    "Other",
}

ALLOWED_SEVERITIES = {
    "Low",
    "Medium",
    "High",
}


# Initialize database tables
@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    logger.info("DodgeIt database initialized.")
    yield


app = FastAPI(
    title="DodgeIt API",
    description="Road condition monitoring and pothole mapping API",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Make uploaded photographs accessible through /uploads
app.mount(
    "/uploads",
    StaticFiles(directory=str(UPLOAD_DIR)),
    name="uploads",
)


# Validate category and severity
def validate_choice(value: str, allowed: set[str], field: str) -> str:
    value = value.strip()

    for option in allowed:
        if value.casefold() == option.casefold():
            return option

    raise HTTPException(
        status_code=422,
        detail=f"Invalid {field}. Allowed values: {sorted(allowed)}",
    )


# Convert database report into API response
def report_to_dict(report: RoadReport, request: Request):
    image_url = None

    if report.image_path:
        filename = Path(report.image_path).name
        image_url = (
            str(request.base_url).rstrip("/")
            + f"/uploads/{filename}"
        )

    return {
        "id": report.id,
        "category": report.category,
        "severity": report.severity,
        "description": report.description,
        "latitude": report.latitude,
        "longitude": report.longitude,
        "image_url": image_url,
        "status": report.status,
        "created_at": report.created_at,
    }


# Validate and save uploaded images
async def save_uploaded_image(
    image: Optional[UploadFile],
) -> tuple[Optional[str], Optional[Path]]:

    if image is None:
        return None, None

    contents = await image.read(MAX_IMAGE_SIZE + 1)
    await image.close()

    if not contents:
        raise HTTPException(
            status_code=400,
            detail="The uploaded image is empty.",
        )

    if len(contents) > MAX_IMAGE_SIZE:
        raise HTTPException(
            status_code=413,
            detail="Image must be 5 MB or smaller.",
        )

    try:
        with Image.open(BytesIO(contents)) as picture:
            image_format = picture.format
            picture.verify()

    except (
        UnidentifiedImageError,
        OSError,
        Image.DecompressionBombError,
    ):
        raise HTTPException(
            status_code=400,
            detail="Invalid or unsupported image.",
        )

    extension = IMAGE_FORMATS.get(image_format)

    if extension is None:
        raise HTTPException(
            status_code=400,
            detail="Only JPEG, PNG and WEBP images are accepted.",
        )

    filename = f"{uuid4().hex}{extension}"
    file_path = UPLOAD_DIR / filename

    file_path.write_bytes(contents)

    relative_path = f"uploads/{filename}"

    return relative_path, file_path


# HOME
@app.get("/")
def home():
    return {
        "message": "Welcome to DodgeIt API!",
        "status": "running",
    }


# DATABASE AND POSTGIS HEALTH CHECK
@app.get("/api/health")
def health_check():
    try:
        with engine.connect() as connection:
            connection.execute(select(1))

            postgis_version = connection.exec_driver_sql(
                "SELECT PostGIS_Full_Version()"
            ).scalar_one()

        return {
            "application": "DodgeIt",
            "backend": "online",
            "database": "connected",
            "postgis": "enabled",
            "postgis_version": postgis_version,
        }

    except Exception:
        logger.exception("Database health check failed.")

        raise HTTPException(
            status_code=503,
            detail="Database connection failed.",
        )


# CREATE A ROAD REPORT
@app.post(
    "/api/reports",
    response_model=RoadReportResponse,
    status_code=201,
)
async def create_road_report(
    request: Request,
    category: str = Form(...),
    severity: str = Form(...),
    latitude: float = Form(...),
    longitude: float = Form(...),
    description: Optional[str] = Form(default=None),
    image: Optional[UploadFile] = File(default=None),
    db: Session = Depends(get_db),
):
    category = validate_choice(
        category,
        ALLOWED_CATEGORIES,
        "category",
    )

    severity = validate_choice(
        severity,
        ALLOWED_SEVERITIES,
        "severity",
    )

    # Validate geographical coordinates
    if not -90 <= latitude <= 90:
        raise HTTPException(
            status_code=422,
            detail="Latitude must be between -90 and 90.",
        )

    if not -180 <= longitude <= 180:
        raise HTTPException(
            status_code=422,
            detail="Longitude must be between -180 and 180.",
        )

    description = (description or "").strip() or None

    if description and len(description) > 2000:
        raise HTTPException(
            status_code=422,
            detail="Description cannot exceed 2000 characters.",
        )

    saved_file = None

    try:
        image_path, saved_file = await save_uploaded_image(image)

        # WKT uses longitude first, then latitude.
        location_point = WKTElement(
            f"POINT({longitude} {latitude})",
            srid=4326,
        )

        new_report = RoadReport(
            category=category,
            severity=severity,
            description=description,
            latitude=latitude,
            longitude=longitude,
            location=location_point,
            image_path=image_path,
        )

        db.add(new_report)
        db.commit()
        db.refresh(new_report)

        logger.info("Created road report ID %s", new_report.id)

        return report_to_dict(new_report, request)

    except HTTPException:
        db.rollback()

        if saved_file:
            saved_file.unlink(missing_ok=True)

        raise

    except Exception:
        db.rollback()

        if saved_file:
            saved_file.unlink(missing_ok=True)

        logger.exception("Failed to create road report.")

        raise HTTPException(
            status_code=500,
            detail="Could not save the road report.",
        )


# GET ALL ROAD REPORTS
@app.get(
    "/api/reports",
    response_model=list[RoadReportResponse],
)
def get_road_reports(
    request: Request,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    statement = (
        select(RoadReport)
        .order_by(RoadReport.created_at.desc())
        .offset(offset)
        .limit(limit)
    )

    reports = db.scalars(statement).all()

    return [
        report_to_dict(report, request)
        for report in reports
    ]


# GET ONE ROAD REPORT
@app.get(
    "/api/reports/{report_id}",
    response_model=RoadReportResponse,
)
def get_road_report(
    report_id: int,
    request: Request,
    db: Session = Depends(get_db),
):
    report = db.get(RoadReport, report_id)

    if report is None:
        raise HTTPException(
            status_code=404,
            detail="Road report not found.",
        )

    return report_to_dict(report, request)
