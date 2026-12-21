from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..services import target_service

router = APIRouter(prefix="/vehicles", tags=["vehicles"])


@router.get("")
def list_vehicles(q: str | None = Query(default=None), db: Session = Depends(get_db)):
    return {"items": target_service.list_vehicles(db, q)}


@router.get("/{vehicle_id}/values")
def get_vehicle_values(vehicle_id: str, db: Session = Depends(get_db)):
    return target_service.get_vehicle_values(db, vehicle_id)
