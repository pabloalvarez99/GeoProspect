from __future__ import annotations
from datetime import datetime
from enum import StrEnum
from typing import Optional
from uuid import uuid4

from sqlalchemy import String, Text, DateTime
from sqlalchemy.orm import Mapped, mapped_column

from geoprospect.api.database import Base


class JobStatus(StrEnum):
    PENDING = "pending"
    DOWNLOADING = "downloading"
    PREPROCESSING = "preprocessing"
    SPECTRAL = "spectral"
    STRUCTURAL = "structural"
    PROSPECTIVITY = "prospectivity"
    RANKING = "ranking"
    COMPLETE = "complete"
    FAILED = "failed"


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid4()))
    username: Mapped[str] = mapped_column(String, unique=True, nullable=False)
    hashed_password: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Job(Base):
    __tablename__ = "jobs"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid4()))
    name: Mapped[str] = mapped_column(String, nullable=False)
    status: Mapped[str] = mapped_column(String, default=JobStatus.PENDING)

    def __init__(self, **kwargs: object) -> None:
        kwargs.setdefault("status", JobStatus.PENDING)
        super().__init__(**kwargs)
    # pending|downloading|preprocessing|spectral|structural|prospectivity|ranking|complete|failed
    config: Mapped[str] = mapped_column(Text, nullable=False)   # JSON
    error: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    data_dir: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    owner_id: Mapped[Optional[str]] = mapped_column(String, nullable=True)

    @property
    def bbox(self):
        if self.config:
            try:
                import json
                return json.loads(self.config).get('aoi', {}).get('bbox')
            except Exception:
                return None
        return None
