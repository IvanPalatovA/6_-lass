from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import event, select

from app.database import engine
from app.dependencies import get_db, get_order_service
from app.models import CreateOrder, Order, User


def test_n_plus_one():
    tag = uuid4().hex[:8]
    for session in get_db():
        service = get_order_service(session)
        for i in range(10):
            user = service.create_user(f"u_{tag}_{i}@test.ru")
            service.add_balance(user.id, Decimal("100.00"))
            service.create_order(CreateOrder(user_id=user.id, amount=Decimal("10.00")))

    queries = []

    @event.listens_for(engine, "before_cursor_execute")
    def log_sql(conn, cursor, statement, params, context, executemany):
        queries.append(statement)

    queries.clear()
    for session in get_db():
        naive = get_order_service(session).naive_all_order_form_users()
    naive_count = len(queries)
    print("Наивный (1 + N):", naive_count, queries)

    queries.clear()
    for session in get_db():
        selectin = get_order_service(session).all_order_form_users_selectin()
    selectin_count = len(queries)
    print("selectinload (2):", selectin_count, queries)

    event.remove(engine, "before_cursor_execute", log_sql)

    assert selectin == naive
    assert naive_count == 1 + len(naive)
    assert selectin_count == 2


def test_create_order_rollback_on_injected_failure():
    tag = uuid4().hex[:8]
    for session in get_db():
        service = get_order_service(session)
        user = service.create_user(f"fail_{tag}@test.ru")
        service.add_balance(user.id, Decimal("100.00"))
        user_id = user.id

    def fail_create_order(order):
        raise RuntimeError("Injected failure")

    for session in get_db():
        service = get_order_service(session)
        service.order_repository.create_order = fail_create_order
        with pytest.raises(RuntimeError, match="Injected failure"):
            service.create_order(CreateOrder(user_id=user_id, amount=Decimal("30.00")))

    for check_session in get_db():
        user_after = check_session.get(User, user_id)
        orders_after = check_session.scalars(
            select(Order).where(Order.user_id == user_id)
        ).all()
        assert user_after is not None
        assert user_after.balance == Decimal("100.00")
        assert orders_after == []
