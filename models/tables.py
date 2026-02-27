from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Optional


class TableStatus(str, Enum):
    """Текущий статус стола в ресторане."""

    AVAILABLE = "available"      # свободен для бронирования
    RESERVED = "reserved"        # забронирован
    OCCUPIED = "occupied"        # сейчас заняли
    UNAVAILABLE = "unavailable"  # временно недоступен (ремонт и т.п.)


@dataclass
class Table:
    """
    Модель стола для мини‑системы бронирования.

    Каждый экземпляр описывает один конкретный стол в ресторане.
    На основе этой структуры вы сможете создавать таблицу tables в БД.
    """

    id: Optional[int] = None           # PRIMARY KEY стола
    number: int = 0                    # Номер стола в ресторане
    seats: int = 2                     # Количество посадочных мест
    location: str = ""                 # Зона/зал/этаж, где стоит стол
    status: TableStatus = TableStatus.AVAILABLE
    is_active: bool = True             # Используется ли сейчас в системе
    description: Optional[str] = None  # Доп. описание (окно, VIP и т.п.)
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

