from __future__ import annotations

from dataclasses import fields, is_dataclass
from datetime import datetime
from enum import Enum
from typing import Any, get_args, get_origin

from postgres_driver import PostgresDriver
from models.users import User, UserStatus
from models.tables import Table
from models.booking import Booking

from crud import (
    create_user,
    get_user_by_id,
    get_all_users,
    get_user_by_email,
    update_user,
    delete_user,
    create_table,
    get_table_by_id,
    get_all_tables,
    get_tables_by_location,
    get_tables_available,
    update_table,
    delete_table,
    create_booking,
    get_booking_by_id,
    get_all_bookings,
    get_bookings_by_user,
    get_bookings_by_table,
    update_booking,
    delete_booking,
    check_table_availability,
    create_booking_safe,
    update_booking_safe,
)


def _python_type_to_pg(ann: Any) -> str:
    origin = get_origin(ann)
    args = get_args(ann)

    if origin is not None and type(None) in args:
        inner = next(a for a in args if a is not type(None))  # noqa: E721
        return _python_type_to_pg(inner)

    if ann is int:
        return "INT"
    if ann is bool:
        return "BOOLEAN"
    if ann is str:
        return "TEXT"
    if ann is datetime:
        return "TIMESTAMP"
    if isinstance(ann, type) and issubclass(ann, Enum):
        return "TEXT"
    return "TEXT"


def _quote(name: str) -> str:
    """Экранировать идентификатор для PostgreSQL (защита от зарезервированных слов)."""
    return f'"{name}"'


def create_table_from_model(
    model_cls: type,
    table_name: str,
    driver: PostgresDriver | None = None,
    primary_key: str = "id",
) -> str:
    if not is_dataclass(model_cls):
        raise TypeError("model_cls должен быть dataclass‑моделью")

    column_defs: list[str] = []
    for f in fields(model_cls):
        col_name = f.name
        col_type = _python_type_to_pg(f.type)
        quoted = _quote(col_name)
        col_def = f"{quoted} {col_type}"
        if col_name == primary_key:
            col_def = f"{quoted} SERIAL PRIMARY KEY"
        column_defs.append(col_def)
    columns_sql = ",\n  ".join(column_defs)
    quoted_table = _quote(table_name)
    sql = f"CREATE TABLE IF NOT EXISTS {quoted_table} (\n  {columns_sql}\n);"

    if driver is not None:
        driver.execute(sql, fetch=False)

    return sql


def create_tables() -> None:
    db = PostgresDriver()

    try:
        create_table_from_model(User, "users", driver=db)
        print("Таблица 'users' проверена/создана.")

        create_table_from_model(Table, "tables", driver=db)
        print("Таблица 'tables' проверена/создана.")

        create_table_from_model(Booking, "booking", driver=db)
        print("Таблица 'booking' проверена/создана.")
    except Exception as e:
        print("Ошибка при создании таблиц:", e)
        raise


def seed_demo_data() -> None:
    """Создать демонстрационные данные: пользователей, столы и бронирования."""
    db = PostgresDriver()

    # На всякий случай очищаем таблицы, чтобы демо не дублировалось.
    db.execute('TRUNCATE TABLE "booking" RESTART IDENTITY CASCADE', fetch=False)
    db.execute('TRUNCATE TABLE "tables" RESTART IDENTITY CASCADE', fetch=False)
    db.execute('TRUNCATE TABLE "users" RESTART IDENTITY CASCADE', fetch=False)

    # Пользователи (3+)
    u1 = create_user(
        db,
        User(
            email="anna@example.com",
            password="secret1",
            first_name="Анна",
            last_name="Иванова",
            status=UserStatus.ACTIVE,
        ),
    )
    u2 = create_user(
        db,
        User(
            email="boris@example.com",
            password="secret2",
            first_name="Борис",
            last_name="Петров",
            status=UserStatus.ACTIVE,
        ),
    )
    u3 = create_user(
        db,
        User(
            email="vika@example.com",
            password="secret3",
            first_name="Вика",
            last_name="Сидорова",
            status=UserStatus.PENDING,
        ),
    )

    # Столы (3+)
    t1 = create_table(
        db,
        Table(number=1, seats=2, location="зал 1"),
    )
    t2 = create_table(
        db,
        Table(number=2, seats=4, location="зал 1"),
    )
    t3 = create_table(
        db,
        Table(number=3, seats=6, location="зал 2"),
    )

    # Бронирования (2+)
    create_booking(
        db,
        Booking(
            user_id=u1.id or 1,
            table_id=t1.id or 1,
            guests_count=2,
            comment="У окна",
        ),
    )
    create_booking(
        db,
        Booking(
            user_id=u2.id or 2,
            table_id=t2.id or 2,
            guests_count=4,
            comment="День рождения",
        ),
    )

    # Покажем все бронирования в консоли
    bookings = get_all_bookings(db)
    print("Текущие бронирования в БД:")
    for b in bookings:
        print(f"- id={b.id}, user_id={b.user_id}, table_id={b.table_id}, guests={b.guests_count}")


