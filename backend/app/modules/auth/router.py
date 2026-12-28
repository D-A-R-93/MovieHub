from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response

from app.api.dependencies import SettingsDep
from app.core.errors import AppError, error_response
from app.modules.auth.cookies import (
    ACCESS_COOKIE_NAME,
    REFRESH_COOKIE_NAME,
    clear_auth_cookies,
    set_auth_cookies,
    set_csrf_cookie,
)
from app.modules.auth.dependencies import (
    AuthServiceDep,
    RequestContextDep,
    verify_csrf,
)
from app.modules.auth.schemas import AuthResponse
from app.modules.auth.security import generate_csrf_token
from app.modules.auth.service import AuthResult
from app.modules.users.schemas import (
    CsrfResponse,
    LoginRequest,
    RegisterRequest,
    UserResponse,
)

router = APIRouter(prefix="/auth", tags=["auth"])


def _auth_response(result: AuthResult) -> AuthResponse:
    return AuthResponse(
        user=UserResponse.model_validate(result.user),
        csrf_token=result.csrf_token,
    )


def _apply_auth_cookies(
    response: Response,
    *,
    result: AuthResult,
    settings: SettingsDep,
) -> None:
    response.headers["Cache-Control"] = "no-store"
    set_auth_cookies(
        response,
        access_token=result.access_token,
        refresh_token=result.refresh_token,
        csrf_token=result.csrf_token,
        settings=settings,
    )


@router.get("/csrf", response_model=CsrfResponse)
async def get_csrf_token(
    response: Response,
    settings: SettingsDep,
) -> CsrfResponse:
    csrf_token = generate_csrf_token()
    set_csrf_cookie(response, csrf_token=csrf_token, settings=settings)
    response.headers["Cache-Control"] = "no-store"
    return CsrfResponse(csrf_token=csrf_token)


@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=201,
    dependencies=[Depends(verify_csrf)],
)
async def register(
    payload: RegisterRequest,
    response: Response,
    settings: SettingsDep,
    ctx: RequestContextDep,
    service: AuthServiceDep,
) -> AuthResponse:
    result = await service.register(payload, ctx)
    _apply_auth_cookies(response, result=result, settings=settings)
    return _auth_response(result)


@router.post(
    "/login",
    response_model=AuthResponse,
    dependencies=[Depends(verify_csrf)],
)
async def login(
    payload: LoginRequest,
    response: Response,
    settings: SettingsDep,
    ctx: RequestContextDep,
    service: AuthServiceDep,
) -> AuthResponse:
    result = await service.login(payload, ctx)
    _apply_auth_cookies(response, result=result, settings=settings)
    return _auth_response(result)


@router.post(
    "/refresh",
    response_model=AuthResponse,
    dependencies=[Depends(verify_csrf)],
)
async def refresh(
    request: Request,
    response: Response,
    settings: SettingsDep,
    ctx: RequestContextDep,
    service: AuthServiceDep,
) -> AuthResponse | Response:
    try:
        result = await service.refresh(
            request.cookies.get(REFRESH_COOKIE_NAME),
            ctx,
        )
    except AppError as exc:
        if exc.code != "invalid_refresh_token":
            raise
        error = error_response(
            request,
            status_code=exc.status_code,
            code=exc.code,
            message=exc.message,
            headers=exc.headers,
        )
        clear_auth_cookies(error, settings)
        return error
    _apply_auth_cookies(response, result=result, settings=settings)
    return _auth_response(result)


@router.post("/logout", status_code=204, dependencies=[Depends(verify_csrf)])
async def logout(
    request: Request,
    settings: SettingsDep,
    ctx: RequestContextDep,
    service: AuthServiceDep,
) -> Response:
    await service.logout(
        refresh_token=request.cookies.get(REFRESH_COOKIE_NAME),
        access_token=request.cookies.get(ACCESS_COOKIE_NAME),
        ctx=ctx,
    )
    response = Response(status_code=204)
    response.headers["Cache-Control"] = "no-store"
    clear_auth_cookies(response, settings)
    return response
