from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload
from .models import Order, OrderID, StatusProgress, User, UserEmail, UserID


class UserRepository:
    def __init__(self, session: Session):
        self.session = session

    def create_user(self, user: User) -> User:
        self.session.add(user)
        self.session.flush()
        return user

    def find_by_id(self, user_id: UserID) -> User | None:
        return self.session.get(User, user_id)
    
    def find_all_users(self) -> list[User]:
        stmt = select(User)
        return list(self.session.scalars(stmt).all())

    def find_all_users_with_orders(self) -> list[User]:
        stmt = select(User).options(selectinload(User.orders))
        return list(self.session.scalars(stmt).all())

    def find_by_email(self, user_email: UserEmail) -> User | None:
        stmt = select(User).where(User.email == user_email)
        return self.session.scalar(stmt)

    # def get_balance(self, user_id: UserID) -> Decimal | None:
    #     user: User | None = self.session.get(User, user_id)
    #     return user.balance
    def charge(self, amount: Decimal, user: User):
        user.balance -= amount


class OrderRepository:
    def __init__(self, session: Session):
        self.session = session

    def find_by_id(self, id_order: OrderID) -> Order | None:
        return self.session.get(Order, id_order)

    def create_order(self, ord: Order) -> Order:
        self.session.add(ord)
        return ord

    def find_by_user_id(self, id_user: UserID) -> list[Order] | None:
        stmp = select(Order).where(Order.user_id == id_user)
        return list(self.session.scalars(stmp).all())

    def update_status(self, ord: Order, status: StatusProgress) -> Order | None:
        # ord.status = status
        return ord
