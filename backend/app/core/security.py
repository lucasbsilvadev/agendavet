# backend/app/core/security.py
"""
Módulo de segurança com:
- Hashing de senhas usando Argon2id (mais seguro que bcrypt)
- Geração/validação de JWT tokens
- Cookies HttpOnly para tokens
- Middleware de autenticação
"""

import os
import re
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, Any, Tuple
import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError, InvalidHash
from fastapi import Request, HTTPException, status, Depends
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.config import settings
from app.core.exceptions import (
    AuthenticationError,
    CredencialInvalidaErro,
    UsuarioInativoErro,
    TokenExpiradoErro,
    TokenInvalidoErro,
    PermissaoNegadaErro
)
from app.modules.usuarios.models import Usuario, Papel

# configuração do hasher (argon2id)

_ph = PasswordHasher(
    time_cost=2,           # número de iterações
    memory_cost=102400,    # 100 MB de memória (em KiB)
    parallelism=8,         # 8 threads paralelas
    hash_len=32            # tamanho do hash
)


def hash_senha(senha: str) -> str:
    """
    Gera hash da senha usando Argon2id.
    
    Args:
        senha: Senha em texto plano
        
    Returns:
        Hash da senha no formato Argon2id
    """
    return _ph.hash(senha)


def verificar_senha(senha_plana: str, senha_hash: str) -> bool:
    """
    verifica se a senha plana corresponde ao hash.
    
    args:
        senha_plana: senha em texto plano
        senha_hash: gash armazenado no banco
        
    returns:
        true se a senha corresponde ao hash
        
    raises:
        InvalidCredentialsError: se a senha não corresponder
    """
    try:
        return _ph.verify(senha_hash, senha_plana)
    except (VerificationError, InvalidHash):
        return False


# JWT

def criar_token_payload(usuario_id: str, papeis: list) -> Dict[str, Any]:
    """
    cria o payload do JWT com os dados do usuário.
    
    args:
        usuario_id: UUID do usuário
        papeis: Lista de nomes dos papéis do usuário
        
    returns:
        payload do JWT
    """
    now = datetime.now(timezone.utc)
    
    return {
        "sub": str(usuario_id),
        "roles": papeis,
        "iat": now,
        "exp": now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
        "iss": "agendavet",
        "aud": "agendavet_api"
    }


def criar_token_acesso(usuario_id: str, papeis: list) -> str:
    """
    gera um token de acesso JWT.
    
    args:
        usuario_id: UUID do usuário
        papeis: Lista de nomes dos papéis do usuário
        
    returns:
        token JWT como string
    """
    payload = criar_token_payload(usuario_id, papeis)
    return jwt.encode(
        payload,
        settings.JWT_SECRET_KEY,
        algorithm=settings.ALGORITHM
    )


def criar_token_refresh(usuario_id: str) -> str:
    """
    gera token de refresh (longa duração).
    
    args:
        usuario_id: UUID do usuário
        
    returns:
        token de refresh JWT
    """
    now = datetime.now(timezone.utc)
    
    payload = {
        "sub": str(usuario_id),
        "type": "refresh",
        "iat": now,
        "exp": now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
        "iss": "agendavet",
        "aud": "agendavet_api"
    }
    
    return jwt.encode(
        payload,
        settings.REFRESH_SECRET_KEY,  # chave diferente para refresh tokens
        algorithm=settings.ALGORITHM
    )


def decodificar_token(token: str, is_refresh: bool = False) -> Dict[str, Any]:
    """
    decodifica e valida um token JWT.
    
    args:
        token: token JWT
        is_refresh: se é um token de refresh (usa chave diferente)
        
    returns:
        payload decodificado
        
    raises:
        TokenExpiradoError: se o token expirou
        TokenInvalidoError: se o token é inválido
    """
    secret = settings.REFRESH_SECRET_KEY if is_refresh else settings.JWT_SECRET_KEY
    
    try:
        payload = jwt.decode(
            token,
            secret,
            algorithms=[settings.ALGORITHM],
            audience="agendavet_api",
            issuer="agendavet"
        )
        return payload
    except jwt.ExpiredSignatureError: # posso trocar por assinaturaexpiradaerro?
        raise TokenExpiradoErro()
    except jwt.InvalidTokenError:
        raise TokenInvalidoErro()
    except Exception:
        raise TokenInvalidoErro()


# gerenciamento de cookies

def definir_cookies_acesso(
    response: Response,
    access_token: str,
    refresh_token: Optional[str] = None
) -> None:
    """
    define os cookies HttpOnly, Secure, SameSite=Strict para os tokens.
    
    args:
        response: resposta FastAPI
        access_token: token de acesso JWT
        refresh_token: token de refresh (opcional)
    """
    # cookie do token de acesso
    response.set_cookie(
        key="access_token",
        value=access_token,
        httponly=True,
        secure=settings.COOKIE_SECURE,  
        samesite="strict",
        max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        path="/"
    )
    
    # cookie do token de refresh (se fornecido)
    if refresh_token:
        response.set_cookie(
            key="refresh_token",
            value=refresh_token,
            httponly=True,
            secure=settings.COOKIE_SECURE,
            samesite="strict",
            max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60,
            path="/auth/refresh"  # somente enviado para endpoint de refresh
        )


def limpar_cookies_acesso(response: Response) -> None:
    """
    limpa os cookies de autenticação (logout).
    
    args:
        response: resposta FastAPI
    """
    response.delete_cookie(
        key="access_token",
        path="/"
    )
    response.delete_cookie(
        key="refresh_token",
        path="/auth/refresh"
    )


