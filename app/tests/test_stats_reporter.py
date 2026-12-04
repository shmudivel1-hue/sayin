import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from diktovka import stats_transport
from diktovka.site_config import SiteConfig
from diktovka.stats_payload import MAX_BODY_BYTES, build_payload, encode_body
from diktovka.stats_reporter import StatsReporter
from diktovka.usage_stats import UsageStats

DAY = "2026-12-04"


# ---------- тело запроса ----------
def test_payload_has_exactly_four_keys_with_clamped_ints():
    payload = build_payload("1.2.0", "win11", 120, 3)
    assert payload == {"version": "1.2.0", "os": "win11", "words_inserted": 120, "words_corrected": 3}
    huge = build_payload("v" * 50, "o" * 90, 5_000_000, -4)
    assert list(huge) == ["version", "os", "words_inserted", "words_corrected"]
    assert len(huge["version"]) == 20 and len(huge["os"]) == 40
    assert huge["words_inserted"] == 1_000_000 and huge["words_corrected"] == 0


def test_body_is_small_json():
    body = encode_body(build_payload("1.2.0", "win11", 120, 3))
    assert json.loads(body) == {"version": "1.2.0", "os": "win11", "words_inserted": 120, "words_corrected": 3}
    assert len(body) <= MAX_BODY_BYTES
    with pytest.raises(ValueError):
        encode_body({"x": "y" * 2000})


# ---------- поддельный сервер ----------
class FakeCollector:
    def __init__(self, status):
        self.status, self.requests = status, []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length", 0))
                outer.requests.append((self.headers.get("Content-Type"), json.loads(self.rfile.read(length))))
                self.send_response(outer.status)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *args):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}/in"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def collector_factory():
    made = []

    def make(status):
        made.append(FakeCollector(status))
        return made[-1]
    yield make
    for item in made:
        item.close()


@pytest.mark.parametrize("status,outcome", [(204, stats_transport.SENT), (400, stats_transport.STOP_TODAY),
                                            (413, stats_transport.STOP_TODAY), (429, stats_transport.STOP_TODAY),
                                            (500, stats_transport.RETRY_LATER), (503, stats_transport.RETRY_LATER)])
def test_transport_outcomes(collector_factory, status, outcome):
    collector = collector_factory(status)
    assert stats_transport.post_stats(collector.url, build_payload("1.2.0", "win11", 5, 1), timeout=3) == outcome
    content_type, body = collector.requests[0]
    assert content_type == "application/json" and set(body) == {"version", "os", "words_inserted", "words_corrected"}


def test_transport_without_network_is_retry_later():
    assert stats_transport.post_stats("http://127.0.0.1:9/in", build_payload("1.2.0", "win11", 5, 1), timeout=1) \
        == stats_transport.RETRY_LATER


# ---------- раз в день ----------
class Rig:
    def __init__(self, tmp_path, outcome=stats_transport.SENT, config=None, enabled=True):
        self.enabled = enabled
        self.config = config or SiteConfig("https://t.me/x?start=fb", "https://stats.example/in", True)
        self.stats = UsageStats(lambda: self.enabled, tmp_path / "stats.json")
        self.day = DAY
        self.outcome, self.sent = outcome, []
        self.reporter = StatsReporter(self.stats, lambda: self.enabled, lambda: self.config, "1.2.0", "win11",
                                      post=self._post, today=lambda: self.day)

    def _post(self, url, payload):
        self.sent.append((url, payload))
        return self.outcome


def test_nothing_is_sent_while_checkbox_is_off(tmp_path):
    rig = Rig(tmp_path, enabled=False)
    rig.stats.add_inserted(50)
    assert rig.reporter.send_if_due() == "off" and rig.sent == []


def test_nothing_is_sent_without_address_or_with_kill_switch(tmp_path):
    rig = Rig(tmp_path, config=SiteConfig(stats_url="", stats_enabled=True))
    rig.stats.add_inserted(5)
    assert rig.reporter.send_if_due() == "no_address"
    rig.config = SiteConfig(stats_url="https://stats.example/in", stats_enabled=False)
    assert rig.reporter.send_if_due() == "no_address" and rig.sent == []


def test_nothing_to_send_means_no_request(tmp_path):
    rig = Rig(tmp_path)
    assert rig.reporter.send_if_due() == "nothing" and rig.sent == []


def test_204_sends_exact_payload_zeroes_counters_and_waits_for_tomorrow(tmp_path):
    rig = Rig(tmp_path)
    rig.stats.add_inserted(120)
    rig.stats.add_corrected(3)
    assert rig.reporter.send_if_due() == stats_transport.SENT
    assert rig.sent == [("https://stats.example/in",
                         {"version": "1.2.0", "os": "win11", "words_inserted": 120, "words_corrected": 3})]
    assert rig.stats.totals() == (0, 0)
    rig.stats.add_inserted(8)
    assert rig.reporter.send_if_due() == "done_today" and len(rig.sent) == 1
    rig.day = "2026-12-05"
    assert rig.reporter.send_if_due() == stats_transport.SENT and rig.sent[1][1]["words_inserted"] == 8


@pytest.mark.parametrize("outcome", [stats_transport.STOP_TODAY])
def test_400_413_429_stop_for_the_day_and_keep_counters(tmp_path, outcome):
    rig = Rig(tmp_path, outcome=outcome)
    rig.stats.add_inserted(40)
    assert rig.reporter.send_if_due() == outcome
    assert rig.stats.totals() == (40, 0)
    assert rig.reporter.send_if_due() == "done_today" and len(rig.sent) == 1
    rig.day, rig.outcome = "2026-12-05", stats_transport.SENT              # завтра можно снова
    assert rig.reporter.send_if_due() == stats_transport.SENT and rig.stats.totals() == (0, 0)


def test_no_network_retries_next_time_and_keeps_counters(tmp_path):
    rig = Rig(tmp_path, outcome=stats_transport.RETRY_LATER)
    rig.stats.add_inserted(40)
    assert rig.reporter.send_if_due() == stats_transport.RETRY_LATER
    assert rig.stats.totals() == (40, 0)
    rig.outcome = stats_transport.SENT
    assert rig.reporter.send_if_due() == stats_transport.SENT and len(rig.sent) == 2


def test_full_path_against_local_server_204_and_429(tmp_path, collector_factory):
    collector = collector_factory(204)
    rig = Rig(tmp_path, config=SiteConfig("https://t.me/x?start=fb", collector.url, True))
    rig.reporter._post = stats_transport.post_stats
    rig.stats.add_inserted(9)
    assert rig.reporter.send_if_due() == stats_transport.SENT
    assert collector.requests[0][1] == {"version": "1.2.0", "os": "win11", "words_inserted": 9, "words_corrected": 0}
    assert rig.stats.totals() == (0, 0)
    collector.status, rig.day = 429, "2026-12-05"
    rig.stats.add_inserted(4)
    assert rig.reporter.send_if_due() == stats_transport.STOP_TODAY and rig.stats.totals() == (4, 0)
    assert rig.reporter.send_if_due() == "done_today" and len(collector.requests) == 2
