# backend/app/core/database.py
"""
Configuração do banco de dados com:
- Pool de conexões otimizado
- Retry REAL em falhas de conexão (forçando checkout do pool)
- Gerenciamento seguro de sessões com rollback explícito
- Health check funcional com SQLAlchemy 2.0
- Suporte a testes com fixtures
- Commit controlado (APENAS em operações de escrita)
"""

from typing import AsyncGenerator, Optional
from contextlib import asynccontextmanager
import asyncpg
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception,
    RetryError
)
import logging

from app.core.config import settings

logger = logging.getLogger(__name__)


# ============================================================================
# ENGINE - Pool de Conexões
# ============================================================================

def _criar_engine():
    """
    Cria o engine assíncrono com configurações otimizadas para produção.
    """
    return create_async_engine(
        settings.DATABASE_URL,
        echo=settings.ENVIRONMENT == "development",
        pool_size=settings.DB_POOL_SIZE,
        max_overflow=settings.DB_MAX_OVERFLOW,
        pool_pre_ping=True,          # Verifica conexão antes de usar
        pool_recycle=3600,           # Recicla conexões a cada hora
        pool_timeout=30,             # Timeout para obter conexão do pool
        connect_args={
            "timeout": 10,           # Timeout de conexão TCP
            "command_timeout": 60,   # Timeout de comandos SQL
            "server_settings": {
                "application_name": "agendavet_api"
            }
        }
    )


engine = _criar_engine()


# ============================================================================
# SESSÃO - Factory de Sessões
# ============================================================================

AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)


# ============================================================================
# RETRY - Exceções que merecem tentativa
# ============================================================================

RETRY_EXCEPTIONS = (
    asyncpg.exceptions.ConnectionDoesNotExistError,
    asyncpg.exceptions.TooManyConnectionsError,
    asyncpg.exceptions.ConnectionFailureError,
    ConnectionRefusedError,
    OSError,  # Socket errors, connection resets
    TimeoutError,
)


def _is_retryable_exception(exception: Exception) -> bool:
    """
    Determina se uma exceção é retentável (problema de conexão transitório).
    """
    # Verifica se é uma das exceções conhecidas
    if isinstance(exception, RETRY_EXCEPTIONS):
        return True
    
    # Verifica mensagem de erro para casos específicos
    error_msg = str(exception).lower()
    retryable_keywords = [
        "connection refused",
        "connection reset",
        "connection timed out",
        "too many connections",
        "could not connect",
        "server closed the connection",
        "database is not accepting connections"
    ]
    
    return any(keyword in error_msg for keyword in retryable_keywords)


# ============================================================================
# OBTENÇÃO DE SESSÃO COM RETRY REAL
# ============================================================================

@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=1, max=10),
    retry=retry_if_exception(_is_retryable_exception),
    before_sleep=lambda retry_state: logger.warning(
        f"Tentativa {retry_state.attempt_number} de conexão ao banco falhou. "
        f"Tentando novamente em {retry_state.next_action.sleep} segundos...",
        extra={"attempt": retry_state.attempt_number}
    )
)
async def _obter_sessao_com_retry() -> AsyncSession:
    """
    Obtém uma sessão do banco com retry automático.
    
    IMPORTANTE: Força o checkout real do pool via session.connection()
    para que problemas de conexão (ex: Postgres offline) sejam capturados
    pelo decorator @retry.
    """
    session = AsyncSessionLocal()
    try:
        # FORÇA a conexão real com o banco - é aqui que o retry faz diferença!
        await session.connection()
        return session
    except Exception:
        # Garante fechamento da sessão em caso de falha
        await session.close()
        raise


# ============================================================================
# GERENCIADOR DE SESSÃO (CONTEXTO)
# ============================================================================

@asynccontextmanager
async def _gerenciar_sessao(
    auto_commit: bool = True
) -> AsyncGenerator[AsyncSession, None]:
    """
    Gerenciador de contexto para sessões.
    
    Args:
        auto_commit: Se True, faz commit automático no final (padrão).
                     Use False para leituras puras (evita commit desnecessário).
    
    CARACTERÍSTICAS:
        - Retry automático na obtenção
        - Rollback em caso de erro
        - Fechamento garantido
        - Commit controlado (só quando necessário)
    """
    session = None
    try:
        # Obtém sessão com retry
        session = await _obter_sessao_com_retry()
        
        # Log de sucesso (apenas em development)
        if settings.ENVIRONMENT == "development":
            logger.debug("Sessão do banco obtida com sucesso")
        
        yield session
        
        # Commit apenas se auto_commit=True (escritas)
        if auto_commit:
            await session.commit()
            if settings.ENVIRONMENT == "development":
                logger.debug("Commit realizado com sucesso")
        
    except Exception as e:
        # Rollback explícito em qualquer erro
        if session:
            try:
                await session.rollback()
                logger.warning(
                    "Rollback executado após erro",
                    extra={
                        "error_type": type(e).__name__,
                        "error_message": str(e)
                    }
                )
            except Exception as rollback_error:
                logger.error(
                    "Erro ao executar rollback",
                    extra={"error": str(rollback_error)},
                    exc_info=True
                )
        raise
    finally:
        # Garante o fechamento da sessão
        if session:
            try:
                await session.close()
                if settings.ENVIRONMENT == "development":
                    logger.debug("Sessão do banco fechada")
            except Exception as close_error:
                logger.error(
                    "Erro ao fechar sessão",
                    extra={"error": str(close_error)},
                    exc_info=True
                )


