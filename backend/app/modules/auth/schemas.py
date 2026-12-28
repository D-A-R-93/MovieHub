from __future__ import annotations

from pydantic import BaseModel

from app.modules.users.schemas import UserResponse


class AuthResponse(BaseModel):
    user: UserResponse
    csrf_token: str
