 
# /backend/app/config.py
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import computed_field, Field
from typing import List

class Settings(BaseSettings):
    
    # definição de ambientes

    ENVIRONMENT: str = Field(
        default="development", 
        description="Ambiente de execução (development, staging, production)"
    )

    # BANCO DE DADOS POSTGRESQL 

    POSTGRES_USER: str = Field(...)
    POSTGRES_PASSWORD: str = Field(...)
    POSTGRES_HOST: str = Field(...)
    POSTGRES_PORT: int = Field(default=5432)
    POSTGRES_DB: str = Field(...)

    # jwt e segurança
    JWT_SECRET_KEY: str = Field(..., description="Chave simétrica para assinatura de Tokens JWT")
    ALGORITHM: str = Field(default="HS256")
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=30)
    
    # origens permitidas (CORS)
    CORS_ORIGINS: List[str] = Field(default=["http://localhost:3000", "http://127.0.0.1:3000"])

    @computed_field
    @property
    def DATABASE_URL(self) -> str:
        """
        URL de conexão assíncrona para SQLAlchemy via asyncpg
        credenciais dinâmicas e isoladas em memória
        """
        return (
            f"postgresql+asyncpg://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}"
            f"@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=True
    )

settings = Settings()