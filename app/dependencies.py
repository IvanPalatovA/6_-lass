from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from .database import SessionFabric
from .repository import OrderRepository, UserRepository
from .service import OrderService


def get_db() -> Iterator[Session]:
    with SessionFabric() as session:
        yield session


ServiceDep = Annotated[Session, Depends(get_db)]


def get_order_service(session: ServiceDep) -> OrderService:
    return OrderService(
        session=session,
        us_repo=UserRepository(session),
        or_repo=OrderRepository(session),
    )


OrderServiceDep = Annotated[OrderService, Depends(get_order_service)]
