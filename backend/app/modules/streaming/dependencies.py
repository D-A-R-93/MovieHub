from __future__ import annotations

from typing import Annotated

from fastapi import Depends

from app.api.dependencies import DbSessionDep, SettingsDep
from app.modules.catalog.repository import CatalogRepository
from app.modules.streaming.repository import StreamingRepository
from app.modules.streaming.service import StreamingService


def get_streaming_service(
    session: DbSessionDep,
    settings: SettingsDep,
) -> StreamingService:
    return StreamingService(
        StreamingRepository(session),
        CatalogRepository(session),
        settings,
    )


StreamingServiceDep = Annotated[StreamingService, Depends(get_streaming_service)]
