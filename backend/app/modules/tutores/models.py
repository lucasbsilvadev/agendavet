import uuid
from sqlalchemy import String, ForeignKey, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import UUID
from app.shared.models_base import Base
from app.shared.models_base import AuditMixin

class Tutor(Base, AuditMixin):
    __tablename__ = "tutores"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    usuario_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("usuarios.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    cpf: Mapped[str] = mapped_column(String(14), unique=True, nullable=False) # VARCHAR(14) cpf para mascaramento
    telefone: Mapped[str] = mapped_column(String(20), nullable=False)
    endereco: Mapped[str | None] = mapped_column(Text, nullable=True)

    usuario = relationship("Usuario")
    pets = relationship("Pet", back_populates="tutor", cascade="all, delete-orphan")