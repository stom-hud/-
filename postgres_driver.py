"""
Драйвер для работы с PostgreSQL.
Подключение через переменные окружения: DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASSWORD (как в main.py).

Использование во внешнем проекте:
    from postgres_driver import PostgresDriver

    db = PostgresDriver()
    db.create("users", {"name": "Alice", "email": "alice@example.com"})
    rows = db.read("users", where="active = %s", params=[True])
    db.update("users", {"name": "Bob"}, where="id = %s", where_params=[1])
    db.delete("users", where="id = %s", params=[1])
"""

__all__ = ["PostgresDriver", "UsersOrdersDB", "_get_connection_params"]

import os
from contextlib import contextmanager
from typing import Any, Optional

import psycopg2
from psycopg2 import sql
from psycopg2.extras import RealDictCursor
from dotenv import load_dotenv

load_dotenv(override=True)


def _get_connection_params():
    """Параметры подключения из переменных окружения (как в main.py)."""
    return {
        "host": os.getenv("DB_HOST", "localhost"),
        "port": int(os.getenv("DB_PORT", "5432")),
        "database": os.getenv("DB_NAME", "test_db"),
        "user": os.getenv("DB_USER", "postgres"),
        "password": os.getenv("DB_PASSWORD", ""),
    }


class PostgresDriver:
    """Драйвер для CRUD-операций с PostgreSQL."""

    def __init__(
        self,
        host: Optional[str] = None,
        port: Optional[int] = None,
        database: Optional[str] = None,
        user: Optional[str] = None,
        password: Optional[str] = None,
    ):
        params = _get_connection_params()
        self._host = host or params["host"]
        self._port = port or params["port"]
        self._database = database or params["database"]
        self._user = user or params["user"]
        self._password = password or params["password"]

    @property
    def _connection_params(self):
        return {
            "host": self._host,
            "port": self._port,
            "database": self._database,
            "user": self._user,
            "password": self._password,
        }

    @contextmanager
    def _cursor(self, dict_cursor: bool = True):
        """Контекстный менеджер: соединение и курсор. Курсор возвращает словари при dict_cursor=True."""
        conn = psycopg2.connect(**self._connection_params)
        conn.autocommit = False
        try:
            cur_factory = RealDictCursor if dict_cursor else None
            with conn.cursor(cursor_factory=cur_factory) as cur:
                yield cur
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    # --- CREATE ---

    def create(self, table: str, data: dict[str, Any]) -> dict[str, Any]:
        """
        Вставка одной строки. Возвращает вставленную строку (с RETURNING *).
        table — имя таблицы, data — словарь {колонка: значение}.
        """
        if not data:
            raise ValueError("data не может быть пустым")
        columns = list(data.keys())
        values = list(data.values())
        query = sql.SQL("INSERT INTO {} ({}) VALUES ({}) RETURNING *").format(
            sql.Identifier(table),
            sql.SQL(", ").join(map(sql.Identifier, columns)),
            sql.SQL(", ").join(sql.Placeholder() * len(values)),
        )
        with self._cursor() as cur:
            cur.execute(query, values)
            row = cur.fetchone()
        return dict(row) if row else {}

    # --- READ ---

    def read(
        self,
        table: str,
        columns: str | list[str] = "*",
        where: Optional[str] = None,
        params: Optional[list[Any]] = None,
    ) -> list[dict[str, Any]]:
        """
        Выборка строк. columns — список колонок или '*'.
        where — строка условия, например 'id = %s', params — список значений для where.
        """
        if columns == "*":
            cols_sql = sql.SQL("*")
        else:
            cols_sql = sql.SQL(", ").join(sql.Identifier(c) for c in columns)
        query = sql.SQL("SELECT {} FROM {}").format(
            cols_sql,
            sql.Identifier(table),
        )
        args = []
        if where:
            query = sql.SQL("{} WHERE {}").format(query, sql.SQL(where))
            args = list(params or [])
        with self._cursor() as cur:
            cur.execute(query, args)
            return [dict(row) for row in cur.fetchall()]

    def read_one(
        self,
        table: str,
        columns: str | list[str] = "*",
        where: Optional[str] = None,
        params: Optional[list[Any]] = None,
    ) -> Optional[dict[str, Any]]:
        """Одна строка по условию или None."""
        rows = self.read(table, columns=columns, where=where, params=params)
        return rows[0] if rows else None

    # --- UPDATE ---

    def update(
        self,
        table: str,
        data: dict[str, Any],
        where: str,
        where_params: list[Any],
    ) -> int:
        """
        Обновление строк по условию. Возвращает количество обновлённых строк.
        where — строка, например 'id = %s', where_params — значения для where.
        """
        if not data:
            raise ValueError("data не может быть пустым")
        set_parts = sql.SQL(", ").join(
            sql.SQL("{} = %s").format(sql.Identifier(k)) for k in data.keys()
        )
        query = sql.SQL("UPDATE {} SET {} WHERE {}").format(
            sql.Identifier(table),
            set_parts,
            sql.SQL(where),
        )
        args = list(data.values()) + list(where_params)
        with self._cursor() as cur:
            cur.execute(query, args)
            return cur.rowcount

    # --- DELETE ---

    def delete(self, table: str, where: str, params: list[Any]) -> int:
        """
        Удаление строк по условию. Возвращает количество удалённых строк.
        where — строка, например 'id = %s', params — значения для where.
        """
        query = sql.SQL("DELETE FROM {} WHERE {}").format(
            sql.Identifier(table),
            sql.SQL(where),
        )
        with self._cursor() as cur:
            cur.execute(query, list(params))
            return cur.rowcount

    # --- execute (для произвольных запросов) ---

    def execute(
        self,
        query: str,
        params: Optional[list[Any]] = None,
        fetch: bool = True,
    ) -> list[dict[str, Any]] | int:
        """
        Выполнить произвольный SQL. При fetch=True возвращает список словарей,
        при fetch=False — rowcount.
        """
        with self._cursor() as cur:
            cur.execute(query, params or [])
            if fetch:
                return [dict(row) for row in cur.fetchall()]
            return cur.rowcount


