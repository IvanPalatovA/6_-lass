# Отчёт по домашнему заданию: SQLAlchemy и Alembic

**Репозиторий (GitLab):** `[TODO: вставь ссылку на репозиторий в GitLab]`

---

## Часть 1. Обязательная практическая реализация

### 1. Модели, функции доступа и репозитории
Реализованы ORM-модели в [`app/models.py`](app/models.py):
- `User` (таблица `users`): `id` (PK), `email` (`String(320)`, `nullable=False`, `unique=True`), `balance` (`Numeric(12, 2)`, `default=Decimal("0.00")`, `server_default=text("0.00")`), связь `orders: Mapped[list["Order"]] = relationship(back_populates="user")`.
- `Order` (таблица `orders`): `id` (PK), `user_id` (`ForeignKey("users.id")`), `amount` (`Numeric(12, 2)`), `status` (`String(20)`, `nullable=False`, `default="pending"`, `server_default=text("'pending'")`), связь `user: Mapped[User] = relationship(back_populates="orders")`.

Репозитории реализованы в [`app/repository.py`](app/repository.py) и получают внедрённую `Session`, не создавая сессий и не вызывая `commit()` / `rollback()`:
- `UserRepository`: `create_user`, `find_by_id`, `find_by_email`, `find_all_users`, `find_all_users_with_orders`, `charge`.
- `OrderRepository`: `find_by_id`, `create_order`, `find_by_user_id`, `update_status`.

Бизнес-проверки (положительность суммы `cost <= 0`, наличие пользователя, достаточность баланса `balance >= cost`) вынесены в сервисный слой (`OrderService` в [`app/service.py`](app/service.py)).

---

### 2. Начальная миграция
Начальная миграция [`alembic/versions/a6f5377fa228_initial.py`](alembic/versions/a6f5377fa228_initial.py) создаёт таблицы `users` и `orders` с первичными ключами (`id`), уникальным ограничением на `users.email`, внешним ключом `orders.user_id -> users.id`, типами `Numeric(12, 2)` и `NOT NULL` ограничениями. Применена на пустой БД PostgreSQL, после чего проверено создание пользователя и заказа через приложение.

---

### 3. Статус заказа и проверка цикла миграций
В [`alembic/env.py`](alembic/env.py) выполнен импорт `from app.models import Base` до `target_metadata = Base.metadata` и `context.configure(...)`, благодаря чему модели `User` и `Order` регистрируются в `Base.metadata` к моменту сравнения и `autogenerate`.

Миграция [`alembic/versions/89ebba2870e3_addstatusprogress.py`](alembic/versions/89ebba2870e3_addstatusprogress.py):
- `upgrade()`: добавляет `orders.status` (`sa.String(length=20)`, `nullable=False`, `server_default=sa.text("'pending'")`), что позволяет безопасно применить миграцию при уже существующих строках в `orders`.
- `downgrade()`: выполняет `op.drop_column("orders", "status")`.

**Проверка цепочки на БД с существующими заказами (`upgrade → downgrade → upgrade`):**
1. `alembic upgrade head` — колонка `orders.status` добавлена, все существующие заказы получили значение `'pending'`.
2. `alembic downgrade -1` — колонка `orders.status` удалена из таблицы `orders` (при попытке обращения старого кода к `orders.status` возникает `UndefinedColumn`).
3. `alembic upgrade head` — колонка `orders.status` добавлена повторно, у всех существующих строк снова установлено `'pending'`.

> **Важное замечание о потере данных:** `downgrade` безвозвратно удаляет столбец `status` вместе со всеми накопленными в нём значениями (например, `START`, `READY`), а повторный `upgrade` выставляет всем существующим строкам только серверное значение по умолчанию `'pending'`. Таким образом, цикл `upgrade → downgrade → upgrade` не является обратимым восстановлением данных без потерь.

---

### 4. Граница транзакции и тест с намеренным сбоем (injected failure)
В [`app/service.py`](app/service.py) метод `OrderService.create_order` управляет одной границей транзакции (`with self.session.begin():`):
1. Проверяет `cost > 0`, находит пользователя и проверяет `balance >= cost`.
2. Списывает баланс (`self.user_repository.charge(cost, user)`).
3. Добавляет заказ (`self.order_repository.create_order(order)`).
4. Фиксирует оба изменения одной транзакцией при выходе из `with self.session.begin():` (или автоматически откатывает при любом исключении).

**Тест со сбоем (injected failure):**
Для проверки атомарности между списанием баланса и созданием заказа подменяется метод `order_repo.create_order` функцией, выбрасывающей `RuntimeError("Injected failure")`. После исключения открывается **новая** `Session` и проверяется, что баланс пользователя не уменьшился, а новый заказ в таблице `orders` отсутствует:

