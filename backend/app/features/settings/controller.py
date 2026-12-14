from sqlalchemy.orm import Session
from app import network
from app.features.settings import model
from app.features.settings.schemas import SettingsResponse, SettingsUpdate


def get_settings_controller(db: Session, key: str = "general") -> SettingsResponse:
    setting = model.get_or_create_settings(db, key=key)
    result = SettingsResponse.model_validate(setting)
    if network.local_only():
        result.data.is_testing = False
    return result


def update_settings_controller(db: Session, payload: SettingsUpdate, key: str = "general") -> SettingsResponse:
    update_dict = payload.model_dump(exclude_unset=True)
    if payload.is_testing is not None:
        update_dict["is_testing"] = bool(payload.is_testing)
    setting = model.update_settings(db, update_data=update_dict, key=key)
    result = SettingsResponse.model_validate(setting)
    if network.local_only():
        result.data.is_testing = False
    return result
