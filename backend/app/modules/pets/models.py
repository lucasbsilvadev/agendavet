# agendavet/backend/app/modules/pets/models.py

import uuid
from datetime import date
from sqlalchemy import String, ForeignKey, Date, Numeric
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import UUID
from app.shared.models_base import Base
from app.shared.models_base import AuditMixin

class Pet(Base, AuditMixin):
    __tablename__ = "pets"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tutor_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tutores.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    nome: Mapped[str] = mapped_column(String(100), nullable=False)
    especie: Mapped[str] = mapped_column(String(50), nullable=False)
    raca: Mapped[str | None] = mapped_column(String(50), nullable=True)
    dt_nascimento: Mapped[date | None] = mapped_column(Date, nullable=True)
    peso_kg: Mapped[float | None] = mapped_column(Numeric(5, 2), nullable=True)

    tutor = relationship("Tutor", back_populates="pets")