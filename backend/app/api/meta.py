from fastapi import APIRouter

from ..constants import MARKET_POSITION_META, METRIC_FORMATS, PLANNING_CONSTANTS, TARGET_DATASETS
from ..domains import PAGE_RECIPES, SCOPE_TYPES, SYSTEM_MODULES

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
        "system_modules": [
            {
                "module_key": m["module_key"],
                "dataset": f"system.{m['module_key']}",
                "info_fields": [{"key": k, "label": lb} for k, lb in m["info_fields"]],
            }
            for m in SYSTEM_MODULES
        ],
        "scope_types": list(SCOPE_TYPES),
        "page_recipes": PAGE_RECIPES,
    }
