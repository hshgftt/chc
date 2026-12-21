from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..schemas.planning import PlanningSaveIn, ProjectIn
from ..services import planning_service
from .deps import get_current_user

router = APIRouter(prefix="/projects", tags=["projects"])


@router.get("")
def list_projects(db: Session = Depends(get_db)):
    return {"items": planning_service.list_projects(db)}


@router.post("")
def create_project(payload: ProjectIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    return planning_service.create_project(db, payload, actor=user)


@router.get("/{project_id}/planning")
def get_planning(
    project_id: str,
    revision_id: str | None = None,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    return planning_service.get_planning(db, project_id, revision_id=revision_id, actor=user)


@router.put("/{project_id}/planning")
def save_planning(
    project_id: str,
    payload: PlanningSaveIn,
    revision_id: str | None = None,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    return planning_service.save_planning(db, project_id, payload, actor=user, revision_id=revision_id)


@router.delete("/{project_id}")
def delete_project(project_id: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    planning_service.delete_project(db, project_id)
    return {"ok": True}
