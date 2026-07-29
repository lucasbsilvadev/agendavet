# agendavet/backend/app/modules/agendamentos/models.py

import uuid
import enum
from datetime import datetime
from sqlalchemy import String, ForeignKey, DateTime, Text, Enum as SQLEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import UUID
from app.shared.models_base import Base
from app.shared.models_base import AuditMixin

class StatusAgendamentoEnum(str, enum.Enum):
    AGENDADO = "agendado"
    CONFIRMADO = "confirmado"
    EM_ANDAMENTO = "em_andamento"
    CONCLUIDO = "concluido"
    CANCELADO = "cancelado"
    NAO_COMPARECEU = "nao_compareceu"  

class Agendamento(Base, AuditMixin):
    __tablename__ = "agendamentos"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tutor_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("tutores.id"), index=True, nullable=False)
    profissional_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("profissionais.id"), index=True, nullable=False)
    pet_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("pets.id"), nullable=False)
    servico_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("servicos.id"), nullable=False)

    dt_inicio: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
    dt_fim: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[StatusAgendamentoEnum] = mapped_column(
        SQLEnum(StatusAgendamentoEnum, name="status_agendamento_enum"),
        default=StatusAgendamentoEnum.AGENDADO,
        nullable=False
    )
    observacoes: Mapped[str | None] = mapped_column(Text, nullable=True)
    agendamento_origem_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("agendamentos.id", ondelete="SET NULL"), nullable=True
    )

    tutor = relationship("Tutor")
    profissional = relationship("Profissional")
    pet = relationship("Pet")
    servico = relationship("Servico")