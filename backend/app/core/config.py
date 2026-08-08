# backend/app/core/config.py
"""
Configuração centralizada com Pydantic Settings.
Suporte a múltiplos ambientes (dev, staging, prod).
FAIL-FAST: Validações de segurança na inicialização.
"""

from typing import List, Literal
from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    configurações da aplicação.
    validações de segurança executadas na inicialização (fail-fast).
    """
    
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=True
    )

    # DB PostgreSQL
    
    POSTGRES_USER: str = Field(..., description="Usuário do banco de dados")
    POSTGRES_PASSWORD: SecretStr = Field(..., description="Senha do banco de dados")
    POSTGRES_HOST: str = Field(..., description="Host do banco de dados")
    POSTGRES_PORT: int = Field(default=5432, description="Porta do banco de dados")
    POSTGRES_DB: str = Field(..., description="Nome do banco de dados")

    # JWT
    
    JWT_SECRET_KEY: SecretStr = Field(
        ..., 
        description="Chave simétrica para assinatura de Tokens JWT",
        min_length=32  # entropia mínima
    )
    REFRESH_SECRET_KEY: SecretStr = Field(
        ..., 
        description="Chave simétrica para assinatura de Refresh Tokens",
        min_length=32
    )
    ALGORITHM: str = Field(default="HS256", description="Algoritmo de criptografia JWT")
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(
        default=30,
        description="Tempo de expiração do token de acesso (minutos)"
    )
    REFRESH_TOKEN_EXPIRE_DAYS: int = Field(
        default=7,
        description="Tempo de expiração do token de refresh (dias)"
    )

    # ========================================================================
    # cookies
    # ========================================================================
    
    COOKIE_SECURE: bool = Field(
        default=False,
        description="Cookie Secure (True em produção com HTTPS)"
    )

    # ========================================================================
    # CORS
    # ========================================================================
    
    CORS_ORIGINS: List[str] = Field(
        default=["http://localhost:3000", "http://127.0.0.1:3000"],
        description="Origens permitidas para CORS"
    )

    # ========================================================================
    # ambiente
    # ========================================================================
    
    ENVIRONMENT: Literal["development", "staging", "production"] = Field(default="development", description="Ambiente de execução (development, staging, production)")

    # rate limiting 
    
    RATE_LIMIT_LOGIN: int = Field(
        default=5,
        description="Tentativas máximas de login por minuto"
    )
    RATE_LIMIT_WINDOW: int = Field(
        default=60,
        description="Janela de tempo para rate limiting (segundos)"
    )

    # restrições do pool de conexões

    DB_POOL_SIZE: int = Field(default=20, description="Tamanho do pool de conexões")
    DB_MAX_OVERFLOW: int = Field(default=10, description="Conexões extras além do pool_size")

    # propriedades computadas (secrets)
    
    @property
    def DATABASE_URL(self) -> str:
        """
        URL de conexão assíncrona para SQLAlchemy via asyncpg.
        credenciais dinâmicas e isoladas em memória.
        """
        return (
            f"postgresql+asyncpg://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD.get_secret_value()}"
            f"@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )

    # validações de segurança (FAIL-FAST)
    
    @model_validator(mode="after")
    def validar_configuracoes_producao(self) -> "Settings":
        """
        Validações de segurança executadas na inicialização.
        Fail-fast: se alguma configuração de desenvolvimento estiver ativa
        em produção, a aplicação NÃO SOBE.
        """
        # apenas produção é validado
        if self.ENVIRONMENT != "production":
            return self
        
        # validação crítica: CORS não pode ter origens de desenvolvimento
        for origin in self.CORS_ORIGINS:
            if "localhost" in origin or "127.0.0.1" in origin:
                raise ValueError(
                    f"ERRO DE SEGURANÇA: CORS_ORIGINS contém origem de desenvolvimento '{origin}' "
                    f"em ambiente de produção. Isso é PROIBIDO."
                )
        
        # validação: Cookie Secure deve estar habilitado
        if not self.COOKIE_SECURE:
            raise ValueError(
                "ERRO DE SEGURANÇA: COOKIE_SECURE deve ser True em ambiente de produção. "
                "Cookies sem Secure são vulneráveis a MITM."
            )
        
        # validação: rate limiting deve ser razoável em produção
        if self.RATE_LIMIT_LOGIN > 10:
            raise ValueError(
                f"ERRO DE SEGURANÇA: RATE_LIMIT_LOGIN = {self.RATE_LIMIT_LOGIN} é muito alto "
                "para ambiente de produção. Máximo recomendado: 10 tentativas/minuto."
            )
        
        # validação: JWT_SECRET_KEY deve ter entropia suficiente
        jwt_secret = self.JWT_SECRET_KEY.get_secret_value()
        if len(jwt_secret) < 32:
            raise ValueError(
                f"ERRO DE SEGURANÇA: JWT_SECRET_KEY tem apenas {len(jwt_secret)} caracteres. "
                "Mínimo recomendado: 32 caracteres (256 bits de entropia)."
            )
        
        refresh_secret = self.REFRESH_SECRET_KEY.get_secret_value()
        if len(refresh_secret) < 32:
            raise ValueError(
                f"ERRO DE SEGURANÇA: REFRESH_SECRET_KEY tem apenas {len(refresh_secret)} caracteres. "
                "Mínimo recomendado: 32 caracteres (256 bits de entropia)."
            )
        
        # validação: access token não pode expirar muito tarde
        if self.ACCESS_TOKEN_EXPIRE_MINUTES > 120:
            raise ValueError(
                f"ERRO DE SEGURANÇA: ACCESS_TOKEN_EXPIRE_MINUTES = {self.ACCESS_TOKEN_EXPIRE_MINUTES} "
                "é muito alto para produção. Máximo recomendado: 120 minutos (2 horas)."
            )
        
        return self


settings = Settings()