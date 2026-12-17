from fastapi import APIRouter

from app.dependencies import OrderServiceDep
from app.models import CreateOrder, OrderID, OrderResponse

router_ord = APIRouter(prefix="/orders")


@router_ord.get("/{id}", response_model=OrderResponse)
async def get_order_by_id(id: OrderID, service: OrderServiceDep):
    return service.find_order(order_id=id)


@router_ord.post("", response_model=OrderResponse)
async def create_order(order: CreateOrder, service: OrderServiceDep):
    return service.create_order(order)
