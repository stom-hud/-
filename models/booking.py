from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Optional


class BookingStatus(str, Enum):
    """Статус бронирования."""

    PENDING = "pending"      # создано, но ещё не подтверждено
    CONFIRMED = "confirmed"  # подтверждено рестораном/системой
    CANCELLED = "cancelled"  # отменено пользователем или админом
    COMPLETED = "completed"  # выполнено (гости пришли и ушли)


@dataclass
class Booking:
    """
    Модель объекта бронирования.

    Содержит ссылки на пользователя и стол через их ID,
    а также основную информацию по самому бронированию.
    """

    id: Optional[int] = None              # PRIMARY KEY бронирования
    user_id: int = 0                      # внешний ключ на таблицу users
    table_id: int = 0                     # внешний ключ на таблицу tables
    start_time: datetime | None = None    # время начала брони
    end_time: datetime | None = None      # время окончания брони
    guests_count: int = 1                 # количество гостей
    status: BookingStatus = BookingStatus.PENDING
    comment: Optional[str] = None         # пожелания, комментарий клиента
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

