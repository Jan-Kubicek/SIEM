from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

from . import config


def _reject_bad_keys(model: BaseModel) -> None:
    """Extra pole nesmí mít klíče začínající '$' ani obsahovat '.' (ochrana proti operator injection)."""
    for key in (model.model_extra or {}):
        if key.startswith("$") or "." in key:
            raise ValueError(f"Nepovolený název pole: {key!r}")


class Event(BaseModel):
    model_config = ConfigDict(extra="allow")

    event_id: str = Field(min_length=1, max_length=128)
    timestamp: datetime
    event_type: str = Field(min_length=1, max_length=64)

    @model_validator(mode="after")
    def _keys(self):
        _reject_bad_keys(self)
        return self


class EventBatch(BaseModel):
    sensor_id: str = Field(min_length=1, max_length=64)
    batch_id: str = Field(min_length=1, max_length=128)
    events: list[Event] = Field(min_length=1, max_length=config.MAX_BATCH_EVENTS)


class BatchResult(BaseModel):
    batch_id: str
    received: int
    inserted: int
    duplicates: int


class ScanIn(BaseModel):
    model_config = ConfigDict(extra="allow")

    scan_id: str = Field(min_length=1, max_length=128)
    scan_time: datetime
    target: str = Field(min_length=1, max_length=255)

    @model_validator(mode="after")
    def _keys(self):
        _reject_bad_keys(self)
        return self
