# backend/app/core/exceptions.py
"""
Handlers centralizados de exceções seguindo RFC 7807 (Problem Details).
SEGURANÇA DEFENSIVA: Mensagens genéricas para o cliente, logs detalhados no servidor.
NUNCA entregue informações sensíveis ou estrutura do banco para o cliente.
"""

from typing import Dict, Any, Optional
from fastapi import Request, status
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
import logging
import uuid

logger = logging.getLogger(__name__)


class AppException(Exception):
    """exceção base da aplicação - RFC 7807."""
    
    def __init__(
        self,
        message: str,
        status_code: int = status.HTTP_400_BAD_REQUEST,
        error_code: str = "app_error",
        details: Optional[Dict[str, Any]] = None,
        log_details: Optional[Dict[str, Any]] = None  # detalhes APENAS para logs internos
    ):
        self.message = message
        self.status_code = status_code
        self.error_code = error_code
        self.details = details or {}
        self.log_details = log_details or {}  # NUNCA enviado ao cliente
        self.error_id = str(uuid.uuid4())  # ID único para rastreamento
        super().__init__(message)


# exceções de autenticação

class AuthenticationError(AppException):
    """erro de autenticação - mensagem genérica"""
    
    def __init__(self, message: str = "Falha na autenticação", details: Optional[Dict[str, Any]] = None):
        super().__init__(
            message=message,
            status_code=status.HTTP_401_UNAUTHORIZED,
            error_code="authentication_failed",
            details=details
        )


class CredencialInvalidaErro(AuthenticationError):
    """credenciais inválidas"""
    
    def __init__(self, email: Optional[str] = None):
        # mensagem GENÉRICA - não confirma se o email existe
        super().__init__(
            message="Email ou senha incorretos. Verifique seus dados e tente novamente.",
            details={"hint": "Se você esqueceu sua senha, use a opção 'Recuperar Senha'"},
            # log interno: registra qual email tentou (seguro no servidor)
            log_details={"tentativa_email": email} if email else {}
        )


class UsuarioInativoErro(AuthenticationError):
    
    
    def __init__(self):
        super().__init__(
            message="Não foi possível realizar o login. Entre em contato com o administrador.",
            details={"contact": "Entre em contato com o administrador para mais informações"}
            # NÃO inclui email nos detalhes
        )


class TokenExpiradoErro(AuthenticationError):
    """Token expirado."""
    
    def __init__(self):
        super().__init__(
            message="Sua sessão expirou. Faça login novamente para continuar.",
            details={"action": "refresh_token_required"}
        )


class TokenInvalidoErro(AuthenticationError):
    """Token inválido - mensagem genérica."""
    
    def __init__(self):
        super().__init__(
            message="Sessão inválida. Faça login novamente.",
            details={"action": "reauthenticate"}
        )


# exceções de permissão

class PermissaoNegadaErro(AppException):
    """
    permissão negada.
    IMPORTANTE: Retorna 404 para não revelar existência de recursos.
    """
    
    def __init__(self, message: Optional[str] = None):
        # MENSAGEM GENÉRICA - igual ao 404 de recurso inexistente
        super().__init__(
            message=message or "Recurso não encontrado.",
            status_code=status.HTTP_404_NOT_FOUND,  # <-- 404 em vez de 403!
            error_code="resource_not_found_or_denied",
            details={}  # SEM detalhes para o cliente
        )


# exceções de negócio

class RegraNegocioErro(AppException):
    """violação de regra de negócio."""
    
    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None):
        super().__init__(
            message=message,
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="business_rule_violation",
            details=details
        )


class ConflitoAgendamentoErro(RegraNegocioErro):
    """conflito de horário - mensagem segura."""
    
    def __init__(self, profissional_id: Optional[str] = None):
        super().__init__(
            message="Horário indisponível para este profissional.",
            details={"motivo": "Já existe um agendamento neste horário"},
            # log interno: registra qual profissional (seguro no servidor)
            log_details={"profissional_id": profissional_id} if profissional_id else {}
        )


class RequerHabilitacaoErro(RegraNegocioErro):
    """cirurgias requerem cirurgião habilitado."""
    
    def __init__(self):
        super().__init__(
            message="Este serviço requer um profissional com habilitação específica.",
            details={"action": "Selecione um profissional habilitado para este serviço"}
        )


# exceções de recursos (404 SEGURO)

class RecursoNaoEncontradoErro(AppException):
    """
    recurso não encontrado.
    NUNCA revela qual recurso ou identificador foi buscado.
    """
    
    def __init__(self, resource_type: Optional[str] = None, identifier: Optional[str] = None):
        # Mensagem GENÉRICA - igual ao PermissionDeniedError
        super().__init__(
            message="Recurso não encontrado.",
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="resource_not_found",
            details={},  # sem detalhes para o cliente
            # log interno: registra o que foi buscado (seguro no servidor)
            log_details={
                "resource_type": resource_type,
                "identifier": identifier
            } if resource_type or identifier else {}
        )


