from decimal import Decimal
from enum import Enum
from typing import TypeAlias

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import ForeignKey, Numeric, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


# StatusProgress: TypeAlias = str
class StatusProgress(str, Enum):
    start = "START"
    pending = "PENDING"
    ready = "READY"


UserID: TypeAlias = int
UserEmail: TypeAlias = str
OrderID: TypeAlias = int


class User(Base):
    __tablename__ = "users"

    id: Mapped[UserID] = mapped_column(primary_key=True)
    email: Mapped[UserEmail] = mapped_column(String(320), nullable=False, unique=True)
    balance: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00"), server_default=text("0.00")
    )
    orders: Mapped[list["Order"]] = relationship(back_populates="user")


class BalanceChangeRequest(BaseModel):
    amount: Decimal


class Order(Base):
    __tablename__ = "orders"

    id: Mapped[OrderID] = mapped_column(primary_key=True)
    user_id: Mapped[UserID] = mapped_column(ForeignKey("users.id"))
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    status: Mapped[StatusProgress] = mapped_column(
        String(20), nullable=False, default="pending", server_default=text("'pending'")
    )
    user: Mapped[User] = relationship(back_populates="orders")


class ResponceUser(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UserID
    email: UserEmail = Field(max_length=320, min_length=1)
    balance: Decimal = Field(ge=0, le=9_999_999_999.99)


class OrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    amount: Decimal
    status: str


class CreateOrder(BaseModel):
    user_id: UserID
    amount: Decimal = Field(gt=0, le=9_999_999_999.99)
