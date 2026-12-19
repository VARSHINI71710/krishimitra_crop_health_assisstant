"""Request models (input validation) for the API."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field, field_validator


class OptimizeRequest(BaseModel):
    crop: str = Field(..., examples=["tomato"], description="Crop id from /api/options")
    acres: float = Field(..., gt=0, le=100, examples=[2.0], description="Field size in acres")
    soil: str = Field(..., examples=["red"], description="Soil id from /api/options")
    stage: str = Field(..., examples=["vegetative"], description="Growth stage id from /api/options")
    lat: Optional[float] = Field(None, ge=-90, le=90, description="Latitude for the weather forecast")
    lon: Optional[float] = Field(None, ge=-180, le=180, description="Longitude for the weather forecast")
    place: Optional[str] = Field(None, max_length=80, description="Place name shown in the plan")
    use_weather: bool = Field(True, description="Set false to plan without live weather")

    @field_validator("crop", "soil", "stage")
    @classmethod
    def _clean(cls, v: str) -> str:
        return v.strip().lower()

    @field_validator("acres")
    @classmethod
    def _min_size(cls, v: float) -> float:
        if v < 0.05:
            raise ValueError("Field size must be at least 0.05 acres")
        return round(v, 2)