```python
from decimal import Decimal
import pytest
from sqlalchemy import select

from app.dependencies import get_db, get_order_service
from app.models import CreateOrder, Order, User


def test_create_order_rollback_on_injected_failure():
    # Подготовка пользователя
    for session in get_db():
        service = get_order_service(session)
        user = service.create_user("fail_test@example.com")
        service.add_balance(user.id, Decimal("100.00"))
        user_id = user.id

    # Намеренный сбой между списанием баланса и созданием заказа
    def fail_create_order(order):
        raise RuntimeError("Injected failure")

    for session in get_db():
        service = get_order_service(session)
        service.order_repository.create_order = fail_create_order
        with pytest.raises(RuntimeError, match="Injected failure"):
            service.create_order(CreateOrder(user_id=user_id, amount=Decimal("30.00")))

    # Проверка в НОВОЙ сессии
    for check_session in get_db():
        user_after = check_session.get(User, user_id)
        orders_after = check_session.scalars(
            select(Order).where(Order.user_id == user_id)
        ).all()
        assert user_after.balance == Decimal("100.00")
        assert orders_after == []
```

---

### 5. Исправление проблемы N+1 и замер запросов
В [`app/repository.py`](app/repository.py) и [`app/service.py`](app/service.py) реализованы оба варианта:
- **Наивный:** `UserRepository.find_all_users()` (`select(User)`) + `OrderService.naive_all_order_form_users()` с обращением к `user.orders` в цикле.
- **Исправленный:** `UserRepository.find_all_users_with_orders()` (`select(User).options(selectinload(User.orders))`) + `OrderService.all_order_form_users_selectin()`.

В [`test/test.py`](test/test.py) (`pytest -s test/test.py`) выполнен замер на **12 пользователях** (2 существующих + 10 созданных в тесте). Для каждого варианта использовалась **свежая `Session`** через `get_db()` и **сброшенный счётчик** SQL-запросов (`queries.clear()`) на событии `before_cursor_execute`.

**Фактический вывод запуска:**
- **Наивный вариант (`1 + N`):** **13 запросов** (`7.57 мс`):
  1. `SELECT users.id, users.email, users.balance FROM users`
  2–13. 12 отдельных запросов `SELECT orders.id AS orders_id, orders.user_id AS orders_user_id, orders.amount AS orders_amount, orders.status AS orders_status FROM orders WHERE %(param_1)s::INTEGER = orders.user_id`
- **Вариант с `selectinload(User.orders)`:** **2 запроса** (`3.47 мс`):
  1. `SELECT users.id, users.email, users.balance FROM users`
  2. `SELECT orders.user_id AS orders_user_id, orders.id AS orders_id, orders.amount AS orders_amount, orders.status AS orders_status FROM orders WHERE orders.user_id IN (%(primary_keys_1)s::INTEGER, ..., %(primary_keys_12)s::INTEGER)`

---

## Часть 2. Диагностическое ревью (Задания 1–5)

### Задание 1. Ошибка сессии и `rollback`

- **Дефект:** После перехвата исключения при `session.flush()` (например, `IntegrityError` при неуникальном `email`) в блоке `except Exception:` не вызывается `session.rollback()`, а код продолжает работать с той же `session` (`session.add(another); session.commit()`).
- **Нарушенный инвариант:** После ошибки `flush()` текущая транзакция SQLAlchemy переходит в недействительное (сломанное) состояние; продолжать работу в ней без `rollback()` нельзя. Кроме того, важно различать `rollback()` и `close()`: `rollback()` завершает неудачную транзакцию и возвращает сессию в рабочее состояние для следующей транзакции, тогда как `close()` завершает текущую единицу работы, освобождает ресурсы соединения, по умолчанию откатывает незавершённую транзакцию и отсоединяет ORM-объекты (при этом сама `Session` в SQLAlchemy допускает повторное использование после `close()`, но для продолжения работы в рамках той же сессии после ошибки нужен именно `rollback()`).
- **Последствие:** При вызове `session.commit()` для `another` SQLAlchemy выбросит `PendingRollbackError`, так как предыдущая ошибка не была откатана.
- **Исправление:** Внутри `except Exception:` перед добавлением `another` явно вызвать `session.rollback()` (а `session.close()` оставить в `finally` или через `with Session() as session:` для завершения единицы работы).
- **Проверка:** Передать дублирующийся `email` для первого пользователя, поймать исключение, выполнить `session.rollback()`, затем добавить нового уникального пользователя `second@example.com` и вызвать `session.commit()`. В новой сессии убедиться, что второй пользователь сохранён, а первый не продублирован.

---

