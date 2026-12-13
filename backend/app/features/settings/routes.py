from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.features.settings import controller, model
from app.features.settings.schemas import SettingsResponse, SettingsUpdate
from app.features.user.controller import require_admin
from database.database import get_db
from pydantic import BaseModel, StrictBool

router = APIRouter(prefix="/settings", dependencies=[Depends(require_admin)])


@router.get("", response_model=SettingsResponse, status_code=status.HTTP_200_OK)
@router.get("/", response_model=SettingsResponse, status_code=status.HTTP_200_OK)
def get_settings(
    db: Session = Depends(get_db),
):
    """Retrieve global system and company settings."""
    return controller.get_settings_controller(db=db)


@router.put("", response_model=SettingsResponse, status_code=status.HTTP_200_OK)
@router.put("/", response_model=SettingsResponse, status_code=status.HTTP_200_OK)
@router.patch("", response_model=SettingsResponse, status_code=status.HTTP_200_OK)
@router.patch("/", response_model=SettingsResponse, status_code=status.HTTP_200_OK)
def update_settings(
    payload: SettingsUpdate,
    db: Session = Depends(get_db),
):
    """Update system, company, and runtime limit settings."""
    return controller.update_settings_controller(db=db, payload=payload)


class TestingMode(BaseModel):
    is_testing: StrictBool


@router.put("/is_testing", response_model=SettingsResponse, status_code=status.HTTP_200_OK)
@router.patch("/is_testing", response_model=SettingsResponse, status_code=status.HTTP_200_OK)
@router.post("/is_testing", response_model=SettingsResponse, status_code=status.HTTP_200_OK)
def update_is_testing_direct(payload: TestingMode, db: Session = Depends(get_db)):
    model.set_is_testing(db=db, is_testing=payload.is_testing)
    return controller.get_settings_controller(db=db)
