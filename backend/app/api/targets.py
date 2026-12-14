from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..schemas.target import BdsFillIn, TargetSaveIn
from ..services import target_service

router = APIRouter(prefix="/sub-projects", tags=["target-definition"])


@router.get("/{sub_project_id}/target-definition")
def get_target_definition(sub_project_id: int, db: Session = Depends(get_db)):
    return target_service.get_target_definition(db, sub_project_id)


@router.put("/{sub_project_id}/target-definition")
def save_target_definition(sub_project_id: int, payload: TargetSaveIn, db: Session = Depends(get_db)):
    return target_service.save_target_definition(db, sub_project_id, payload)


@router.post("/{sub_project_id}/target-definition/bds-fill")
def bds_fill(sub_project_id: int, payload: BdsFillIn, db: Session = Depends(get_db)):
    return target_service.bds_fill(db, sub_project_id, payload.dataset, payload.score)