### Задание 2. Атомарная транзакция

- **Дефект:** В `create_order` присутствуют два раздельных `session.commit()` — первый сразу после `user.balance -= amount`, второй после `session.add(order)`.
- **Нарушенный инвариант:** Атомарность бизнес-операции «списание баланса и создание заказа» (всё должно фиксироваться или откатываться в одной границе транзакции). Также важно учитывать, что **одна транзакция сама по себе не защищает от конкурентного перерасхода баланса** при одновременных запросах без блокировки строки (`SELECT ... FOR UPDATE`) или условного атомарного `UPDATE`.
- **Последствие:** При сбое между первым и вторым `commit()` баланс пользователя уже будет списан в БД, а заказ не появится — данные окажутся в несогласованном состоянии. А при параллельных запросах без блокировки оба запроса могут пройти проверку `user.balance < amount` и увести баланс в минус.
- **Исправление:** Убрать промежуточный `session.commit()`, объединив списание и добавление заказа в одну границу транзакции (`with session.begin():` или один `session.commit()` в конце use case с `rollback()` при ошибке). Для защиты от гонок при конкурентных списаниях использовать `with_for_update()` или атомарный `UPDATE ... WHERE balance >= amount`.
- **Проверка:** Написать тест с искусственным исключением (injected failure) между `user.balance -= amount` и сохранением заказа; после падения открыть **новую** `Session` и убедиться, что баланс остался исходным, а заказ в таблице `orders` не создан.

---

### Задание 3. Граница репозитория и unit of work

В фрагменте присутствуют три дефекта:

#### Дефект 3.1: `self.session.commit()` внутри `OrderRepository.add`
- **Дефект:** Метод репозитория `OrderRepository.add` сам вызывает `self.session.commit()`.
- **Нарушенный инвариант:** Репозитории должны получать общую внедрённую `Session`, не создавать сессии и не вызывать `commit()` / `rollback()`. Владельцем одной транзакции (unit of work) является use case / сервисный слой, потому что только он координирует несколько операций разных репозиториев.
- **Последствие:** Преждевременный `commit()` внутри репозитория разрывает транзакцию и не даёт use case атомарно откатить списание баланса и создание заказа при последующей ошибке.
- **Исправление:** Убрать `self.session.commit()` из `OrderRepository.add`, оставив только `self.session.add(order)` (и при необходимости `self.session.flush()`).
- **Проверка:** Вызвать `create_order` со сбоем после `order_repo.add(...)` и в новой сессии убедиться, что ни изменение баланса, ни заказ не сохранились.

#### Дефект 3.2: `session.rollback()` в конце `create_order`
- **Дефект:** В конце `create_order` безусловно вызывается `session.rollback()`, причём после `order_repo.add(...)`, который уже сделал `commit()`.
- **Нарушенный инвариант:** Use case должен фиксировать успешную транзакцию одним `commit()` (или `with session.begin():`) и делать `rollback()` только при возникновении ошибки.
- **Последствие:** `rollback()` после уже выполненного `commit()` ничего не откатывает, а если убрать `commit()` из репозитория, то безусловный `rollback()` в конце будет откатывать даже успешное создание заказа.
- **Исправление:** Заменить безусловный `session.rollback()` на контекстный менеджер `with session.begin():` (или `try ... session.commit() ... except: session.rollback(); raise`).
- **Проверка:** Выполнить успешный `create_order` и в новой сессии проверить, что баланс уменьшился, а заказ сохранился; при ошибке — оба изменения откатились.

#### Дефект 3.3: Отсутствие валидации пользователя, суммы и достаточности баланса
- **Дефект:** В `create_order` нет проверок `user is None`, `amount <= 0` и `user.balance < amount`.
- **Нарушенный инвариант:** Заказ нельзя создавать для несуществующего пользователя, с неположительной суммой или при недостаточном балансе.
- **Последствие:** Падение с `AttributeError` при `user is None`, создание фиктивных заказов с отрицательной/нулевой суммой (фактически начисляющих баланс при `user.balance -= amount`) или уход баланса в минус.
- **Исправление:** Добавить в начале `create_order` проверки: если `user is None` → ошибка поиска, если `amount <= 0` → ошибка валидации суммы, если `user.balance < amount` → ошибка недостатка средств.
- **Проверка:** Написать тесты на несуществующий `user_id`, `amount <= 0` и `amount > user.balance`, проверяя выброс исключений и неизменность БД в новой сессии.

---

### Задание 4. Ревью Alembic-миграции

