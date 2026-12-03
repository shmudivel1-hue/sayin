"""Вставка текста в АКТИВНОЕ окно: буфер (с возвратом) → Ctrl+V → (Enter).

Правила: окно — GetForegroundWindow() как есть, фокус не трогаем;
окно «от имени администратора» — клавиши не шлём, текст оставляем в буфере (старый не возвращаем).

insert_text(text, press_enter=False) -> InsertResult(ok, hwnd, title, reason, ms, paste_ms, read_by_target)
  paste_ms       — от вызова до отправленного Ctrl+V;
  ms             — всё время вызова, включая ожидание чтения и возврат буфера;
  read_by_target — окно действительно забрало текст из буфера (WM_RENDERFORMAT); False — окно
                   не откликнулось и на повторный Ctrl+V за READ_TIMEOUT_SEC (нет поля ввода и т. п.);
  attempts       — сколько раз нажали Ctrl+V (1 или 2).
Причины отказа (reason): 'empty_text', 'no_window', 'admin_window', 'clipboard_busy', 'send_input_failed'.
"""
import logging
import time
from dataclasses import dataclass

from . import clipboard_guard, clipboard_text_offer, foreground_window, key_sender
from . import win32_api as w

log = logging.getLogger('diktovka.text_inserter')

# Сколько ждать, пока окно заберёт текст: не забрало за первую паузу — Ctrl+V ещё раз, ждать вторую.
# Повтор безопасен: текст существует только «по требованию», и окно-цель его не получало.
# Зачем повтор: Блокнот Windows 11 изредка (1 из 15 на ноутбуке 2016 г.) пропускает Ctrl+V — видимо, буфер в этот миг
# держит открытым наблюдатель (клиент удалённого рабочего стола), а Блокнот молча сдаётся.
READ_WAITS_SEC = (0.4, 0.6)
READ_TIMEOUT_SEC = sum(READ_WAITS_SEC)
AFTER_READ_SEC = 0.05           # запас после чтения, прежде чем вернуть старый буфер
ENTER_DELAY_SEC = 0.03

REASON_TEXT_RU = {
    'empty_text': 'нечего вставлять',
    'no_window': 'нет активного окна для вставки',
    'admin_window': 'Окно запущено от администратора — вставка невозможна, текст в буфере обмена',
    'clipboard_busy': 'буфер обмена занят другой программой',
    'send_input_failed': 'Windows не приняла нажатие Ctrl+V',
}


@dataclass
class InsertResult:
    ok: bool
    hwnd: int = 0
    title: str = ''
    reason: str = ''
    ms: int = 0
    paste_ms: int = 0
    read_by_target: bool = False
    attempts: int = 0

    def as_key_values(self) -> str:
        return (f'OK={int(self.ok)} HWND=0x{self.hwnd:X} TITLE="{self.title}" REASON={self.reason or "-"} '
                f'READ={int(self.read_by_target)} ATTEMPTS={self.attempts} PASTE_MS={self.paste_ms} MS={self.ms}')


def _elapsed_ms(started: float) -> int:
    return int((time.perf_counter() - started) * 1000)


def _leave_text_in_clipboard(text: str) -> None:
    try:
        clipboard_guard.put_text(text)
    except OSError:
        log.exception('EVENT=fallback_clipboard_failed')


def _paste(text: str, press_enter: bool, result: InsertResult, started: float) -> None:
    reader_pids = foreground_window.window_process_ids(result.hwnd)
    with clipboard_guard.ClipboardGuard():
        clipboard_text_offer.offer_text(text, reader_pids)
        for attempt, wait_sec in enumerate(READ_WAITS_SEC, 1):
            key_sender.send_ctrl_v()
            result.paste_ms = result.paste_ms or _elapsed_ms(started)
            result.attempts = attempt
            result.read_by_target = clipboard_text_offer.wait_until_read(wait_sec)
            if result.read_by_target:
                break
        time.sleep(AFTER_READ_SEC)
        if press_enter:              # Enter — только после того, как текст забран, иначе обгонит вставку
            key_sender.send_enter()
            time.sleep(ENTER_DELAY_SEC)


def insert_text(text: str, press_enter: bool = False) -> InsertResult:
    started = time.perf_counter()
    if not text:
        return InsertResult(False, reason='empty_text')
    hwnd = foreground_window.active_window()
    if not hwnd:
        _leave_text_in_clipboard(text)
        return InsertResult(False, reason='no_window', ms=_elapsed_ms(started))
    result = InsertResult(False, hwnd=int(hwnd), title=w.window_text(hwnd))
    if foreground_window.window_needs_more_rights(hwnd):
        _leave_text_in_clipboard(text)
        result.reason = 'admin_window'
    else:
        try:
            _paste(text, press_enter, result, started)
            result.ok = True
        except clipboard_guard.ClipboardBusy:
            result.reason = 'clipboard_busy'
        except OSError:
            log.exception('EVENT=send_failed')
            result.reason = 'send_input_failed'
    result.ms = _elapsed_ms(started)
    log.info('EVENT=insert %s CHARS=%d', result.as_key_values(), len(text))
    return result
