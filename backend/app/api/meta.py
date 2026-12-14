from fastapi import APIRouter

from ..constants import MARKET_POSITION_META, METRIC_FORMATS, PLANNING_CONSTANTS, TARGET_DATASETS

router = APIRouter(prefix="/meta", tags=["meta"])


@router.get("")
def get_meta():
    return {
        "planning": PLANNING_CONSTANTS,
        "target": {
            "datasets": TARGET_DATASETS,
            "market_positions": [{"code": k, **v} for k, v in MARKET_POSITION_META.items()],
            "metric_formats": METRIC_FORMATS,
        },
    }
