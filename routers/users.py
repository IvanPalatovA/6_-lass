from typing import Annotated

from fastapi import APIRouter, Query

# from ..service import OrderService
from app.dependencies import OrderServiceDep
from app.models import BalanceChangeRequest, ResponceUser, UserEmail, UserID

router_usr = APIRouter(prefix="/users")


@router_usr.get("/{id}", response_model=ResponceUser)
async def get_user_by_id(id: UserID, service: OrderServiceDep):
    return service.find_user_by_id(id)


@router_usr.get("/", response_model=ResponceUser)
async def get_user_by_email(
    service: OrderServiceDep, email: Annotated[UserEmail, Query()]
):
    return service.find_user_by_email(email)


@router_usr.post("/", response_model=ResponceUser)
async def create_user(service: OrderServiceDep, email: Annotated[UserEmail, Query()]):
    return service.create_user(email)


@router_usr.post("/{id}/balance")
async def change_user_balance(
    service: OrderServiceDep, id: UserID, body: BalanceChangeRequest
):
    return service.add_balance(user_id=id, amount=body.amount)
