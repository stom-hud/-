"""
Полный CRUD для моделей User, Table, Booking.
Проверка доступности стола (check_table_availability) и безопасное создание/обновление бронирований.
"""

from __future__ import annotations

from dataclasses import asdict
from datetime import datetime
from enum import Enum
from typing import Any

from postgres_driver import PostgresDriver
from models.users import User, UserRole, UserStatus
from models.tables import Table, TableStatus
from models.booking import Booking, BookingStatus


# --- Преобразование модель <-> dict для БД ---


def _model_to_db_dict(instance: Any, *, exclude_id: bool = False) -> dict[str, Any]:
    """Преобразовать экземпляр модели в словарь для записи в БД (enum -> value)."""
    d = asdict(instance)
    out: dict[str, Any] = {}
    for k, v in d.items():
        if exclude_id and k == "id":
            continue
        out[k] = v.value if isinstance(v, Enum) else v
    return out


def _row_to_user(row: dict[str, Any]) -> User:
    """Строку из БД (словарь) в модель User."""
    return User(
        id=row.get("id"),
        email=row.get("email") or "",
        password=row.get("password") or "",
        first_name=row.get("first_name") or "",
        last_name=row.get("last_name") or "",
        phone=row.get("phone"),
        role=UserRole(row["role"]) if row.get("role") else UserRole.USER,
        status=UserStatus(row["status"]) if row.get("status") else UserStatus.PENDING,
        created_at=row.get("created_at"),
        updated_at=row.get("updated_at"),
        last_login=row.get("last_login"),
    )


def _row_to_table(row: dict[str, Any]) -> Table:
    """Строку из БД в модель Table."""
    return Table(
        id=row.get("id"),
        number=int(row["number"]) if row.get("number") is not None else 0,
        seats=int(row["seats"]) if row.get("seats") is not None else 2,
        location=row.get("location") or "",
        status=TableStatus(row["status"]) if row.get("status") else TableStatus.AVAILABLE,
        is_active=bool(row.get("is_active", True)),
        description=row.get("description"),
        created_at=row.get("created_at"),
        updated_at=row.get("updated_at"),
    )


def _row_to_booking(row: dict[str, Any]) -> Booking:
    """Строку из БД в модель Booking."""
    return Booking(
        id=row.get("id"),
        user_id=int(row["user_id"]) if row.get("user_id") is not None else 0,
        table_id=int(row["table_id"]) if row.get("table_id") is not None else 0,
        start_time=row.get("start_time"),
        end_time=row.get("end_time"),
        guests_count=int(row["guests_count"]) if row.get("guests_count") is not None else 1,
        status=BookingStatus(row["status"]) if row.get("status") else BookingStatus.PENDING,
        comment=row.get("comment"),
        created_at=row.get("created_at"),
        updated_at=row.get("updated_at"),
    )


# --- CRUD: Users ---


def create_user(db: PostgresDriver, user: User) -> User:
    """Добавить пользователя. Возвращает созданного пользователя с заполненным id."""
    data = _model_to_db_dict(user, exclude_id=True)
    row = db.create("users", data)
    return _row_to_user(row)


def get_user_by_id(db: PostgresDriver, user_id: int) -> User | None:
    """Получить пользователя по id."""
    row = db.read_one("users", where='"id" = %s', params=[user_id])
    return _row_to_user(row) if row else None


def get_all_users(db: PostgresDriver) -> list[User]:
    """Список всех пользователей."""
    rows = db.read("users")
    return [_row_to_user(r) for r in rows]


def get_user_by_email(db: PostgresDriver, email: str) -> User | None:
    """Получить пользователя по email (один или None)."""
    row = db.read_one("users", where='"email" = %s', params=[email])
    return _row_to_user(row) if row else None


def update_user(db: PostgresDriver, user_id: int, user: User) -> int:
    """Обновить пользователя по id. Возвращает количество обновлённых строк."""
    data = _model_to_db_dict(user, exclude_id=True)
    return db.update("users", data, where='"id" = %s', where_params=[user_id])


def delete_user(db: PostgresDriver, user_id: int) -> int:
    """Удалить пользователя по id. Возвращает количество удалённых строк."""
    return db.delete("users", where='"id" = %s', params=[user_id])


# --- CRUD: Tables (столы) ---


def create_table(db: PostgresDriver, table: Table) -> Table:
    """Добавить стол. Возвращает созданный стол с заполненным id."""
    data = _model_to_db_dict(table, exclude_id=True)
    row = db.create("tables", data)
    return _row_to_table(row)


def get_table_by_id(db: PostgresDriver, table_id: int) -> Table | None:
    """Получить стол по id."""
    row = db.read_one("tables", where='"id" = %s', params=[table_id])
    return _row_to_table(row) if row else None


def get_all_tables(db: PostgresDriver) -> list[Table]:
    """Список всех столов."""
    rows = db.read("tables")
    return [_row_to_table(r) for r in rows]


def get_tables_by_location(db: PostgresDriver, location: str) -> list[Table]:
    """Список столов в указанной зоне/зале."""
    rows = db.read("tables", where='"location" = %s', params=[location])
    return [_row_to_table(r) for r in rows]


