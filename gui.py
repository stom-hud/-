# -*- coding: utf-8 -*-
"""
Графический интерфейс системы бронирования на tkinter.
Макет: слева — список (таблица), справа — управление и информация.
"""

from __future__ import annotations

import re
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime
from typing import Optional

from postgres_driver import PostgresDriver
from models.users import User, UserStatus, UserRole
from models.tables import Table, TableStatus
from models.booking import Booking, BookingStatus

from backend import create_tables, seed_demo_data
from crud import (
    create_user,
    get_user_by_id,
    get_all_users,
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

# --- Общие утилиты ---

def _get_db() -> PostgresDriver:
    try:
        return PostgresDriver()
    except Exception as e:
        messagebox.showerror("Ошибка БД", str(e))
        raise


def _parse_datetime(s: str) -> Optional[datetime]:
    s = (s or "").strip()
    if not s:
        return None
    # Поддерживаем как полную дату-время, так и просто дату (YYYY-MM-DD или DD.MM.YYYY)
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%d.%m.%Y %H:%M", "%d.%m.%Y"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    return None


def _parse_time_range(s: str, base_date: Optional[datetime] = None) -> Optional[tuple[datetime, datetime]]:
    """
    Парсит строку вида "16-22", "11-17", "16:00-22:00" в (start, end) с датой base_date или сегодня.
    """
    s = (s or "").strip().replace(" ", "")
    if not s:
        return None
    base = base_date or datetime.now()
    base_date_only = base.replace(hour=0, minute=0, second=0, microsecond=0)
    # Допускаем: 16-22, 16:00-22:00, 16:30-22:00
    m = re.match(r"(\d{1,2})(?::(\d{2}))?\s*-\s*(\d{1,2})(?::(\d{2}))?$", s, re.IGNORECASE)
    if not m:
        return None
    h1, m1, h2, m2 = int(m.group(1)), int(m.group(2) or 0), int(m.group(3)), int(m.group(4) or 0)
    if not (0 <= h1 <= 23 and 0 <= h2 <= 23 and 0 <= m1 <= 59 and 0 <= m2 <= 59):
        return None
    start = base_date_only.replace(hour=h1, minute=m1, second=0, microsecond=0)
    end = base_date_only.replace(hour=h2, minute=m2, second=0, microsecond=0)
    if start >= end:
        return None
    return (start, end)


# --- Вкладка «Пользователи» ---

class UsersTab(ttk.Frame):
    def __init__(self, parent: ttk.Notebook, **kwargs):
        super().__init__(parent, **kwargs)
        self._build_ui()

    def _build_ui(self):
        # Левая панель: список пользователей
        left = ttk.Frame(self)
        left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(5, 2), pady=5)
        ttk.Label(left, text="Список пользователей", font=("", 10, "bold")).pack(anchor=tk.W, pady=(0, 4))
        cols = ("ID", "Email", "Имя", "Фамилия", "Телефон", "Роль", "Статус")
        self.tree = ttk.Treeview(left, columns=cols, show="headings", height=20, selectmode="browse")
        for c in cols:
            self.tree.heading(c, text=c)
            self.tree.column(c, width=80, minwidth=60)
        self.tree.column("Email", width=140)
        self.tree.column("Имя", width=100)
        self.tree.column("Фамилия", width=100)
        scroll_y = ttk.Scrollbar(left)
        scroll_y.pack(side=tk.RIGHT, fill=tk.Y)
        self.tree.pack(fill=tk.BOTH, expand=True)
        self.tree.configure(yscrollcommand=scroll_y.set)
        scroll_y.configure(command=self.tree.yview)
        self.tree.bind("<<TreeviewSelect>>", self._on_select)

        # Правая панель: управление и информация
        right = ttk.Frame(self, width=280)
        right.pack(side=tk.RIGHT, fill=tk.Y, padx=(2, 5), pady=5)
        right.pack_propagate(False)

        ttk.Label(right, text="Управление пользователями", font=("", 10, "bold")).pack(anchor=tk.W, pady=(0, 6))
        ttk.Button(right, text="Добавить пользователя", command=self._on_add).pack(fill=tk.X, pady=2)
        ttk.Button(right, text="Редактировать", command=self._on_edit).pack(fill=tk.X, pady=2)
        ttk.Button(right, text="Удалить", command=self._on_delete).pack(fill=tk.X, pady=2)
        ttk.Button(right, text="Обновить список", command=self._refresh).pack(fill=tk.X, pady=2)

        ttk.Label(right, text="Информация о пользователе:", font=("", 9, "bold")).pack(anchor=tk.W, pady=(12, 4))
        info = ttk.Frame(right)
        info.pack(fill=tk.X)
        self.info_vars = {}
        for label in ("ID", "Email", "Имя", "Телефон", "Роль", "Статус"):
            row = ttk.Frame(info)
            row.pack(fill=tk.X, pady=1)
            ttk.Label(row, text=f"{label}:", width=8, anchor=tk.W).pack(side=tk.LEFT)
            v = tk.StringVar()
            ttk.Label(row, textvariable=v, anchor=tk.W).pack(side=tk.LEFT, fill=tk.X, expand=True)
            self.info_vars[label] = v

        self._refresh()

    def _refresh(self):
        for v in self.info_vars.values():
            v.set("")
        for i in self.tree.get_children():
            self.tree.delete(i)
        try:
            db = _get_db()
            for u in get_all_users(db):
                self.tree.insert("", tk.END, values=(
                    u.id or "",
                    u.email or "",
                    u.first_name or "",
                    u.last_name or "",
                    u.phone or "",
                    u.role.value if hasattr(u.role, 'value') else str(u.role),
                    u.status.value,
                ), iid=f"u{u.id}" if u.id else None)
        except Exception as e:
            messagebox.showerror("Ошибка", str(e))

    def _on_select(self, event):
        sel = self.tree.selection()
        if not sel:
            return
        row = self.tree.item(sel[0])["values"]
        if len(row) >= 7:
            self.info_vars["ID"].set(str(row[0]))
            self.info_vars["Email"].set(str(row[1]))
            self.info_vars["Имя"].set(str(row[2]))
            self.info_vars["Телефон"].set(str(row[4]))
            self.info_vars["Роль"].set(str(row[5]))
            self.info_vars["Статус"].set(str(row[6]))

    def _get_selected_id(self) -> Optional[int]:
        sel = self.tree.selection()
        if not sel:
            return None
        row = self.tree.item(sel[0])["values"]
        if row and str(row[0]).isdigit():
            return int(row[0])
        return None

    def _on_add(self):
        _UserDialog(self, self._refresh, user=None)

    def _on_edit(self):
        uid = self._get_selected_id()
        if uid is None:
            messagebox.showwarning("Внимание", "Выберите пользователя в списке.")
            return
        try:
            db = _get_db()
            u = get_user_by_id(db, uid)
            if u is None:
                messagebox.showwarning("Внимание", "Пользователь не найден.")
                return
            _UserDialog(self, self._refresh, user=u)
        except Exception as e:
            messagebox.showerror("Ошибка", str(e))

    def _on_delete(self):
        uid = self._get_selected_id()
        if uid is None:
            messagebox.showwarning("Внимание", "Выберите пользователя в списке.")
            return
        if not messagebox.askyesno("Подтверждение", "Удалить пользователя?"):
            return
        try:
            db = _get_db()
            delete_user(db, uid)
            self._refresh()
            messagebox.showinfo("Готово", "Пользователь удалён.")
        except Exception as e:
            messagebox.showerror("Ошибка", str(e))