def check_crud() -> None:
    """Проверка CRUD для всех трёх моделей: запись, чтение, обновление, удаление."""
    db = PostgresDriver()
    errors: list[str] = []

    # --- Users: create, read, get_by_id, get_by_email, update, delete ---
    try:
        u = create_user(
            db,
            User(
                email="crud_check_user@test.com",
                password="x",
                first_name="Чек",
                last_name="Юзер",
                status=UserStatus.ACTIVE,
            ),
        )
        assert u.id is not None
        u2 = get_user_by_id(db, u.id)
        assert u2 is not None and u2.email == u.email
        u3 = get_user_by_email(db, "crud_check_user@test.com")
        assert u3 is not None and u3.id == u.id
        update_user(db, u.id, User(email=u.email, password=u.password, first_name="ЧекОбновлён", last_name=u.last_name, status=u.status))
        u4 = get_user_by_id(db, u.id)
        assert u4 is not None and u4.first_name == "ЧекОбновлён"
        n = delete_user(db, u.id)
        assert n == 1
        assert get_user_by_id(db, u.id) is None
    except Exception as e:
        errors.append(f"Users CRUD: {e}")

    # --- Tables: create, read, get_by_id, get_tables_by_location, update, delete ---
    try:
        t = create_table(db, Table(number=999, seats=1, location="зал проверки"))
        assert t.id is not None
        t2 = get_table_by_id(db, t.id)
        assert t2 is not None and t2.number == 999
        loc_tables = get_tables_by_location(db, "зал проверки")
        assert any(x.id == t.id for x in loc_tables)
        update_table(db, t.id, Table(number=998, seats=2, location=t.location, status=t.status, is_active=t.is_active, description=t.description))
        t3 = get_table_by_id(db, t.id)
        assert t3 is not None and t3.number == 998
        n = delete_table(db, t.id)
        assert n == 1
        assert get_table_by_id(db, t.id) is None
    except Exception as e:
        errors.append(f"Tables CRUD: {e}")

    # --- Bookings: create, read, get_by_id, get_by_user, get_by_table, update, delete ---
    try:
        users = get_all_users(db)
        tables_list = get_all_tables(db)
        if not users or not tables_list:
            errors.append("Bookings CRUD: нужен хотя бы один user и один table (запустите seed_demo_data)")
        else:
            uid, tid = users[0].id or 1, tables_list[0].id or 1
            b = create_booking(db, Booking(user_id=uid, table_id=tid, guests_count=1, comment="crud check"))
            assert b.id is not None
            b2 = get_booking_by_id(db, b.id)
            assert b2 is not None and b2.guests_count == 1
            by_user = get_bookings_by_user(db, uid)
            assert any(x.id == b.id for x in by_user)
            by_table = get_bookings_by_table(db, tid)
            assert any(x.id == b.id for x in by_table)
            update_booking(db, b.id, Booking(user_id=uid, table_id=tid, guests_count=2, comment="обновлено"))
            b3 = get_booking_by_id(db, b.id)
            assert b3 is not None and b3.guests_count == 2
            n = delete_booking(db, b.id)
            assert n == 1
            assert get_booking_by_id(db, b.id) is None
    except Exception as e:
        errors.append(f"Bookings CRUD: {e}")

    if errors:
        raise AssertionError("Проверка CRUD не прошла:\n" + "\n".join(errors))
    print("CRUD проверка: все операции (create, read, update, delete) для Users, Tables, Bookings — OK.")


def main() -> None:
    # Создаём таблицы (если их ещё нет) и наполняем демо-данными.
    create_tables()
    seed_demo_data()
    # Проверка CRUD для всех трёх моделей.
    check_crud()


if __name__ == "__main__":
    main()