"""Окно «Обновление» (tkinter, свой поток): что нового в версии, кнопки «Обновить» и «Позже», полоса загрузки.

open_update_window(info, install) — из любого потока; окно уже открыто → поднимается наверх.
install(on_progress) качает, сверяет и запускает установщик (UpdateScheduler.install); вернул False → в окне
сообщение «не скачалось», кнопка снова доступна. Enter = «Обновить», Esc = «Позже».
Ссылки на виджеты вне потока Tk не хранить (удаление Tk в чужом потоке роняет процесс).
"""
from __future__ import annotations

import gc
import logging
import threading
from typing import Callable, Optional

from . import VERSION

log = logging.getLogger("diktovka.update_window")

WINDOW_TITLE = "Сказал — обновление"
FAILED_TEXT = "Обновление не скачалось, попробую позже"

_lock = threading.Lock()
_current: Optional["UpdateWindow"] = None


class UpdateWindow:
    def __init__(self, info, install: Callable[[Callable[[int, int], None]], bool]):
        import tkinter as tk
        from tkinter import ttk
        self.install = install
        self.progress = [0, max(1, int(info.size))]
        self.result: Optional[bool] = None
        self.root = tk.Tk()
        self.root.title(WINDOW_TITLE)
        self.root.geometry("560x420")
        self.root.minsize(420, 300)
        self.root.attributes("-topmost", True)
        frame = ttk.Frame(self.root, padding=12)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text=f"Доступна версия {info.short_version} (у вас {VERSION})",
                  font=("Segoe UI", 12, "bold")).pack(side="top", anchor="w")
        # низ окна раньше текста: кнопки и полоса видны при любом масштабе экрана, текст занимает остаток
        buttons = ttk.Frame(frame)
        buttons.pack(side="bottom", fill="x")
        self.later_button = ttk.Button(buttons, text="Позже", command=self.close)
        self.later_button.pack(side="right")
        self.update_button = ttk.Button(buttons, text="Обновить", command=self.start)
        self.update_button.pack(side="right", padx=(0, 8))
        self.bar = ttk.Progressbar(frame, maximum=self.progress[1])
        self.bar.pack(side="bottom", fill="x", pady=(4, 8))
        self.status = ttk.Label(frame, text="")
        self.status.pack(side="bottom", anchor="w")
        box = tk.Text(frame, wrap="word", height=6, relief="flat", font=("Segoe UI", 10))
        box.insert("1.0", info.display_text or info.notes or "")
        box.configure(state="disabled")
        box.pack(side="top", fill="both", expand=True, pady=8)
        self.update_button.focus_set()
        self.root.bind("<Return>", lambda _e: self.start())
        self.root.bind("<Escape>", lambda _e: self.close())
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.root.after(300, self.root.focus_force)

    def raise_window(self) -> None:
        self.root.after(0, lambda: (self.root.deiconify(), self.root.lift(), self.root.focus_force()))

    def start(self) -> None:
        if str(self.update_button["state"]) == "disabled":
            return
        log.info("UPDATE_WINDOW_UPDATE_CLICK")
        self.update_button.configure(state="disabled")
        self.status.configure(text="Скачиваю…")
        self.result = None
        threading.Thread(target=self._work, name="UpdateDownload", daemon=True).start()
        self.root.after(200, self._poll)

    def _work(self) -> None:
        try:
            self.result = bool(self.install(self._on_progress))
        except Exception:
            log.exception("UPDATE_WINDOW_INSTALL_FAILED")
            self.result = False

    def _on_progress(self, done: int, total: int) -> None:
        self.progress = [done, max(1, total)]   # читает только _poll в потоке Tk

    def _poll(self) -> None:
        done, total = self.progress
        self.bar.configure(maximum=total, value=done)
        if self.result is None:
            self.status.configure(text=f"Скачиваю… {done * 100 // total} %")
            self.root.after(200, self._poll)
        elif self.result:
            self.status.configure(text="Устанавливаю, «Сказал» перезапустится сам…")
            self.root.after(1500, self.close)
        else:
            self.status.configure(text=FAILED_TEXT)
            self.update_button.configure(state="normal")

    def close(self) -> None:
        log.info("UPDATE_WINDOW_CLOSED")
        self.root.destroy()


def open_update_window(info, install: Callable[[Callable[[int, int], None]], bool]) -> None:
    """Открыть окно (свой поток Tk). Повторный вызов поднимает уже открытое окно."""
    with _lock:
        if _current is not None:
            _current.raise_window()
            return

    def run():
        global _current
        window = None
        try:
            window = UpdateWindow(info, install)
            with _lock:
                _current = window
            log.info("UPDATE_WINDOW_OPEN VERSION=%s", info.version)
            window.root.mainloop()
        except Exception:
            log.exception("UPDATE_WINDOW_FAILED")
        finally:
            with _lock:
                _current = None
            window = None
            gc.collect()

    threading.Thread(target=run, name="UpdateWindow", daemon=True).start()
