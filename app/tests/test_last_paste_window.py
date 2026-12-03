"""Окно прошлой вставки переживает перезапуск: пробел перед следующим куском в то же окно."""
from diktovka.last_paste_window import LastPasteWindow


def test_survives_restart(tmp_path):
    path = tmp_path / "last.json"
    pids = {100: 7}
    first = LastPasteWindow(path, lambda hwnd: pids.get(hwnd, 0))
    first.remember(100)
    again = LastPasteWindow(path, lambda hwnd: pids.get(hwnd, 0))   # новый запуск программы
    assert again.is_same(100)
    assert not again.is_same(200)


def test_reused_handle_of_other_process_is_not_same(tmp_path):
    path = tmp_path / "last.json"
    pids = {100: 7}
    LastPasteWindow(path, lambda hwnd: pids[hwnd]).remember(100)
    pids[100] = 9                                                    # описатель достался другому окну
    assert not LastPasteWindow(path, lambda hwnd: pids[hwnd]).is_same(100)


def test_failed_paste_forgets(tmp_path):
    path = tmp_path / "last.json"
    store = LastPasteWindow(path, lambda hwnd: 7)
    store.remember(100)
    store.remember(None)
    assert not LastPasteWindow(path, lambda hwnd: 7).is_same(100)


def test_in_memory_without_file():
    store = LastPasteWindow(None, lambda hwnd: 0)
    assert not store.is_same(None)
    store.remember(5)
    assert store.is_same(5)