def get_tables_available(db: PostgresDriver) -> list[Table]:
    """Список столов со статусом AVAILABLE и is_active=True."""
    rows = db.read(
        "tables",
        where='"status" = %s AND "is_active" = %s',
        params=[TableStatus.AVAILABLE.value, True],
    )
    return [_row_to_table(r) for r in rows]


def update_table(db: PostgresDriver, table_id: int, table: Table) -> int:
    """Обновить стол по id. Возвращает количество обновлённых строк."""
    data = _model_to_db_dict(table, exclude_id=True)
    return db.update("tables", data, where='"id" = %s', where_params=[table_id])


def delete_table(db: PostgresDriver, table_id: int) -> int:
    """Удалить стол по id. Возвращает количество удалённых строк."""
    return db.delete("tables", where='"id" = %s', params=[table_id])


# --- CRUD: Bookings ---


def create_booking(db: PostgresDriver, booking: Booking) -> Booking:
    """Добавить бронирование. Возвращает созданное бронирование с заполненным id."""
    data = _model_to_db_dict(booking, exclude_id=True)
    row = db.create("booking", data)
    return _row_to_booking(row)


def get_booking_by_id(db: PostgresDriver, booking_id: int) -> Booking | None:
    """Получить бронирование по id."""
    row = db.read_one("booking", where='"id" = %s', params=[booking_id])
    return _row_to_booking(row) if row else None


def get_all_bookings(db: PostgresDriver) -> list[Booking]:
    """Список всех бронирований."""
    rows = db.read("booking")
    return [_row_to_booking(r) for r in rows]


def get_bookings_by_user(db: PostgresDriver, user_id: int) -> list[Booking]:
    """Все бронирования пользователя."""
    rows = db.read("booking", where='"user_id" = %s', params=[user_id])
    return [_row_to_booking(r) for r in rows]


def get_bookings_by_table(db: PostgresDriver, table_id: int) -> list[Booking]:
    """Все бронирования по столу."""
    rows = db.read("booking", where='"table_id" = %s', params=[table_id])
    return [_row_to_booking(r) for r in rows]


def update_booking(db: PostgresDriver, booking_id: int, booking: Booking) -> int:
    """Обновить бронирование по id. Возвращает количество обновлённых строк."""
    data = _model_to_db_dict(booking, exclude_id=True)
    return db.update("booking", data, where='"id" = %s', where_params=[booking_id])


def delete_booking(db: PostgresDriver, booking_id: int) -> int:
    """Удалить бронирование по id. Возвращает количество удалённых строк."""
    return db.delete("booking", where='"id" = %s', params=[booking_id])


# --- Проверка доступности стола (запрет пересечений по времени) ---


def check_table_availability(
    db: PostgresDriver,
    table_id: int,
    start_time: datetime,
    end_time: datetime,
    *,
    exclude_booking_id: int | None = None,
) -> bool:
    """
    Проверить, свободен ли стол в интервале [start_time, end_time].
    Учитываются только бронирования с заполненными start_time и end_time.
    Пересекающиеся бронирования по одному столу запрещены.
    exclude_booking_id — при обновлении бронирования его id исключают из проверки.
    Возвращает True, если стол доступен (нет пересечений); False — если занят.
    """
    if start_time >= end_time:
        return True  # пустой интервал считаем доступным
    sql = """
    SELECT COUNT(*) AS cnt FROM "booking"
    WHERE "table_id" = %s
      AND "start_time" IS NOT NULL AND "end_time" IS NOT NULL
      AND "start_time" < %s AND "end_time" > %s
      AND "id" != COALESCE(%s, 0)
    """
    params: list[Any] = [table_id, end_time, start_time, exclude_booking_id]
    rows = db.execute(sql, params=params)
    count = int(rows[0]["cnt"]) if rows else 0
    return count == 0


def create_booking_safe(
    db: PostgresDriver,
    booking: Booking,
) -> tuple[Booking | None, str]:
    """
    Создать бронирование только если стол свободен в указанное время.
    Возвращает (Booking, "") при успехе или (None, "сообщение об ошибке") при конфликте.
    """
    if booking.start_time is None or booking.end_time is None:
        return None, "У бронирования должны быть указаны start_time и end_time"
    if not check_table_availability(
        db, booking.table_id, booking.start_time, booking.end_time
    ):
        return None, "Стол в выбранное время уже занят (пересечение с другим бронированием)"
    created = create_booking(db, booking)
    return created, ""


def update_booking_safe(
    db: PostgresDriver,
    booking_id: int,
    booking: Booking,
) -> tuple[bool, str]:
    """
    Обновить бронирование только если стол свободен в новое время (без пересечений).
    Возвращает (True, "") при успехе или (False, "сообщение") при конфликте.
    """
    if booking.start_time is None or booking.end_time is None:
        return False, "У бронирования должны быть указаны start_time и end_time"
    if not check_table_availability(
        db,
        booking.table_id,
        booking.start_time,
        booking.end_time,
        exclude_booking_id=booking_id,
    ):
        return False, "Стол в выбранное время уже занят (пересечение с другим бронированием)"
    update_booking(db, booking_id, booking)
    return True, ""