class _UserDialog(tk.Toplevel):
    def __init__(self, parent, on_save, user: Optional[User] = None):
        super().__init__(parent)
        self.on_save = on_save
        self.user = user
        self.title("Редактирование пользователя" if user else "Добавить пользователя")
        self.geometry("380x320")
        f = ttk.Frame(self, padding=10)
        f.pack(fill=tk.BOTH, expand=True)
        ttk.Label(f, text="Email:").grid(row=0, column=0, sticky=tk.W, pady=2)
        self.email_var = tk.StringVar(value=user.email if user else "")
        ttk.Entry(f, textvariable=self.email_var, width=30).grid(row=0, column=1, sticky=tk.W, pady=2)
        ttk.Label(f, text="Пароль:").grid(row=1, column=0, sticky=tk.W, pady=2)
        self.password_var = tk.StringVar(value=user.password if user else "")
        ttk.Entry(f, textvariable=self.password_var, width=30, show="*").grid(row=1, column=1, sticky=tk.W, pady=2)
        ttk.Label(f, text="Имя:").grid(row=2, column=0, sticky=tk.W, pady=2)
        self.first_name_var = tk.StringVar(value=user.first_name if user else "")
        ttk.Entry(f, textvariable=self.first_name_var, width=30).grid(row=2, column=1, sticky=tk.W, pady=2)
        ttk.Label(f, text="Фамилия:").grid(row=3, column=0, sticky=tk.W, pady=2)
        self.last_name_var = tk.StringVar(value=user.last_name if user else "")
        ttk.Entry(f, textvariable=self.last_name_var, width=30).grid(row=3, column=1, sticky=tk.W, pady=2)
        ttk.Label(f, text="Телефон:").grid(row=4, column=0, sticky=tk.W, pady=2)
        self.phone_var = tk.StringVar(value=user.phone or "" if user else "")
        ttk.Entry(f, textvariable=self.phone_var, width=30).grid(row=4, column=1, sticky=tk.W, pady=2)
        ttk.Label(f, text="Роль:").grid(row=5, column=0, sticky=tk.W, pady=2)
        self.role_var = tk.StringVar(value=user.role.value if user else UserRole.USER.value)
        ttk.Combobox(f, textvariable=self.role_var, values=[e.value for e in UserRole], width=14, state="readonly").grid(row=5, column=1, sticky=tk.W, pady=2)
        ttk.Label(f, text="Статус:").grid(row=6, column=0, sticky=tk.W, pady=2)
        self.status_var = tk.StringVar(value=user.status.value if user else UserStatus.ACTIVE.value)
        ttk.Combobox(f, textvariable=self.status_var, values=[e.value for e in UserStatus], width=14, state="readonly").grid(row=6, column=1, sticky=tk.W, pady=2)
        btns = ttk.Frame(f)
        btns.grid(row=7, column=0, columnspan=2, pady=12)
        ttk.Button(btns, text="Сохранить", command=self._save).pack(side=tk.LEFT, padx=4)
        ttk.Button(btns, text="Отмена", command=self.destroy).pack(side=tk.LEFT, padx=4)
        self.transient(parent)
        self.grab_set()

    def _save(self):
        email = self.email_var.get().strip()
        if not email:
            messagebox.showwarning("Внимание", "Укажите email.")
            return
        user = User(
            email=email,
            password=self.password_var.get(),
            first_name=self.first_name_var.get().strip(),
            last_name=self.last_name_var.get().strip(),
            phone=self.phone_var.get().strip() or None,
            role=UserRole(self.role_var.get()),
            status=UserStatus(self.status_var.get()),
        )
        try:
            db = _get_db()
            if self.user and self.user.id:
                update_user(db, self.user.id, user)
                messagebox.showinfo("Готово", "Пользователь обновлён.")
            else:
                create_user(db, user)
                messagebox.showinfo("Готово", "Пользователь добавлен.")
            self.on_save()
            self.destroy()
        except Exception as e:
            messagebox.showerror("Ошибка", str(e))


