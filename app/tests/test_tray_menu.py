from diktovka.tray_menu import SEPARATOR, MenuItem, number_actions


def test_numbering_matches_build_order():
    calls = []
    items = [
        MenuItem("Состояние"),                         # без действия — номер всё равно занят
        SEPARATOR,
        MenuItem("Клавиша", submenu=[MenuItem("Правый Ctrl", lambda: calls.append("rc")),
                                     MenuItem("Caps Lock", lambda: calls.append("caps"))]),
        MenuItem("Выход", lambda: calls.append("exit")),
    ]
    actions = number_actions(items)
    assert sorted(actions) == [2, 3, 4]
    actions[3]()
    actions[4]()
    assert calls == ["caps", "exit"]
