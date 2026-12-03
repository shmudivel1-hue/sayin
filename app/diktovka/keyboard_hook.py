"""Глобальный хук клавиатуры (WH_KEYBOARD_LL) для клавиши диктовки.

Хук живёт в своём потоке с циклом сообщений и только кладёт события в очередь —
обратные вызовы идут из второго потока: медленный обработчик не задержит ввод
всей системы и Windows не снимет хук по LowLevelHooksTimeout.

- автоповтор клавиши гасится (повторный down без up);
- наши собственные SendInput (dwExtraInfo == DIKTOVKA_INPUT_MARK) — не «другая клавиша»;
- AltGr: перед правым Alt Windows шлёт фальшивый левый Ctrl (scanCode с битом 0x200) — не аккорд;
- правый Ctrl / правый Alt не глотаются; Caps Lock / Scroll Lock / Pause глотаются,
  чтобы не переключали регистр и режимы.
"""
import ctypes
import logging
import queue
import threading
import time
from ctypes import wintypes as wt

from . import win32_api as w

log = logging.getLogger('diktovka.keyboard_hook')

KEY_CODES = {
    'right_ctrl': w.VK_RCONTROL,
    'right_alt': w.VK_RMENU,
    'caps_lock': w.VK_CAPITAL,
    'scroll_lock': w.VK_SCROLL,
    'pause': w.VK_PAUSE,
}
SWALLOWED_KEYS = {'caps_lock', 'scroll_lock', 'pause'}
FAKE_ALTGR_CTRL_SCAN_BIT = 0x200

_DOWN_MESSAGES = (w.WM_KEYDOWN, w.WM_SYSKEYDOWN)
_UP_MESSAGES = (w.WM_KEYUP, w.WM_SYSKEYUP)


class KeyboardHook:
    def __init__(self, key_name, on_key_down, on_key_up, on_other_key) -> None:
        self.on_key_down = on_key_down      # (now: float) -> None
        self.on_key_up = on_key_up          # (now: float) -> None
        self.on_other_key = on_other_key    # () -> None
        self.key_name = ''
        self.vk = 0
        self.set_key(key_name)
        self._key_is_down = False
        self._events = queue.Queue()
        self._hook_thread_id = 0
        self._hook_handle = None
        self._ready = threading.Event()
        self._hook_proc = w.HOOKPROC(self._on_hook_event)   # ссылку держать, иначе сборщик убьёт
        self._hook_thread = threading.Thread(target=self._run_hook_loop, name='diktovka-kbd-hook', daemon=True)
        self._dispatch_thread = threading.Thread(target=self._run_dispatch, name='diktovka-kbd-dispatch',
                                                 daemon=True)

    def set_key(self, key_name: str) -> None:
        if key_name not in KEY_CODES:
            raise ValueError(f'unknown key {key_name!r}, known: {", ".join(KEY_CODES)}')
        self.key_name, self.vk = key_name, KEY_CODES[key_name]
        self._key_is_down = False
        log.info('KEY=%s VK=0x%02X', key_name, self.vk)

    @property
    def key_is_down(self) -> bool:
        return self._key_is_down

    @property
    def key_is_swallowed(self) -> bool:
        return self.key_name in SWALLOWED_KEYS

    def force_release(self) -> bool:
        """Отпускание клавиши прошло мимо хука (окно администратора, экран блокировки): считать её отпущенной.
        Событие 'up' идёт той же очередью, что и настоящие, — порядок команд жестов не ломается."""
        if not self._key_is_down:
            return False
        self._key_is_down = False
        self._events.put(('up', time.monotonic()))
        return True

    def start(self) -> None:
        self._dispatch_thread.start()
        self._hook_thread.start()
        if not self._ready.wait(2.0) or not self._hook_handle:
            raise OSError('SetWindowsHookExW(WH_KEYBOARD_LL) failed')

    def stop(self) -> None:
        if self._hook_thread_id:
            w.user32.PostThreadMessageW(self._hook_thread_id, w.WM_QUIT, 0, 0)
        self._events.put(None)

    # --- поток хука ---

    def _run_hook_loop(self) -> None:
        self._hook_thread_id = w.kernel32.GetCurrentThreadId()
        self._hook_handle = w.user32.SetWindowsHookExW(
            w.WH_KEYBOARD_LL, self._hook_proc, w.kernel32.GetModuleHandleW(None), 0)
        if not self._hook_handle:
            log.error('EVENT=hook_failed ERROR=%s', ctypes.get_last_error())
        self._ready.set()
        if not self._hook_handle:
            return
        log.info('EVENT=hook_started KEY=%s', self.key_name)
        msg = wt.MSG()
        while w.user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            pass
        w.user32.UnhookWindowsHookEx(self._hook_handle)
        self._hook_handle = None
        log.info('EVENT=hook_stopped')

    def _on_hook_event(self, n_code, w_param, l_param):
        try:
            if n_code == 0 and self._handle(w_param, w.KBDLLHOOKSTRUCT.from_address(l_param)):
                return 1
        except Exception:                      # исключение в хуке не должно ронять ввод
            log.exception('EVENT=hook_callback_error')
        return w.user32.CallNextHookEx(None, n_code, w_param, l_param)

    def _handle(self, message: int, event) -> bool:
        """Вернёт True, если событие надо проглотить."""
        if event.dwExtraInfo == w.DIKTOVKA_INPUT_MARK:
            return False
        is_down, is_up = message in _DOWN_MESSAGES, message in _UP_MESSAGES
        if event.vkCode == self.vk:
            if is_down and not self._key_is_down:
                self._key_is_down = True
                self._events.put(('down', time.monotonic()))
            elif is_up and self._key_is_down:
                self._key_is_down = False
                self._events.put(('up', time.monotonic()))
            return self.key_name in SWALLOWED_KEYS
        if is_down and not self._is_fake_altgr_ctrl(event):
            self._events.put(('other', 0.0))
        return False

    def _is_fake_altgr_ctrl(self, event) -> bool:
        return (self.key_name == 'right_alt' and event.vkCode == w.VK_LCONTROL
                and bool(event.scanCode & FAKE_ALTGR_CTRL_SCAN_BIT))

    # --- поток обработчиков ---

    def _run_dispatch(self) -> None:
        handlers = {'down': lambda t: self.on_key_down(t), 'up': lambda t: self.on_key_up(t),
                    'other': lambda t: self.on_other_key()}
        while True:
            item = self._events.get()
            if item is None:
                return
            kind, now = item
            try:
                handlers[kind](now)
            except Exception:
                log.exception('EVENT=handler_error KIND=%s', kind)