# --- Вкладка «Столы» ---

class TablesTab(ttk.Frame):
    def __init__(self, parent: ttk.Notebook, **kwargs):
        super().__init__(parent, **kwargs)
        self._build_ui()

    def _build_ui(self):
        left = ttk.Frame(self)
        left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(5, 2), pady=5)
        ttk.Label(left, text="Список столов", font=("", 10, "bold")).pack(anchor=tk.W, pady=(0, 4))
        cols = ("ID", "Номер", "Мест", "Локация", "Статус")
        self.tree = ttk.Treeview(left, columns=cols, show="headings", height=20, selectmode="browse")
        for c in cols:
            self.tree.heading(c, text=c)
            self.tree.column(c, width=80, minwidth=60)
        self.tree.column("Локация", width=120)
        scroll_y = ttk.Scrollbar(left)
        scroll_y.pack(side=tk.RIGHT, fill=tk.Y)
        self.tree.pack(fill=tk.BOTH, expand=True)
        self.tree.configure(yscrollcommand=scroll_y.set)
        scroll_y.configure(command=self.tree.yview)
        self.tree.bind("<<TreeviewSelect>>", self._on_select)

        right = ttk.Frame(self, width=280)
        right.pack(side=tk.RIGHT, fill=tk.Y, padx=(2, 5), pady=5)
        right.pack_propagate(False)
        ttk.Label(right, text="Управление столами", font=("", 10, "bold")).pack(anchor=tk.W, pady=(0, 6))
        ttk.Button(right, text="Добавить стол", command=self._on_add).pack(fill=tk.X, pady=2)
        ttk.Button(right, text="Редактировать", command=self._on_edit).pack(fill=tk.X, pady=2)
        ttk.Button(right, text="Удалить", command=self._on_delete).pack(fill=tk.X, pady=2)
        ttk.Button(right, text="Обновить список", command=self._refresh).pack(fill=tk.X, pady=2)
        ttk.Button(right, text="Только доступные", command=self._show_available).pack(fill=tk.X, pady=2)

        ttk.Label(right, text="Информация о столе:", font=("", 9, "bold")).pack(anchor=tk.W, pady=(12, 4))
        info = ttk.Frame(right)
        info.pack(fill=tk.X)
        self.info_vars = {}
        for label in ("ID", "Номер", "Мест", "Локация", "Статус"):
            row = ttk.Frame(info)
            row.pack(fill=tk.X, pady=1)
            ttk.Label(row, text=f"{label}:", width=8, anchor=tk.W).pack(side=tk.LEFT)
            v = tk.StringVar()
            ttk.Label(row, textvariable=v, anchor=tk.W).pack(side=tk.LEFT, fill=tk.X, expand=True)
            self.info_vars[label] = v

        self._refresh()

    def _refresh(self):
        for v in self.info_vars.values():
            v.set("")
        for i in self.tree.get_children():
            self.tree.delete(i)
        try:
            db = _get_db()
            for t in get_all_tables(db):
                self.tree.insert("", tk.END, values=(
                    t.id or "",
                    t.number,
                    t.seats,
                    t.location or "",
                    t.status.value,
                ))
        except Exception as e:
            messagebox.showerror("Ошибка", str(e))

    def _show_available(self):
        for v in self.info_vars.values():
            v.set("")
        for i in self.tree.get_children():
            self.tree.delete(i)
        try:
            db = _get_db()
            for t in get_tables_available(db):
                self.tree.insert("", tk.END, values=(
                    t.id or "",
                    t.number,
                    t.seats,
                    t.location or "",
                    t.status.value,
                ))
        except Exception as e:
            messagebox.showerror("Ошибка", str(e))

    def _on_select(self, event):
        sel = self.tree.selection()
        if not sel:
            return
        row = self.tree.item(sel[0])["values"]
        if len(row) >= 5:
            for k, lbl in zip(("ID", "Номер", "Мест", "Локация", "Статус"), row):
                self.info_vars[k].set(str(lbl))

    def _get_selected_id(self) -> Optional[int]:
        sel = self.tree.selection()
        if not sel:
            return None
        row = self.tree.item(sel[0])["values"]
        if row and str(row[0]).isdigit():
            return int(row[0])
        return None

    def _on_add(self):
        _TableDialog(self, self._refresh, table=None)

    def _on_edit(self):
        tid = self._get_selected_id()
        if tid is None:
            messagebox.showwarning("Внимание", "Выберите стол в списке.")
            return
        try:
            db = _get_db()
            t = get_table_by_id(db, tid)
            if t is None:
                messagebox.showwarning("Внимание", "Стол не найден.")
                return
            _TableDialog(self, self._refresh, table=t)
        except Exception as e:
            messagebox.showerror("Ошибка", str(e))

    def _on_delete(self):
        tid = self._get_selected_id()
        if tid is None:
            messagebox.showwarning("Внимание", "Выберите стол в списке.")
            return
        if not messagebox.askyesno("Подтверждение", "Удалить стол?"):
            return
        try:
            db = _get_db()
            delete_table(db, tid)
            self._refresh()
            messagebox.showinfo("Готово", "Стол удалён.")
        except Exception as e:
            messagebox.showerror("Ошибка", str(e))


