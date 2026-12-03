from diktovka.correction_diff import find_corrections


def test_single_word_fix_cyrillic_to_latin():
    assert find_corrections("открой клод и проверь код", "открой Claude и проверь код") == [("клод", "Claude")]


def test_fix_inside_longer_field_text():
    field = "Привет. Вчера было так. Залей код на GitHub, потом напиши. Пока"
    assert find_corrections("Залей код на гит хаб, потом напиши.", field) == [("гит хаб", "GitHub")]


def test_punctuation_kept_out_of_rule():
    assert find_corrections("скажи, тремор, что", "скажи, Tremor, что") == [("тремор", "Tremor")]


def test_rewrite_is_not_correction():
    assert find_corrections("сегодня мы сделали отчёт", "завтра никто ничего не будет") == []


def test_unrelated_replacement_rejected():
    assert find_corrections("купи хлеб и молоко", "купи хлеб и сыр") == []


def test_case_only_change_ignored():
    assert find_corrections("открой гитхаб сейчас", "открой Гитхаб сейчас") == []


def test_no_change():
    assert find_corrections("всё верно тут", "всё верно тут") == []


def test_inserted_text_deleted():
    assert find_corrections("всё верно тут сказано", "") == []


def test_two_corrections():
    got = find_corrections("в стримлит и некст джс тоже", "в Streamlit и Next.js тоже")
    assert got == [("стримлит", "Streamlit"), ("некст джс", "Next.js")]
