 
# backend/app/core/database.py
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from app.core.config import settings

# motor assíncrono

engine = create_async_engine(
    settings.DATABASE_URL,
    echo=settings.ENVIRONMENT == "development",
    pool_size=getattr(settings, 'DB_POOL_SIZE', 20),
    max_overflow=getattr(settings, 'DB_MAX_OVERFLOW', 10),
    pool_pre_ping=True,
    pool_recycle=3600,
)

# criador de sessão

AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)

# dependência FastAPI para injeção de seção nas rotas

async def get_db() -> AsyncSession:
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()