class _TableDialog(tk.Toplevel):
    def __init__(self, parent, on_save, table: Optional[Table] = None):
        super().__init__(parent)
        self.on_save = on_save
        self.table = table
        self.title("Редактирование стола" if table else "Добавить стол")
        self.geometry("360x260")
        f = ttk.Frame(self, padding=10)
        f.pack(fill=tk.BOTH, expand=True)
        ttk.Label(f, text="Номер:").grid(row=0, column=0, sticky=tk.W, pady=2)
        self.number_var = tk.StringVar(value=str(table.number) if table else "1")
        ttk.Entry(f, textvariable=self.number_var, width=10).grid(row=0, column=1, sticky=tk.W, pady=2)
        ttk.Label(f, text="Мест:").grid(row=1, column=0, sticky=tk.W, pady=2)
        self.seats_var = tk.StringVar(value=str(table.seats) if table else "2")
        ttk.Entry(f, textvariable=self.seats_var, width=10).grid(row=1, column=1, sticky=tk.W, pady=2)
        ttk.Label(f, text="Локация:").grid(row=2, column=0, sticky=tk.W, pady=2)
        self.location_var = tk.StringVar(value=table.location if table else "")
        ttk.Entry(f, textvariable=self.location_var, width=25).grid(row=2, column=1, sticky=tk.W, pady=2)
        ttk.Label(f, text="Статус:").grid(row=3, column=0, sticky=tk.W, pady=2)
        self.status_var = tk.StringVar(value=table.status.value if table else TableStatus.AVAILABLE.value)
        ttk.Combobox(f, textvariable=self.status_var, values=[e.value for e in TableStatus], width=14, state="readonly").grid(row=3, column=1, sticky=tk.W, pady=2)
        ttk.Label(f, text="Активен:").grid(row=4, column=0, sticky=tk.W, pady=2)
        self.is_active_var = tk.BooleanVar(value=table.is_active if table else True)
        ttk.Checkbutton(f, variable=self.is_active_var).grid(row=4, column=1, sticky=tk.W, pady=2)
        btns = ttk.Frame(f)
        btns.grid(row=5, column=0, columnspan=2, pady=12)
        ttk.Button(btns, text="Сохранить", command=self._save).pack(side=tk.LEFT, padx=4)
        ttk.Button(btns, text="Отмена", command=self.destroy).pack(side=tk.LEFT, padx=4)
        self.transient(parent)
        self.grab_set()

    def _save(self):
        try:
            number = int(self.number_var.get())
            seats = int(self.seats_var.get())
        except ValueError:
            messagebox.showwarning("Внимание", "Номер и мест — числа.")
            return
        table = Table(
            number=number,
            seats=seats,
            location=self.location_var.get().strip(),
            status=TableStatus(self.status_var.get()),
            is_active=self.is_active_var.get(),
        )
        try:
            db = _get_db()
            if self.table and self.table.id:
                table.id = self.table.id
                update_table(db, self.table.id, table)
                messagebox.showinfo("Готово", "Стол обновлён.")
            else:
                create_table(db, table)
                messagebox.showinfo("Готово", "Стол добавлен.")
            self.on_save()
            self.destroy()
        except Exception as e:
            messagebox.showerror("Ошибка", str(e))