class RecursoDuplicadoErro(AppException):
    """
    recurso duplicado (ex: email já cadastrado).
    NUNCA revela qual campo/valor está em conflito.
    """
    
    def __init__(self, field: Optional[str] = None, value: Optional[str] = None):
        # mensagem genérica
        super().__init__(
            message="Não foi possível completar a operação. Verifique os dados e tente novamente.",
            status_code=status.HTTP_409_CONFLICT,
            error_code="duplicate_resource",
            details={
                "motivo": "Já existe um registro com estas informações"
            },
            # log interno: registra o campo/valor em conflito (seguro no servidor)
            log_details={
                "campo": field,
                "valor": value
            } if field or value else {}
        )


# fastapi handlers (RFC 7807)

async def gerencia_excecao_app(request: Request, exc: AppException) -> JSONResponse:
    """
    gerenciador para exceções customizadas.
    LOG DETALHADO NO SERVIDOR | RESPOSTA GENÉRICA PARA O CLIENTE.
    """
    
    # log interno detalhados (não pode vazar para cliente)
    
    log_payload = {
        "error_id": exc.error_id,
        "error_code": exc.error_code,
        "status_code": exc.status_code,
        "path": request.url.path,
        "method": request.method,
        "client_ip": request.client.host if request.client else None,
        "user_agent": request.headers.get("user-agent", ""),
        "error_message": exc.message,  
        "details": exc.details,
        "log_details": exc.log_details,
    }
    
    # log com nível apropriado
    if exc.status_code >= 500:
        logger.error("Erro interno do servidor", extra=log_payload, exc_info=True)
    elif exc.status_code >= 400:
        logger.warning("Erro na requisição", extra=log_payload)
    else:
        logger.info("Exceção tratada", extra=log_payload)
    
    # resposta para o cliente sem dados sensíveis
    
    response = {
        "type": f"https://api.agendavet.com/errors/{exc.error_code}",
        "title": exc.message,
        "status": exc.status_code,
        "detail": exc.details or {},
        "instance": request.url.path,
        "error_id": exc.error_id,  # <-- ID para rastreamento 
        "timestamp": request.state.request_time if hasattr(request.state, 'request_time') else None
    }
    
    return JSONResponse(
        status_code=exc.status_code,
        content=response
    )


async def gerencia_erro_validacao(request: Request, exc: RequestValidationError) -> JSONResponse:
    """
    gerenciamento de erros de validação do pydantic.
    """
    
    # extração de erros de validação (seguro - são regras, não dados)
    errors = []
    for error in exc.errors():
        field = ".".join(str(loc) for loc in error["loc"])
        errors.append({
            "field": field,
            "message": error["msg"],
            "type": error["type"]
        })
    
    # log interno
    logger.warning(
        "Erro de validação",
        extra={
            "path": request.url.path,
            "method": request.method,
            "client_ip": request.client.host if request.client else None,
            "errors": errors
        }
    )
    
    # response com omissão de dados sensíveis
    response = {
        "type": "https://api.agendavet.com/errors/validation_error",
        "title": "Erro de validação nos dados enviados",
        "status": status.HTTP_422_UNPROCESSABLE_ENTITY,
        "detail": "Um ou mais campos não atendem aos requisitos de validação.",
        "errors": errors,  # campos e regras, não valores
        "instance": request.url.path
    }
    
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content=response
    )


# handler de fallback

async def gerencia_excecao_generica(request: Request, exc: Exception) -> JSONResponse:
    """
    handler para quaisquer exceções não tratadas
    nunca vaza stack trace ou detalhes internos.
    """
    
    error_id = str(uuid.uuid4())
    
    # log interno 
    logger.error(
        "Erro inesperado - contate o administrador",
        extra={
            "error_id": error_id,
            "path": request.url.path,
            "method": request.method,
            "client_ip": request.client.host if request.client else None,
            "error_type": type(exc).__name__,
            "error_message": str(exc),
        },
        exc_info=True  # stack trace APENAS no log
    )
    
    # resposta genérica - sem detalhametno
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "type": "https://api.agendavet.com/errors/internal_error",
            "title": "Erro interno do servidor",
            "status": status.HTTP_500_INTERNAL_SERVER_ERROR,
            "detail": "Ocorreu um erro inesperado. Nossa equipe foi notificada.",
            "instance": request.url.path,
            "error_id": error_id  # <-- ID para rastreamento
        }
    )