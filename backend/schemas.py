from datetime import datetime
from pydantic import BaseModel


class RoadReportResponse(BaseModel):
    id: int
    category: str
    severity: str
    description: str | None
    latitude: float
    longitude: float
    image_url: str | None
    status: str
    created_at: datetime