def extrair_token_do_cookie(request: Request, is_refresh: bool = False) -> str:
    """
    extrai o token do cookie.
    
    args:
        request: Requisição FastAPI
        is_refresh: Se é token de refresh
        
    returns:
        Token JWT
        
    raises:
        AuthenticationError: se o cookie não existir
    """
    cookie_name = "refresh_token" if is_refresh else "access_token"
    token = request.cookies.get(cookie_name)
    
    if not token:
        raise AuthenticationError(
            message="Token de autenticação não encontrado. Faça login novamente."
        )
    
    return token


# middleware de autenticação

async def get_current_user(
    request: Request,
    db: AsyncSession,
    skip_inactive_check: bool = False
) -> Usuario:
    """
    dependência FastAPI que obtém o usuário atual a partir do token JWT.
    verifica se o usuário está ativo a cada requisição.
    
    args:
        request: Requisição FastAPI
        db: Sessão assíncrona do banco
        skip_inactive_check: pular verificação de usuário ativo (ex: para admin)
        
    Returns:
        Usuario autenticado
        
    raises:
        AuthenticationError: se o token é inválido ou usuário inativo
    """
    # extrai token do cookie
    token = extrair_token_do_cookie(request, is_refresh=False)
    
    # decodifica token
    try:
        payload = decodificar_token(token, is_refresh=False)
        usuario_id = payload.get("sub")
        
        if not usuario_id:
            raise TokenInvalidoErro()
            
    except (TokenExpiradoErro, TokenInvalidoErro):
        # tenta refresh token se o access token expirou
        # isso deverá ser tratado no middleware de refresh automático
        raise
    
    # busca usuário no banco
    stmt = select(Usuario).where(Usuario.id == usuario_id)
    result = await db.execute(stmt)
    usuario = result.scalar_one_or_none()
    
    if not usuario:
        raise AuthenticationError(
            message="Usuário não encontrado no sistema."
        )
    
    # verifica se o usuário está ativo (
    if not skip_inactive_check and not usuario.ativo:
        raise UsuarioInativoErro()
    
    # guarda usuário no request state para uso em outros middlewares
    request.state.usuario = usuario
    
    return usuario


async def get_current_user_optional(
    request: Request,
    db: AsyncSession
) -> Optional[Usuario]:
    """
    get_current_user que não levanta exceção.
    é um utilitário para endpoints que podem ser acessados com ou sem autenticação.
    
    args:
        request: requisição FastAPI
        db: sessão assíncrona do banco
        
    returns:
        usuario ou None
    """
    try:
        return await get_current_user(request, db)
    except AuthenticationError:
        return None


# Role-Based-Access-Control (RBAC)

def requer_papeis(*papeis_permitidos: str):
    """
    decorator/dependency para verificar se o usuário tem um dos papéis permitidos.
    
    args:
        roles_permitidos: nomes dos papéis permitidos (ex: 'admin', 'profissional')
        
    returns:
        função de dependência FastAPI
        
    raises:
        PermissiaoNegadaErro: Se o usuário não tem permissão
    """
    async def checa_papeis(usuario: Usuario = Depends(get_current_user)) -> Usuario:
        # obtém nomes dos papéis do usuário
        papeis_usuario = [papel.nome for papel in usuario.papeis]
        
        # ADM tem acesso irrestrito
        if "admin" in papeis_usuario:
            return usuario
        
        # verifica existencia de papel permitido
        for papel in papeis_permitidos:
            if papel in papeis_usuario:
                return usuario
        
        raise PermissaoNegadaErro()
    
    return checa_papeis


# helpers de validação CPF

def validar_cpf(cpf: str) -> bool:
    """
    valida CPF no formato XXX.XXX.XXX-XX.
    
    args:
        cpf: CPF com máscara
        
    returns:
        true se o formato é válido, false por padrão
        
    raises:
        falso sempre que fora de padrão
    """

    if not cpf:
        return False
    
    # remoção de caracteres especiais "." "-"
    cpf_limpo = re.sub(r'[^\d]', '', cpf)
    
    # verifica se tem 11 dígitos
    if len(cpf_limpo) != 11:
        return False
    
    # verifica se todos os dígitos são iguais (CPF inválido)
    if len(set(cpf_limpo)) == 1:
        return False
    
    # validação do primeiro dígito verificador
    try:
        soma = sum(int(cpf_limpo[i]) * (10 - i) for i in range(9))
        digito_verificador1 = 11 - (soma % 11)
        if digito_verificador1 >= 10:
            digito_verificador1 = 0
            
        if int(cpf_limpo[9]) != digito_verificador1:
            return False
        
        # validação do segundo dígito verificador
        soma = sum(int(cpf_limpo[i]) * (11 - i) for i in range(10))
        digito_verificador2 = 11 - (soma % 11)
        if digito_verificador2 >= 10:
            digito_verificador2 = 0
            
        if int(cpf_limpo[10]) != digito_verificador2:
            return False
        
        return True
    except (ValueError, TypeError):
        return False


# anonimização de dados (LGPD)

def mascarar_cpf(cpf: str) -> str:
    """
    máscara parcial do CPF para LGPD.
    ex: 123.456.789-00 -> 123.***.***-00
    
    args:
        cpf: CPF completo
        
    returns:
        CPF com máscara parcial
    """
    if not cpf:
        return ""
    
    # remove máscara se existir
    cpf_limpo = re.sub(r'[^\d]', '', cpf)
    
    if len(cpf_limpo) != 11:
        return cpf
    
    return f"{cpf_limpo[:3]}.***.***-{cpf_limpo[-2:]}"