"""Жесты клавиши диктовки → команды. Чистый автомат: время и таймер приходят снаружи.

Порт версии для macOS, жесты:
- удержание > HOLD_THRESHOLD_SEC — запись, пока держишь; отпустил → вставка;
- двойное (второе нажатие начато ≤ DOUBLE_TAP_THRESHOLD_SEC после начала первого) — вкл/выкл
  непрерывной записи: включение — на нажатии (микрофон сразу), выключение — на отпускании
  (хвост вставляется, когда клавиша уже отпущена: правый Alt + наш Ctrl+V дали бы AltGr+V);
- в непрерывной одиночное — отрез: кусок с прошлого отреза вставляется, запись идёт;
  удержание в непрерывной — кусок уходит на отпускание;
- одиночное вне непрерывной — ничего (микрофон закрыть, звук выбросить);
- клавиша + другая клавиша (аккорд, например правый Ctrl+C) — не жест.

Команды в emit(name):
  'mic_open'       — клавиша нажата вне записи: открыть микрофон заранее, чтобы не потерять начало;
  'mic_discard'    — жеста записи не вышло (короткое, аккорд, удержание сорвано аккордом):
                     закрыть микрофон, звук выбросить, плашку спрятать;
  'hold_start'     — удержание началось: плашка «запись», таймер с начала нажатия;
  'hold_end'       — удержание кончилось: распознать и вставить;
  'continuous_on'  — включить непрерывную запись (микрофон открыть, если закрыт);
  'continuous_off' — выключить непрерывную, хвост вставить;
  'cut'            — отрез в непрерывной: вставить кусок с прошлого отреза, запись идёт.
"""
import threading

DOUBLE_TAP_THRESHOLD_SEC = 0.45
HOLD_THRESHOLD_SEC = 0.25


class DictationGestures:
    def __init__(self, emit) -> None:
        self.emit = emit
        self.lock = threading.Lock()
        self.continuous = False        # непрерывная запись включена
        self.down_at = None            # клавиша зажата с этого мига
        self.press_id = 0              # номер нажатия: таймер удержания сверяет, своё ли
        self.chord = False             # пока держали, нажали другую клавишу
        self.hold_started = False
        self.discarded = False         # mic_discard по этому нажатию уже отправлен
        self.second_tap = False        # это нажатие — вторая половина двойного
        self.off_on_release = False    # второе нажатие выключает непрерывную — на отпускании
        self.last_tap_at = 0.0         # начало прошлого короткого нажатия (0 — двойное не взведено)

    def key_down(self, now: float) -> int | None:
        """Вернёт номер нажатия, если снаружи надо завести таймер удержания."""
        with self.lock:
            if self.down_at is not None:
                return None            # автоповтор
            self.down_at = now
            self.press_id += 1
            self.chord = False
            self.hold_started = False
            self.discarded = False
            self.off_on_release = False
            self.second_tap = bool(self.last_tap_at) and now - self.last_tap_at <= DOUBLE_TAP_THRESHOLD_SEC
            if self.second_tap:
                self.last_tap_at = 0.0
                if self.continuous:
                    self.off_on_release = True     # выключим на отпускании: хвост вставится без зажатой клавиши
                else:
                    self.continuous = True
                    self.emit('continuous_on')     # сразу: микрофон нужен с этого мига
                return None
            if not self.continuous:
                self.emit('mic_open')
            return self.press_id

    def hold_timer_fired(self, press_id: int) -> None:
        with self.lock:
            if press_id != self.press_id or self.down_at is None or self.chord or self.second_tap:
                return
            self.hold_started = True
            if not self.continuous:
                self.emit('hold_start')

    def other_key_down(self) -> None:
        """Любая другая клавиша (кроме наших SendInput — их хук отсеивает сам)."""
        with self.lock:
            if self.down_at is None or self.second_tap or self.chord:
                return
            self.chord = True
            if self.hold_started and not self.continuous:
                # Медленный Ctrl+C: запись уже пошла — сорвать её, а не вставлять мусор.
                self.hold_started = False
                self.discarded = True
                self.emit('mic_discard')

    def key_up(self, now: float) -> None:
        with self.lock:
            if self.down_at is None:
                return
            pressed_at, self.down_at = self.down_at, None
            if self.second_tap:
                if self.off_on_release:
                    self.off_on_release = False
                    self.continuous = False
                    self.emit('continuous_off')
                return
            if self.chord:
                if not self.continuous and not self.discarded:
                    self.emit('mic_discard')
                return
            if self.hold_started:
                self.emit('cut' if self.continuous else 'hold_end')
                return
            self.last_tap_at = pressed_at
            self.emit('cut' if self.continuous else 'mic_discard')
