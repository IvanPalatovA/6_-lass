from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.exceptions import (
    NotEnoughMoneyForOrder,
    OrderNotFoundError,
    OrderWithUnprocessedAmount,
    UserAlreadyExist,
    UserNotFoundError,
)
from routers.orders import router_ord
from routers.users import router_usr

app = FastAPI(
    title="Сервис по учету заказов и балансу пользователей",
    description="Сохраняет всех пользователей, а также совершенные ими заказы. Дает возможность находить каждую сущность, создавать, а также менять баланс",
    version="0.1",
)
app.include_router(router_ord)
app.include_router(router_usr)


@app.exception_handler(UserNotFoundError)
async def user_not_found_error(request: Request, exc: UserNotFoundError):
    return JSONResponse(status_code=404, content={"detail": str(exc)})


@app.exception_handler(OrderNotFoundError)
async def order_not_found_error(request: Request, exc: OrderNotFoundError):
    return JSONResponse(status_code=404, content={"detail": str(exc)})


@app.exception_handler(NotEnoughMoneyForOrder)
async def not_enough_money_for_order_handler(
    request: Request, exc: NotEnoughMoneyForOrder
):
    return JSONResponse(status_code=409, content={"detail": str(exc)})


@app.exception_handler(UserAlreadyExist)
async def user_already_exists_handler(request: Request, exc: UserAlreadyExist):
    return JSONResponse(status_code=409, content={"detail": str(exc)})


@app.exception_handler(OrderWithUnprocessedAmount)
async def order_with_unprocessed_amount_handler(
    request: Request, exc: OrderWithUnprocessedAmount
):
    return JSONResponse(status_code=422, content={"detail": str(exc)})
