from __future__ import annotations

from typing import Annotated

from fastapi import Depends

from app.api.dependencies import DbSessionDep
from app.modules.catalog.repository import CatalogRepository
from app.modules.catalog.service import CatalogService


def get_catalog_service(session: DbSessionDep) -> CatalogService:
    return CatalogService(CatalogRepository(session))


CatalogServiceDep = Annotated[CatalogService, Depends(get_catalog_service)]
