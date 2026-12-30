"""POST /size/recommend: a size suggestion from the shopper's photo."""
import logging

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from .chart import recommend_sizes, scale_to_height
from .engine import ModelUnavailable, PhotoError, engine

_logger = logging.getLogger(__name__)
_MAX_BYTES = 10 * 1024 * 1024

router = APIRouter(tags=["size"])


@router.post("/size/recommend")
def recommend(person_image: UploadFile = File(...),
              height_cm: float | None = Form(None, ge=100, le=230),
              weight_kg: float | None = Form(None, ge=25, le=200)):
    data = person_image.file.read(_MAX_BYTES + 1)
    if len(data) > _MAX_BYTES:
        raise HTTPException(status_code=413, detail="Image is larger than 10 MB.")
    try:
        measurements, chart = engine.measure(data, height_cm, weight_kg)
    except PhotoError as error:
        raise HTTPException(status_code=422, detail=str(error))
    except ModelUnavailable as error:
        raise HTTPException(status_code=503, detail=str(error))
    except Exception:
        _logger.exception("Size estimation failed")
        raise HTTPException(status_code=500, detail="Size estimation failed.")
    if height_cm:
        measurements = scale_to_height(measurements, height_cm)
    return {
        "sizes": recommend_sizes(measurements, chart),
        "measurements": measurements,
    }
