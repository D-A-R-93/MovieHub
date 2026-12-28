from __future__ import annotations

from fastapi import APIRouter, Response

from app.api.dependencies import SettingsDep
from app.modules.auth.cookies import clear_auth_cookies
from app.modules.auth.dependencies import (
    AuthServiceDep,
    CookieAuthDep,
    CurrentAuthDep,
    RequestContextDep,
    UserServiceDep,
)
from app.modules.users.schemas import (
    DeleteAccountRequest,
    PreferencesUpdateRequest,
    ProfileUpdateRequest,
    UserResponse,
)

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me", response_model=UserResponse)
async def get_me(
    response: Response,
    auth: CurrentAuthDep,
) -> UserResponse:
    response.headers["Cache-Control"] = "no-store"
    return UserResponse.model_validate(auth.user)


@router.patch("/me/profile", response_model=UserResponse)
async def update_my_profile(
    payload: ProfileUpdateRequest,
    response: Response,
    auth: CookieAuthDep,
    service: UserServiceDep,
) -> UserResponse:
    user = await service.update_profile(auth.user, payload)
    response.headers["Cache-Control"] = "no-store"
    return UserResponse.model_validate(user)


@router.patch("/me/preferences", response_model=UserResponse)
async def update_my_preferences(
    payload: PreferencesUpdateRequest,
    response: Response,
    auth: CookieAuthDep,
    service: UserServiceDep,
) -> UserResponse:
    user = await service.update_preferences(auth.user, payload)
    response.headers["Cache-Control"] = "no-store"
    return UserResponse.model_validate(user)


@router.delete("/me", status_code=204)
async def delete_my_account(
    payload: DeleteAccountRequest,
    auth: CookieAuthDep,
    ctx: RequestContextDep,
    auth_service: AuthServiceDep,
    settings: SettingsDep,
) -> Response:
    await auth_service.delete_account(
        user=auth.user,
        current_password=payload.current_password,
        ctx=ctx,
    )
    response = Response(status_code=204)
    response.headers["Cache-Control"] = "no-store"
    clear_auth_cookies(response, settings)
    return response
