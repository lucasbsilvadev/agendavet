# agendavet/backend/app/modules/servicos/models.py
import uuid
import enum
from sqlalchemy import String, Integer, Boolean, Enum as SQLEnum
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.dialects.postgresql import UUID
from app.shared.models_base import Base
from app.shared.models_base import AuditMixin

class CategoriaServicoEnum(str, enum.Enum):
    CONSULTA = "consulta"
    VACINA = "vacina"
    CIRURGIA = "cirurgia"

class Servico(Base, AuditMixin):
    __tablename__ = "servicos"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    nome: Mapped[str] = mapped_column(String(100), nullable=False)
    categoria: Mapped[CategoriaServicoEnum] = mapped_column(
        SQLEnum(CategoriaServicoEnum, name="categoria_servico_enum"), nullable=False
    )
    duracao_minutos_padrao: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    exige_cirurgiao: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    requer_retorno: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)