from decimal import Decimal

from .models import OrderID, UserEmail, UserID


class UserNotFoundError(Exception):
    def __init__(self, unified_id_user: UserID | UserEmail):
        self.unified_id_user = unified_id_user
        if isinstance(self.unified_id_user, UserID):
            super().__init__(f"Пользователь с ID {self.unified_id_user} не найден")
        else:
            super().__init__(f"Пользователь с email {self.unified_id_user} не найден")


class OrderNotFoundError(Exception):
    def __init__(self, order_id: OrderID):
        self.order_id = order_id
        super().__init__(f"Заказ с номер {self.order_id} не найден")


class NotEnoughMoneyForOrder(Exception):
    def __init__(
        self, client_id: UserID, client_balance: Decimal, order_balance: Decimal
    ):
        self.id = client_id
        self.client_balance: Decimal = client_balance
        self.order_balance: Decimal = order_balance
        super().__init__(
            f"У пользователя c ID={self.id} не хватает баланса для совершения заказа на сумму {self.order_balance}. Сумма на балансе {self.client_balance}"
        )


class UserAlreadyExist(Exception):
    def __init__(self, email: UserEmail):
        self.email = email
        super().__init__(f"Пользователь с email={self.email}")


class OrderWithUnprocessedAmount(Exception):
    def __init__(self, amount: Decimal):
        self.amount = amount
        super().__init__(
            f"Стоимость заказа ({self.amount}) не может быть меньше или равна 0"
        )
