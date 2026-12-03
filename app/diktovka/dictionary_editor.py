"""Окно «Словарь» (tkinter, свой поток): правила «слышится → пишется», предложенные, импорт/экспорт.

open_editor(dictionary) — из любого потока; окно уже открыто → поднимается наверх.
Ссылки на DictionaryEditor и его виджеты вне потока Tk не хранить (удаление Tk в чужом потоке роняет процесс).
"""
from __future__ import annotations

import gc
import logging
import threading
from typing import Optional

log = logging.getLogger("diktovka.dictionary_editor")

SOURCE_LABELS = {"base": "встроено", "user": "моё", "learned": "выучено"}

_lock = threading.Lock()
_current: Optional["DictionaryEditor"] = None


class DictionaryEditor:
    def __init__(self, dictionary):
        import tkinter as tk
        from tkinter import ttk
        self.tk, self.ttk = tk, ttk
        self.dictionary = dictionary
        self.root = tk.Tk()
        self.root.title("Сказал — словарь")
        self.root.geometry("620x440")
        self.root.minsize(480, 320)
        self.root.attributes("-topmost", True)
        self.root.after(400, lambda: self.root.attributes("-topmost", False))
        notebook = ttk.Notebook(self.root)
        notebook.pack(fill="both", expand=True, padx=8, pady=8)
        self.rules_tree = self._tab(notebook, "Правила", ("heard", "written", "source"),
                                    ("Слышится", "Пишется", "Откуда"))
        self._buttons(self.rules_tree.master, [("Добавить", self.add_rule), ("Изменить", self.edit_rule),
                                               ("Удалить", self.delete_rule), ("Импорт…", self.import_rules),
                                               ("Экспорт…", self.export_rules)])
        self.suggest_tree = self._tab(notebook, "Предложенные", ("heard", "written", "count"),
                                      ("Слышится", "Пишется", "Раз"))
        self._buttons(self.suggest_tree.master, [("Принять", self.accept_suggestion),
                                                 ("Удалить", self.reject_suggestion)])
        self.rules_tree.bind("<Double-1>", lambda _e: self.edit_rule())
        self.refresh()
        self.root.after(2000, self._watch_file)

    # ---------- построение ----------
    def _tab(self, notebook, title, columns, headings):
        frame = self.ttk.Frame(notebook)
        notebook.add(frame, text=title)
        tree = self.ttk.Treeview(frame, columns=columns, show="headings", selectmode="browse")
        for column, heading in zip(columns, headings):
            tree.heading(column, text=heading)
            tree.column(column, width=70 if column in ("source", "count") else 220, anchor="w")
        tree.pack(fill="both", expand=True)
        return tree

    def _buttons(self, frame, specs):
        bar = self.ttk.Frame(frame)
        bar.pack(fill="x", pady=(6, 0))
        self.button_widgets = getattr(self, "button_widgets", {})
        for label, command in specs:
            button = self.ttk.Button(bar, text=label, command=command)
            button.pack(side="left", padx=(0, 6))
            self.button_widgets[(frame, label)] = button

    def refresh(self) -> None:
        self.rules_tree.delete(*self.rules_tree.get_children())
        for rule in sorted(self.dictionary.all_rules(), key=lambda r: r.heard.lower()):
            if rule.enabled:
                self.rules_tree.insert("", "end", values=(rule.heard, rule.written,
                                                          SOURCE_LABELS.get(rule.source, rule.source)))
        self.suggest_tree.delete(*self.suggest_tree.get_children())
        for item in self.dictionary.suggestions:
            self.suggest_tree.insert("", "end", values=(item.heard, item.written, item.count))

    def _watch_file(self) -> None:
        if self.dictionary.reload_if_changed():
            self.refresh()
        self.root.after(2000, self._watch_file)

    @staticmethod
    def _selected(tree) -> Optional[tuple]:
        selection = tree.selection()
        return tuple(tree.item(selection[0], "values")) if selection else None

    # ---------- действия ----------
    def ask_rule(self, heard: str = "", written: str = "") -> Optional[tuple[str, str]]:
        """Диалог из двух полей; вернёт (слышится, пишется) или None."""
        dialog = self.tk.Toplevel(self.root)
        dialog.title("Правило")
        dialog.transient(self.root)
        dialog.resizable(False, False)
        result: list[tuple[str, str]] = []
        heard_var, written_var = self.tk.StringVar(value=heard), self.tk.StringVar(value=written)
        for row, (label, var) in enumerate((("Слышится:", heard_var), ("Пишется:", written_var))):
            self.ttk.Label(dialog, text=label).grid(row=row, column=0, sticky="w", padx=8, pady=4)
            entry = self.ttk.Entry(dialog, textvariable=var, width=36)
            entry.grid(row=row, column=1, padx=8, pady=4)
            if row == 0:
                entry.focus_set()

        def ok(_event=None):
            if heard_var.get().strip() and written_var.get().strip():
                result.append((heard_var.get().strip(), written_var.get().strip()))
                dialog.destroy()

        self.ttk.Button(dialog, text="Сохранить", command=ok).grid(row=2, column=1, sticky="e", padx=8, pady=8)
        dialog.bind("<Return>", ok)
        dialog.bind("<Escape>", lambda _e: dialog.destroy())
        dialog.geometry(f"+{self.root.winfo_rootx() + 40}+{self.root.winfo_rooty() + 60}")  # над окном словаря
        self.last_dialog = dialog
        self.last_dialog_vars = (heard_var, written_var, ok)
        dialog.grab_set()
        self.root.wait_window(dialog)
        # переменные Tk удаляются только в потоке Tk: держать их на объекте нельзя (Tcl_AsyncDelete при выходе)
        self.last_dialog = self.last_dialog_vars = None
        return result[0] if result else None

    def add_rule(self) -> None:
        answer = self.ask_rule()
        if answer:
            self.dictionary.set_rule(*answer)
            self.refresh()

    def edit_rule(self) -> None:
        selected = self._selected(self.rules_tree)
        if not selected:
            return
        answer = self.ask_rule(selected[0], selected[1])
        if answer:
            if answer[0].lower() != selected[0].lower():
                self.dictionary.remove_rule(selected[0])
            self.dictionary.set_rule(*answer)
            self.refresh()

    def delete_rule(self) -> None:
        selected = self._selected(self.rules_tree)
        if selected:
            self.dictionary.remove_rule(selected[0])
            self.refresh()

    def accept_suggestion(self) -> None:
        selected = self._selected(self.suggest_tree)
        if selected:
            self.dictionary.accept_suggestion(selected[0], selected[1])
            self.refresh()

    def reject_suggestion(self) -> None:
        selected = self._selected(self.suggest_tree)
        if selected:
            self.dictionary.reject_suggestion(selected[0])
            self.refresh()

    def import_rules(self) -> None:
        from tkinter import filedialog, messagebox
        path = filedialog.askopenfilename(parent=self.root, filetypes=[("Словарь JSON", "*.json")])
        if path:
            count = self.dictionary.import_from(path)
            self.refresh()
            messagebox.showinfo("Словарь", f"Добавлено правил: {count}", parent=self.root)

    def export_rules(self) -> None:
        from tkinter import filedialog, messagebox
        path = filedialog.asksaveasfilename(parent=self.root, defaultextension=".json",
                                            initialfile="skazal-dictionary.json",
                                            filetypes=[("Словарь JSON", "*.json")])
        if path:
            count = self.dictionary.export_to(path)
            messagebox.showinfo("Словарь", f"Сохранено правил: {count}", parent=self.root)

    def raise_window(self) -> None:
        self.root.after(0, lambda: (self.root.deiconify(), self.root.lift(), self.root.focus_force()))


def open_editor(dictionary, on_ready=None) -> None:
    """Открыть окно (свой поток Tk). Повторный вызов поднимает уже открытое окно."""
    global _current
    with _lock:
        if _current is not None:
            _current.raise_window()
            return

    def run():
        global _current
        editor = None
        try:
            editor = DictionaryEditor(dictionary)
            with _lock:
                _current = editor
            if on_ready:
                editor.root.after(300, lambda: on_ready(editor))
            editor.root.mainloop()
        except Exception:
            log.exception("DICTIONARY_EDITOR_FAILED")
        finally:
            with _lock:
                _current = None
            # Tk-объекты должны умереть в этом потоке: иначе сборщик мусора в чужом потоке → Tcl_AsyncDelete
            editor = None
            gc.collect()

    threading.Thread(target=run, name="DictionaryEditor", daemon=True).start()