# --- Класс для users/orders: создание таблиц, добавление, агрегат ---

USERS_ORDERS_SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
  id   SERIAL PRIMARY KEY,
  name TEXT NOT NULL,
  age  INT CHECK (age >= 0)
);

CREATE TABLE IF NOT EXISTS orders (
  id         SERIAL PRIMARY KEY,
  user_id    INT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  amount     NUMERIC(10,2) NOT NULL,
  created_at TIMESTAMP DEFAULT NOW()
);
"""

USER_TOTALS_QUERY = """
SELECT u.name, COALESCE(SUM(o.amount), 0) AS total_amount
FROM public.users u
LEFT JOIN public.orders o ON u.id = o.user_id
GROUP BY u.id, u.name
ORDER BY total_amount DESC;
"""


class UsersOrdersDB:
    """
    Соединение и CRUD для users/orders.
    Использование: with UsersOrdersDB() as db: db.create_tables(); db.add_user(...); ...
    """

    def __init__(
        self,
        host: Optional[str] = None,
        port: Optional[int] = None,
        database: Optional[str] = None,
        user: Optional[str] = None,
        password: Optional[str] = None,
    ):
        params = _get_connection_params()
        self._host = host or params["host"]
        self._port = port or params["port"]
        self._database = database or params["database"]
        self._user = user or params["user"]
        self._password = password or params["password"]
        self.conn = None

    def _params(self):
        return {
            "host": self._host,
            "port": self._port,
            "dbname": self._database,
            "user": self._user,
            "password": self._password,
        }

    def __enter__(self):
        self.conn = psycopg2.connect(**self._params())
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if self.conn is not None:
            try:
                if exc_type is not None:
                    self.conn.rollback()
                else:
                    self.conn.commit()
            finally:
                self.conn.close()
                self.conn = None
        return False

    def create_tables(self) -> None:
        """Создать таблицы users и orders (если нет)."""
        with self.conn.cursor() as cur:
            cur.execute(USERS_ORDERS_SCHEMA)

    def add_user(self, name: str, age: int) -> int:
        """Добавить пользователя. Возвращает id."""
        with self.conn.cursor() as cur:
            # Поддержка таблицы без SERIAL: явно подставляем следующий id
            cur.execute(
                """
                INSERT INTO public.users (id, name, age)
                SELECT COALESCE(MAX(id), 0) + 1, %s, %s FROM public.users
                RETURNING id
                """,
                (name, age),
            )
            row = cur.fetchone()
            return row[0] if row else None

    def add_order(self, user_id: int, amount: float) -> None:
        """Добавить заказ пользователю."""
        with self.conn.cursor() as cur:
            cur.execute(
                "INSERT INTO public.orders (user_id, amount) VALUES (%s, %s)",
                (user_id, amount),
            )

    def get_user_totals(self) -> list[tuple[str, Any]]:
        """Сумма заказов по каждому пользователю (все пользователи, по убыванию суммы). Возвращает [(name, total_amount), ...]."""
        with self.conn.cursor() as cur:
            cur.execute(USER_TOTALS_QUERY)
            return [(row[0], row[1]) for row in cur.fetchall()]

    def delete_user(self, user_id: int) -> None:
        """Удалить пользователя (ON DELETE CASCADE удалит его заказы)."""
        with self.conn.cursor() as cur:
            cur.execute("DELETE FROM public.users WHERE id = %s", (user_id,))

    def count_orders_by_user(self, user_id: int) -> int:
        """Количество заказов пользователя (для проверки CASCADE после delete_user)."""
        with self.conn.cursor() as cur:
            cur.execute(
                "SELECT COUNT(*) FROM public.orders WHERE user_id = %s",
                (user_id,),
            )
            return cur.fetchone()[0]
