"""POST /size/recommend: a size suggestion from the shopper's photo."""
import logging

from fastapi import APIRouter, File, HTTPException, UploadFile

from .chart import recommend_sizes, waist_inches
from .engine import ModelUnavailable, PhotoError, engine

_logger = logging.getLogger(__name__)
_MAX_BYTES = 10 * 1024 * 1024

router = APIRouter(tags=["size"])


@router.post("/size/recommend")
def recommend(person_image: UploadFile = File(...)):
    data = person_image.file.read(_MAX_BYTES + 1)
    if len(data) > _MAX_BYTES:
        raise HTTPException(status_code=413, detail="Image is larger than 10 MB.")
    try:
        measurements = engine.measure(data)
    except PhotoError as error:
        raise HTTPException(status_code=422, detail=str(error))
    except ModelUnavailable as error:
        raise HTTPException(status_code=503, detail=str(error))
    except Exception:
        _logger.exception("Size estimation failed")
        raise HTTPException(status_code=500, detail="Size estimation failed.")
    return {
        "sizes": recommend_sizes(measurements),
        "waist_inches": waist_inches(measurements),
        "measurements": measurements,
    }