# --- Вкладка «Бронирования» ---

class BookingsTab(ttk.Frame):
    def __init__(self, parent: ttk.Notebook, **kwargs):
        super().__init__(parent, **kwargs)
        self._build_ui()

    def _build_ui(self):
        left = ttk.Frame(self)
        left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(5, 2), pady=5)
        ttk.Label(left, text="Список бронирований", font=("", 10, "bold")).pack(anchor=tk.W, pady=(0, 4))
        cols = ("ID", "User ID", "Table ID", "Начало", "Конец", "Гостей", "Статус")
        self.tree = ttk.Treeview(left, columns=cols, show="headings", height=20, selectmode="browse")
        for c in cols:
            self.tree.heading(c, text=c)
            self.tree.column(c, width=70, minwidth=50)
        scroll_y = ttk.Scrollbar(left)
        scroll_y.pack(side=tk.RIGHT, fill=tk.Y)
        self.tree.pack(fill=tk.BOTH, expand=True)
        self.tree.configure(yscrollcommand=scroll_y.set)
        scroll_y.configure(command=self.tree.yview)
        self.tree.bind("<<TreeviewSelect>>", self._on_select)

        right = ttk.Frame(self, width=280)
        right.pack(side=tk.RIGHT, fill=tk.Y, padx=(2, 5), pady=5)
        right.pack_propagate(False)
        ttk.Label(right, text="Управление бронированиями", font=("", 10, "bold")).pack(anchor=tk.W, pady=(0, 6))
        ttk.Button(right, text="Добавить бронирование", command=self._on_add).pack(fill=tk.X, pady=2)
        ttk.Button(right, text="Редактировать", command=self._on_edit).pack(fill=tk.X, pady=2)
        ttk.Button(right, text="Удалить", command=self._on_delete).pack(fill=tk.X, pady=2)
        ttk.Button(right, text="Обновить список", command=self._refresh).pack(fill=tk.X, pady=2)
        ttk.Button(right, text="Проверить доступность", command=self._on_check_availability).pack(fill=tk.X, pady=2)

        ttk.Label(right, text="Информация о бронировании:", font=("", 9, "bold")).pack(anchor=tk.W, pady=(12, 4))
        info = ttk.Frame(right)
        info.pack(fill=tk.X)
        self.info_vars = {}
        for label in ("ID", "User ID", "Table ID", "Начало", "Конец", "Гостей", "Статус"):
            row = ttk.Frame(info)
            row.pack(fill=tk.X, pady=1)
            ttk.Label(row, text=f"{label}:", width=10, anchor=tk.W).pack(side=tk.LEFT)
            v = tk.StringVar()
            ttk.Label(row, textvariable=v, anchor=tk.W).pack(side=tk.LEFT, fill=tk.X, expand=True)
            self.info_vars[label] = v

        self._refresh()

    def _refresh(self):
        for v in self.info_vars.values():
            v.set("")
        for i in self.tree.get_children():
            self.tree.delete(i)
        try:
            db = _get_db()
            for b in get_all_bookings(db):
                start = b.start_time.strftime("%Y-%m-%d %H:%M") if b.start_time else ""
                end = b.end_time.strftime("%Y-%m-%d %H:%M") if b.end_time else ""
                self.tree.insert("", tk.END, values=(
                    b.id or "",
                    b.user_id,
                    b.table_id,
                    start,
                    end,
                    b.guests_count,
                    b.status.value,
                ))
        except Exception as e:
            messagebox.showerror("Ошибка", str(e))

    def _on_select(self, event):
        sel = self.tree.selection()
        if not sel:
            return
        row = self.tree.item(sel[0])["values"]
        if len(row) >= 7:
            for k, lbl in zip(("ID", "User ID", "Table ID", "Начало", "Конец", "Гостей", "Статус"), row):
                self.info_vars[k].set(str(lbl))

    def _get_selected_id(self) -> Optional[int]:
        sel = self.tree.selection()
        if not sel:
            return None
        row = self.tree.item(sel[0])["values"]
        if row and str(row[0]).isdigit():
            return int(row[0])
        return None

    def _on_add(self):
        _BookingDialog(self, self._refresh, booking=None)

    def _on_edit(self):
        bid = self._get_selected_id()
        if bid is None:
            messagebox.showwarning("Внимание", "Выберите бронирование в списке.")
            return
        try:
            db = _get_db()
            b = get_booking_by_id(db, bid)
            if b is None:
                messagebox.showwarning("Внимание", "Бронирование не найдено.")
                return
            _BookingDialog(self, self._refresh, booking=b)
        except Exception as e:
            messagebox.showerror("Ошибка", str(e))

    def _on_delete(self):
        bid = self._get_selected_id()
        if bid is None:
            messagebox.showwarning("Внимание", "Выберите бронирование в списке.")
            return
        if not messagebox.askyesno("Подтверждение", "Удалить бронирование?"):
            return
        try:
            db = _get_db()
            delete_booking(db, bid)
            self._refresh()
            messagebox.showinfo("Готово", "Бронирование удалено.")
        except Exception as e:
            messagebox.showerror("Ошибка", str(e))

    def _on_check_availability(self):
        """Проверить доступность стола в заданный интервал (из выбранного брони или ввод)."""
        tid_s = self.info_vars["Table ID"].get().strip()
        start_s = self.info_vars["Начало"].get().strip()
        end_s = self.info_vars["Конец"].get().strip()
        if not tid_s or not tid_s.isdigit():
            messagebox.showwarning("Внимание", "Выберите бронирование в списке (чтобы подставить стол и время) или введите ID стола и время в полях «Информация о бронировании» и нажмите снова.")
            return
        start = _parse_datetime(start_s)
        end = _parse_datetime(end_s)
        if not start or not end:
            messagebox.showwarning("Внимание", "Укажите начало и конец в формате YYYY-MM-DD HH:MM (например 2025-03-01 18:00).")
            return
        try:
            db = _get_db()
            ok = check_table_availability(db, int(tid_s), start, end)
            if ok:
                messagebox.showinfo("Доступность", f"Стол {tid_s} свободен в указанный интервал.")
            else:
                messagebox.showwarning("Доступность", f"Стол {tid_s} в указанное время занят.")
        except Exception as e:
            messagebox.showerror("Ошибка", str(e))