# ============================================================================
# DEPENDÊNCIA FASTAPI - Injeção de Sessão nas Rotas
# ============================================================================

async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """
    Dependência FastAPI para injeção de sessão nas rotas.
    
    USO:
        # Para operações de ESCRITA (ex: POST, PUT, DELETE):
        @router.post("/items")
        async def create_item(db: AsyncSession = Depends(get_db)):
            ...
    
        # Para operações de LEITURA (ex: GET):
        @router.get("/items")
        async def get_items(db: AsyncSession = Depends(get_db_readonly)):
            ...
    
    CARACTERÍSTICAS:
        - Retry automático em falhas de conexão (3 tentativas)
        - Rollback em caso de erro
        - Commit automático para operações de escrita
        - Fechamento garantido da sessão
    """
    async with _gerenciar_sessao(auto_commit=True) as session:
        yield session


async def get_db_readonly() -> AsyncGenerator[AsyncSession, None]:
    """
    Dependência FastAPI para operações de LEITURA (GET).
    
    Diferente do get_db(), NÃO faz commit automático,
    evitando transações desnecessárias em endpoints de leitura.
    """
    async with _gerenciar_sessao(auto_commit=False) as session:
        yield session


# ============================================================================
# UTILITÁRIO PARA TESTES
# ============================================================================

@asynccontextmanager
async def get_test_session() -> AsyncGenerator[AsyncSession, None]:
    """
    Utilitário para testes: obtém uma sessão diretamente como context manager.
    
    USO EM TESTES:
        async with get_test_session() as session:
            result = await session.execute(text("SELECT 1"))
            ...
    
    CARACTERÍSTICAS:
        - Sessão NÃO fecha automaticamente (vida controlada pelo context manager)
        - Pode ser usado em fixtures pytest
        - Rollback automático em caso de erro
    """
    session = None
    try:
        session = await _obter_sessao_com_retry()
        yield session
    except Exception:
        if session:
            await session.rollback()
        raise
    finally:
        if session:
            await session.close()


# ============================================================================
# HEALTH CHECK - Verifica conexão com o banco
# ============================================================================

async def check_database_health() -> dict:
    """
    Verifica a saúde da conexão com o banco de dados.
    Usado no endpoint de health check (readiness/liveness probes do K3s).
    
    RETURNS:
        dict: {"status": "healthy", "pool_size": ..., "max_overflow": ...}
              ou {"status": "unhealthy", "error": "..."}
    
    IMPORTANTE: Esta função NUNCA deve lançar exceção.
    """
    try:
        # Usa get_db_readonly para evitar commit desnecessário
        async with _gerenciar_sessao(auto_commit=False) as session:
            # SQLAlchemy 2.0 requer text() para strings SQL
            result = await session.execute(text("SELECT 1"))
            # scalar() é síncrono em SQLAlchemy 2.0 - NÃO usa await!
            result.scalar()
            
            # Informações do pool
            pool = engine.pool
            pool_status = {
                "size": pool.size(),
                "checked_in": pool.checkedin(),
                "overflow": pool.overflow(),
                # "total": pool.total()
            }
            
            return {
                "status": "healthy",
                "pool_size": settings.DB_POOL_SIZE,
                "max_overflow": settings.DB_MAX_OVERFLOW,
                "pool_status": pool_status
            }
            
    except Exception as e:
        # Log do erro (mas NÃO propaga exceção)
        logger.error(
            "Health check do banco falhou",
            extra={
                "error_type": type(e).__name__,
                "error_message": str(e)
            },
            exc_info=True
        )
        return {
            "status": "unhealthy",
            "error": str(e),
            "error_type": type(e).__name__
        }


# ============================================================================
# FUNÇÃO DE INICIALIZAÇÃO - Verifica conexão na subida
# ============================================================================

async def verificar_conexao_inicial() -> bool:
    """
    Verifica a conexão com o banco na inicialização da aplicação.
    Se falhar, loga erro mas NÃO impede a aplicação de subir
    (o retry no get_db vai tentar recuperar depois).
    
    RETURNS:
        bool: True se conectou, False caso contrário
    """
    try:
        async with _gerenciar_sessao(auto_commit=False) as session:
            await session.execute(text("SELECT 1"))
            logger.info("Conexão com o banco de dados estabelecida com sucesso")
            return True
    except Exception as e:
        logger.error(
            " Falha ao conectar ao banco de dados na inicialização",
            extra={"error": str(e)},
            exc_info=True
        )
        return False