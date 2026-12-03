"""Проба окна «Словарь» (Windows, ЗАМОК РАБОЧЕГО СТОЛА!). Печатает KEY=value.

Открывает окно, через ту же кнопку «Добавить» (invoke) заводит правило, проверяет apply, ждёт для снимка, закрывает.
Словарь — во временной папке.
"""
import ctypes
import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8")
os.environ["DIKTOVKA_DATA_DIR"] = tempfile.mkdtemp(prefix="diktovka_probe_")


def main():
    from diktovka import dictionary_editor
    from diktovka.dictionary import Dictionary
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except (AttributeError, OSError):
        pass
    dictionary = Dictionary()
    dictionary.add_suggestion("тремор", "Tremor")
    seconds = float(sys.argv[1]) if len(sys.argv) > 1 else 6
    print(f"BEFORE={dictionary.apply('открой кьюдрант')}")
    report = {}

    def on_ready(editor):   # всё с окном — в потоке Tk; объект editor наружу не отдаём
        frame = editor.rules_tree.master
        add_button = editor.button_widgets[(frame, "Добавить")]

        def fill_dialog():
            heard, written, ok = editor.last_dialog_vars
            heard.set("кьюдрант")
            written.set("Qdrant")
            editor.root.after(int(seconds * 500), ok)   # окно диалога видно на снимке

        def collect_and_close():
            rows = [editor.rules_tree.item(i, "values") for i in editor.rules_tree.get_children()]
            report["line"] = (f"ROWS={len(rows)} HAS_RULE={int(any(r[0] == 'кьюдрант' for r in rows))} "
                              f"SUGGESTED={len(editor.suggest_tree.get_children())}")
            editor.root.destroy()

        editor.root.after(200, fill_dialog)
        editor.root.after(int(seconds * 1000) + 2500, collect_and_close)
        add_button.invoke()

    dictionary_editor.open_editor(dictionary, on_ready)
    time.sleep(seconds + 4)
    print(f"AFTER={dictionary.apply('открой кьюдрант')}")
    print(report.get("line", "ROWS=unknown"))
    print("EDITOR_CLOSED=1")


if __name__ == "__main__":
    main()