def _format_time_range(start: datetime, end: datetime) -> str:
    """Форматирует интервал в вид 16-22 или 16:30-22:00."""
    if start.minute == 0 and end.minute == 0:
        return f"{start.hour}-{end.hour}"
    return f"{start.hour}:{start.minute:02d}-{end.hour}:{end.minute:02d}"


class _BookingDialog(tk.Toplevel):
    def __init__(self, parent, on_save, booking: Optional[Booking] = None):
        super().__init__(parent)
        self.on_save = on_save
        self.booking = booking
        self.title("Редактирование бронирования" if booking else "Добавить бронирование")
        self.geometry("420x380")
        f = ttk.Frame(self, padding=10)
        f.pack(fill=tk.BOTH, expand=True)
        row = 0
        ttk.Label(f, text="ID пользователя:").grid(row=row, column=0, sticky=tk.W, pady=2)
        self.user_id_var = tk.StringVar(value=str(booking.user_id) if booking else "")
        ttk.Entry(f, textvariable=self.user_id_var, width=12).grid(row=row, column=1, sticky=tk.W, pady=2)
        row += 1
        ttk.Label(f, text="ID стола:").grid(row=row, column=0, sticky=tk.W, pady=2)
        self.table_id_var = tk.StringVar(value=str(booking.table_id) if booking else "")
        ttk.Entry(f, textvariable=self.table_id_var, width=12).grid(row=row, column=1, sticky=tk.W, pady=2)
        row += 1
        # Дата и время бронирования (удобный формат 16-22)
        ttk.Label(f, text="Дата (YYYY-MM-DD):").grid(row=row, column=0, sticky=tk.W, pady=2)
        today = datetime.now().strftime("%Y-%m-%d")
        if booking and booking.start_time:
            date_val = booking.start_time.strftime("%Y-%m-%d")
        else:
            date_val = today
        self.date_var = tk.StringVar(value=date_val)
        ttk.Entry(f, textvariable=self.date_var, width=12).grid(row=row, column=1, sticky=tk.W, pady=2)
        ttk.Label(f, text="(по умолчанию сегодня)").grid(row=row, column=2, sticky=tk.W, padx=4)
        row += 1
        ttk.Label(f, text="Время (напр. 16-22, 11-17):").grid(row=row, column=0, sticky=tk.W, pady=2)
        if booking and booking.start_time and booking.end_time:
            time_val = _format_time_range(booking.start_time, booking.end_time)
        else:
            time_val = ""
        self.time_range_var = tk.StringVar(value=time_val)
        ttk.Entry(f, textvariable=self.time_range_var, width=14).grid(row=row, column=1, sticky=tk.W, pady=2)
        ttk.Label(f, text="часы начала–конца").grid(row=row, column=2, sticky=tk.W, padx=4)
        row += 1
        ttk.Label(f, text="Или полное начало:").grid(row=row, column=0, sticky=tk.W, pady=2)
        self.start_var = tk.StringVar(value=booking.start_time.strftime("%Y-%m-%d %H:%M") if booking and booking.start_time else "")
        ttk.Entry(f, textvariable=self.start_var, width=18).grid(row=row, column=1, sticky=tk.W, pady=2)
        row += 1
        ttk.Label(f, text="Или полный конец:").grid(row=row, column=0, sticky=tk.W, pady=2)
        self.end_var = tk.StringVar(value=booking.end_time.strftime("%Y-%m-%d %H:%M") if booking and booking.end_time else "")
        ttk.Entry(f, textvariable=self.end_var, width=18).grid(row=row, column=1, sticky=tk.W, pady=2)
        row += 1
        ttk.Label(f, text="Гостей:").grid(row=row, column=0, sticky=tk.W, pady=2)
        self.guests_var = tk.StringVar(value=str(booking.guests_count) if booking else "1")
        ttk.Entry(f, textvariable=self.guests_var, width=6).grid(row=row, column=1, sticky=tk.W, pady=2)
        row += 1
        ttk.Label(f, text="Статус:").grid(row=row, column=0, sticky=tk.W, pady=2)
        self.status_var = tk.StringVar(value=booking.status.value if booking else BookingStatus.PENDING.value)
        ttk.Combobox(f, textvariable=self.status_var, values=[e.value for e in BookingStatus], width=14, state="readonly").grid(row=row, column=1, sticky=tk.W, pady=2)
        row += 1
        ttk.Label(f, text="Комментарий:").grid(row=row, column=0, sticky=tk.W, pady=2)
        self.comment_var = tk.StringVar(value=booking.comment or "" if booking else "")
        ttk.Entry(f, textvariable=self.comment_var, width=25).grid(row=row, column=1, sticky=tk.W, pady=2)
        row += 1
        btns = ttk.Frame(f)
        btns.grid(row=row, column=0, columnspan=2, pady=12)
        ttk.Button(btns, text="Сохранить (с проверкой)", command=lambda: self._save(safe=True)).pack(side=tk.LEFT, padx=4)
        ttk.Button(btns, text="Сохранить", command=lambda: self._save(safe=False)).pack(side=tk.LEFT, padx=4)
        ttk.Button(btns, text="Отмена", command=self.destroy).pack(side=tk.LEFT, padx=4)
        self.transient(parent)
        self.grab_set()

    def _save(self, safe: bool):
        try:
            uid = int(self.user_id_var.get())
            tid = int(self.table_id_var.get())
            guests = int(self.guests_var.get())
        except ValueError:
            messagebox.showwarning("Внимание", "User ID, Table ID и Гостей — числа.")
            return
        start = None
        end = None
        time_range_s = self.time_range_var.get().strip()
        if time_range_s:
            date_s = self.date_var.get().strip()
            base_date = _parse_datetime(date_s) if date_s else datetime.now()
            if base_date is None and date_s:
                messagebox.showwarning("Внимание", "Дата в формате YYYY-MM-DD (например 2025-03-01).")
                return
            parsed = _parse_time_range(time_range_s, base_date)
            if parsed:
                start, end = parsed
            else:
                messagebox.showwarning("Внимание", "Время укажите в формате 16-22 или 11-17 (часы начала и конца).")
                return
        if start is None or end is None:
            start = _parse_datetime(self.start_var.get())
            end = _parse_datetime(self.end_var.get())
        if start is None or end is None:
            messagebox.showwarning("Внимание", "Укажите время бронирования: либо «Время» (например 16-22), либо полные «Начало» и «Конец».")
            return
        if start >= end:
            messagebox.showwarning("Внимание", "Время окончания должно быть позже времени начала.")
            return
        booking = Booking(
            user_id=uid,
            table_id=tid,
            start_time=start,
            end_time=end,
            guests_count=guests,
            status=BookingStatus(self.status_var.get()),
            comment=self.comment_var.get().strip() or None,
        )
        try:
            db = _get_db()
            if self.booking and self.booking.id:
                if safe:
                    ok, err = update_booking_safe(db, self.booking.id, booking)
                    if not ok:
                        messagebox.showwarning("Обновление", err)
                        return
                else:
                    update_booking(db, self.booking.id, booking)
                messagebox.showinfo("Готово", "Бронирование обновлено.")
            else:
                if safe:
                    created, err = create_booking_safe(db, booking)
                    if err:
                        messagebox.showwarning("Бронирование", err)
                        return
                else:
                    create_booking(db, booking)
                messagebox.showinfo("Готово", "Бронирование добавлено.")
            self.on_save()
            self.destroy()
        except Exception as e:
            messagebox.showerror("Ошибка", str(e))


