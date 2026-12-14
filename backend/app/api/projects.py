from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..schemas.planning import PlanningSaveIn, ProjectIn
from ..services import planning_service

router = APIRouter(prefix="/projects", tags=["projects"])


@router.get("")
def list_projects(db: Session = Depends(get_db)):
    return {"items": planning_service.list_projects(db)}


@router.post("")
def create_project(payload: ProjectIn, db: Session = Depends(get_db)):
    return planning_service.create_project(db, payload)


@router.get("/{project_id}/planning")
def get_planning(project_id: int, db: Session = Depends(get_db)):
    return planning_service.get_planning(db, project_id)


@router.put("/{project_id}/planning")
def save_planning(project_id: int, payload: PlanningSaveIn, db: Session = Depends(get_db)):
    return planning_service.save_planning(db, project_id, payload)


@router.delete("/{project_id}")
def delete_project(project_id: int, db: Session = Depends(get_db)):
    planning_service.delete_project(db, project_id)
    return {"ok": True}