#### Дефект 4.1: `nullable=False` без `server_default` и заполнения существующих строк
- **Дефект:** `op.add_column("orders", sa.Column("status", sa.String(length=20), nullable=False))` добавляет обязательную колонку без `server_default` и без ручного заполнения `'pending'` для уже существующих строк. При этом `autogenerate` является только черновиком и не генерирует произвольную миграцию данных (заполнение `'pending'` нужно проверять и дописывать вручную).
- **Нарушенный инвариант:** Нельзя добавить `NOT NULL` колонку в непустую таблицу без значения по умолчанию или пошагового backfill.
- **Последствие:** Миграция упадёт на базе с существующими заказами с ошибкой `NotNullViolation`.
- **Исправление:** Добавить `server_default=sa.text("'pending'")` в `op.add_column` (или добавить колонку nullable, заполнить `'pending'` через `UPDATE`, затем поставить `nullable=False`).
- **Проверка:** Применить `alembic upgrade head` на базе, где уже есть заказы, и убедиться, что у всех старых строк `status == 'pending'`.

#### Дефект 4.2: Неверная таблица в `downgrade()` и потеря данных при откате
- **Дефект:** В `downgrade()` указано `op.drop_column("users", "status")` вместо `"orders"`. Кроме того, даже после исправления таблицы на `"orders"`, `downgrade` полностью удаляет колонку со всеми её значениями, поэтому повторный `upgrade` восстановит только `'pending'`, а не исходные статусы заказов.
- **Нарушенный инвариант:** `downgrade()` должен симметрично откатывать изменения ровно той таблицы, которую менял `upgrade()`.
- **Последствие:** При откате миграция упадёт (в `users` нет колонки `status`), либо удалит не тот столбец.
- **Исправление:** Исправить на `op.drop_column("orders", "status")` и явно учитывать необратимую потерю значений при откате.
- **Проверка:** Прогнать цикл `upgrade → downgrade → upgrade` на базе с заказами: убедиться, что после `downgrade` колонки `orders.status` нет, а после повторного `upgrade` она возвращается со значением `'pending'`.

#### Дефект 4.3: Регистрация моделей в `Base.metadata` в `env.py`
- **Дефект:** Присваивание `target_metadata = Base.metadata` в `env.py` само по себе не гарантирует обнаружение таблиц, если модули с ORM-моделями не импортированы до `context.configure` и `autogenerate`.
- **Нарушенный инвариант:** Модели `User` и `Order` должны быть импортированы и зарегистрированы в `Base.metadata` до передачи метаданных в `context.configure` и запуска `autogenerate` (само по себе присваивание ссылки `target_metadata = Base.metadata` порядок не спасает, если классы моделей ещё не выполнены).
- **Последствие:** Если импорт моделей отсутствует, `Base.metadata` оказывается пустым, и `autogenerate` не видит новых таблиц/колонок (или генерирует `drop_table` для существующих таблиц в БД).
- **Исправление:** Импортировать `from app.models import Base` (или `import app.models`) в `alembic/env.py` до `context.configure`.
- **Проверка:** Запустить `alembic revision --autogenerate` и убедиться, что в черновике миграции отражаются только реальные изменения моделей.

---

### Задание 5. Проблема N+1

- **Дефект:** В первом фрагменте (`users = session.scalars(select(User)).all()`) используется ленивая загрузка связи `user.orders` внутри цикла `for user in users:`.
- **Нарушенный инвариант:** Загрузка списка пользователей и их заказов не должна вызывать отдельный SQL-запрос на каждого пользователя в цикле.
- **Последствие:** При `N` пользователях выполняется `1 + N` SQL-запросов: 1 запрос `SELECT ... FROM users` и `N` отдельных запросов `SELECT ... FROM orders WHERE ... = orders.user_id`. С ростом `N` линейно растут сетевые задержки и нагрузка на БД.
- **Исправление:** Использовать пакетную загрузку через `selectinload`:
  ```python
  users = session.scalars(
      select(User).options(selectinload(User.orders))
  ).all()
  ```
  Тогда выполняются ровно 2 запроса: основной (`SELECT ... FROM users`) и пакетный с `IN` (`SELECT ... FROM orders WHERE orders.user_id IN (...)`).
- **Проверка (описание и результат эксперимента):** На нескольких пользователях (`N = 12`) для каждого варианта открывается **свежая `Session`** (чтобы кэш Identity Map не исказил второй замер) и **сбрасывается счётчик** SQL-запросов:
  - В SQL-журнале наивного варианта подтверждается `1 + N` запросов (`13` запросов: 1 по `users` и 12 одиночных `SELECT ... FROM orders WHERE ... = orders.user_id`).
  - В SQL-журнале варианта с `selectinload` подтверждается пакетная загрузка: ровно `2` запроса (`1` основной по `users` и `1` с условием `WHERE orders.user_id IN (...)`).

