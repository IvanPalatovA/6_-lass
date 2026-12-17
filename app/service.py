import time
from decimal import Decimal

from sqlalchemy.orm import Session

from .exceptions import (
    NotEnoughMoneyForOrder,
    OrderNotFoundError,
    OrderWithUnprocessedAmount,
    UserAlreadyExist,
    UserNotFoundError,
)
from .models import CreateOrder, Order, OrderID, User, UserEmail, UserID
from .repository import OrderRepository, UserRepository


class OrderService:
    def __init__(
        self, session: Session, us_repo: UserRepository, or_repo: OrderRepository
    ):
        self.session = session
        self.user_repository: UserRepository = us_repo
        self.order_repository: OrderRepository = or_repo

    def get_user_or_raise(self, identificator: UserEmail | UserID) -> User:
        if isinstance(identificator, UserID):
            user: User | None = self.user_repository.find_by_id(identificator)
            if user is None:
                raise UserNotFoundError(identificator)
            return user
        else:
            user: User | None = self.user_repository.find_by_email(identificator)
            if user is None:
                raise UserNotFoundError(identificator)
            return user

    def create_order(self, order_info: CreateOrder) -> Order:
        user_id: UserID = order_info.user_id
        with self.session.begin():
            user: User = self.get_user_or_raise(user_id)
            balance: Decimal = user.balance
            cost: Decimal = order_info.amount
            if cost <= 0:
                raise OrderWithUnprocessedAmount(cost)
            if balance >= cost:
                order: Order = Order(user_id=user_id, amount=cost)
                self.user_repository.charge(cost, user)
                self.order_repository.create_order(order)
            else:
                raise NotEnoughMoneyForOrder(user_id, balance, cost)

            self.session.flush()
        return order

    def find_order(self, order_id: OrderID) -> Order:
        order: Order | None = self.order_repository.find_by_id(order_id)
        if order is None:
            raise OrderNotFoundError(order_id=order_id)
        return order

    def find_user_by_id(self, user_id: UserID):
        user: User | None = self.get_user_or_raise(user_id)
        return user

    def find_user_by_email(self, email: UserEmail):
        user: User | None = self.get_user_or_raise(email)
        return user

    def create_user(self, email: UserEmail):
        with self.session.begin():
            if self.user_repository.find_by_email(email) is not None:
                raise UserAlreadyExist(email)
            user: User = self.user_repository.create_user(User(email=email))
        return user

    def add_balance(self, user_id: UserID | UserEmail, amount: Decimal):
        with self.session.begin():
            user: User = self.get_user_or_raise(user_id)
            self.user_repository.charge(-1 * amount, user)

    def naive_all_order_form_users(self) -> dict[UserEmail, list[Decimal]]:
        time_str = time.perf_counter()
        users: list[User] = self.user_repository.find_all_users()
        dict = {user.email: [order.amount for order in user.orders] for user in users}
        time_end = time.perf_counter()
        print(f"{(time_end - time_str) * 1000}мс")
        return dict

    def all_order_form_users_selectin(self) -> dict[UserEmail, list[Decimal]]:
        time_str = time.perf_counter()
        users: list[User] = self.user_repository.find_all_users_with_orders()
        time_end = time.perf_counter()
        print(f"{(time_end - time_str) * 1000}мс")
        return {user.email: [order.amount for order in user.orders] for user in users}
