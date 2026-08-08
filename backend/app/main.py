 
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings

# middlewares de log, tratadores de erro e rotas
# from app.core.logging import setup_logging
# from app.core.exceptions import setup_exception_handlers
# from app.modules import api_router

@asynccontextmanager
async def lifespan(app: FastAPI):
    # setup_logging()  # inicialização logger estruturado (JSON)
    # inicializar conexões de cache (Redis) ou validações iniciais
    yield
    # limpeza de recursos (fechar conexões, etc) ao desligar a API

app = FastAPI(
    title="AgendaVet API",
    description="API de agendamento e gestão para clínicas veterinárias.",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs" if settings.ENVIRONMENT != "production" else None,
    redoc_url="/redoc" if settings.ENVIRONMENT != "production" else None,
)

# CORS 
app.add_middleware(
    CORSMiddleware,
    allow_origins=[str(origin) for origin in settings.CORS_ORIGINS] if hasattr(settings, 'CORS_ORIGINS') else ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# setup_exception_handlers(app)
# app.include_router(api_router, prefix=settings.API_V1_STR)

@app.get("/health", tags=["Health"])
async def health_check():
    return {"status": "ok", "environment": settings.ENVIRONMENT}