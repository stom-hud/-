from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Optional


class UserRole(str, Enum):
    """Роль пользователя в системе бронирования."""

    USER = "user"
    ADMIN = "admin"


class UserStatus(str, Enum):
    """Статус учётной записи пользователя."""

    PENDING = "pending"   # ожидает подтверждения / активации
    ACTIVE = "active"     # активный пользователь
    BLOCKED = "blocked"   # заблокирован


@dataclass
class User:
    """
    Модель пользователя для системы бронирования.

    Описывает набор данных, которые будут храниться в таблице users.
    Никакой логики здесь нет — только структура данных.
    """

    id: Optional[int] = None
    email: str = ""
    password: str = ""
    first_name: str = ""
    last_name: str = ""
    phone: Optional[str] = None
    role: UserRole = UserRole.USER
    status: UserStatus = UserStatus.PENDING
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    last_login: Optional[datetime] = None
