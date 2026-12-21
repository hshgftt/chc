from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..schemas.target import BdsFillIn, TargetSaveIn
from ..services import target_service
from .deps import get_current_user

router = APIRouter(prefix="/sub-projects", tags=["target-definition"])


@router.get("/{sub_project_id}/target-definition")
def get_target_definition(
    sub_project_id: str,
    revision_id: str | None = None,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    return target_service.get_target_definition(db, sub_project_id, revision_id=revision_id, actor=user)


@router.put("/{sub_project_id}/target-definition")
def save_target_definition(
    sub_project_id: str,
    payload: TargetSaveIn,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    return target_service.save_target_definition(db, sub_project_id, payload, actor=user)


@router.post("/{sub_project_id}/target-definition/bds-fill")
def bds_fill(
    sub_project_id: str,
    payload: BdsFillIn,
    revision_id: str | None = None,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    return target_service.bds_fill(db, sub_project_id, payload.dataset, payload.score, revision_id=revision_id)