# --- Вкладка «Система» ---

class SystemTab(ttk.Frame):
    def __init__(self, parent: ttk.Notebook, **kwargs):
        super().__init__(parent, **kwargs)
        f = ttk.LabelFrame(self, text="Инициализация БД", padding=10)
        f.pack(fill=tk.X, padx=5, pady=5)
        ttk.Button(f, text="Создать таблицы (users, tables, booking)", command=self._on_create_tables).pack(anchor=tk.W, pady=4)
        ttk.Button(f, text="Загрузить демо-данные (очистит текущие данные!)", command=self._on_seed_demo).pack(anchor=tk.W, pady=4)

    def _on_create_tables(self):
        try:
            create_tables()
            messagebox.showinfo("Готово", "Таблицы созданы успешно.")
        except Exception as e:
            messagebox.showerror("Ошибка", str(e))

    def _on_seed_demo(self):
        if not messagebox.askyesno("Подтверждение", "Текущие данные будут удалены. Продолжить?"):
            return
        try:
            seed_demo_data()
            messagebox.showinfo("Готово", "Демо-данные загружены.")
        except Exception as e:
            messagebox.showerror("Ошибка", str(e))


def main():
    root = tk.Tk()
    root.title("Система бронирования столов")
    root.minsize(800, 500)
    root.geometry("1000x550")

    style = ttk.Style()
    style.theme_use("clam")

    notebook = ttk.Notebook(root)
    notebook.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

    notebook.add(UsersTab(notebook), text="Пользователи")
    notebook.add(TablesTab(notebook), text="Столы")
    notebook.add(BookingsTab(notebook), text="Бронирования")
    notebook.add(SystemTab(notebook), text="Система")

    root.mainloop()


if __name__ == "__main__":
    main()
