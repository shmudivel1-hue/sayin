import pytest

from diktovka.feedback_link import build_feedback_url, os_label, version_with_dashes
from diktovka.site_config import DEFAULT_FEEDBACK_URL

TEMPLATE = "https://t.me/skazal_support_bot?start=fb-{version}-{os}"


def test_example_from_the_contract():
    assert build_feedback_url(TEMPLATE, "1.2.0", "win11") == "https://t.me/skazal_support_bot?start=fb-1-2-0-win11"


def test_version_dashes():
    assert version_with_dashes("1.2.0") == "1-2-0" and version_with_dashes("10.20.30") == "10-20-30"


def test_os_label_by_build():
    assert os_label(22000) == "win11" and os_label(26100) == "win11"
    assert os_label(21999) == "win10" and os_label(19045) == "win10"


def test_os_label_is_win10_or_win11_on_this_machine():
    assert os_label() in ("win10", "win11", "other")


def test_forbidden_characters_are_stripped_from_the_fallback():
    assert build_feedback_url(TEMPLATE, "1.2.0", "win 11!") == "https://t.me/skazal_support_bot?start=fb-1-2-0-win11"
    assert build_feedback_url(TEMPLATE, "1.2.0", "вин") == "https://t.me/skazal_support_bot?start=fb-1-2-0"


def test_too_long_payload_falls_back():
    url = build_feedback_url(TEMPLATE, "1.2.0", "x" * 80)
    assert url.split("start=")[1] == ("fb-1-2-0-" + "x" * 80)[:64]


def test_payload_of_exactly_64_chars_is_kept():
    os_name = "o" * (64 - len("fb-1-2-0-"))
    url = build_feedback_url(TEMPLATE, "1.2.0", os_name)
    assert url.endswith("start=fb-1-2-0-" + os_name) and len(url.split("start=")[1]) == 64
    assert len(build_feedback_url(TEMPLATE, "1.2.0", os_name + "o").split("start=")[1]) == 64


def test_template_without_start_uses_builtin_one():
    expected = build_feedback_url(DEFAULT_FEEDBACK_URL, "1.2.0", "win10")
    assert build_feedback_url("https://t.me/other_bot", "1.2.0", "win10") == expected
    assert build_feedback_url("", "1.2.0", "win10") == expected


def test_template_from_site_is_used_as_is():
    url = build_feedback_url("https://t.me/new_bot?start=bug_{os}_{version}", "1.2.0", "win10")
    assert url == "https://t.me/new_bot?start=bug_win10_1-2-0"


@pytest.mark.parametrize("version", ["1.2.0", "1.10.3", "2.0.0-beta"])
def test_result_after_start_is_always_safe(version):
    import re
    payload = build_feedback_url(TEMPLATE, version, "win11").split("start=")[1]
    assert re.fullmatch(r"[A-Za-z0-9_-]{1,64}", payload)


def test_weird_version_with_plus_sign_still_safe():
    url = build_feedback_url(TEMPLATE, "1.2.0+dev", "win11")
    assert url.endswith("start=fb-1-2-0dev-win11")
