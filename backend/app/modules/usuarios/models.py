# agendavet/backend/app/modules/usuarios/models.py

import uuid
from sqlalchemy import String, Boolean, SmallInteger, ForeignKey, Table, Column
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import UUID
from app.shared.models_base import Base
from app.shared.models_base import AuditMixin

# tabela associativa - usuários e papéis
usuarios_papeis = Table(
    "usuarios_papeis",
    Base.metadata,
    Column("usuario_id", UUID(as_uuid=True), ForeignKey("usuarios.id", ondelete="RESTRICT"), primary_key=True),
    Column("papel_id", SmallInteger, ForeignKey("papeis.id", ondelete="RESTRICT"), primary_key=True)
)

class Papel(Base):
    __tablename__ = "papeis"

    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True, autoincrement=True)
    nome: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)

class Usuario(Base, AuditMixin):
    __tablename__ = "usuarios"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    nome: Mapped[str] = mapped_column(String(150), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    senha_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    ativo: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    papeis: Mapped[list[Papel]] = relationship(secondary=usuarios_papeis, lazy="selectin")