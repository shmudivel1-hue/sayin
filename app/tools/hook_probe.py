"""Печатать жесты клавиши диктовки: python tools/hook_probe.py [--key right_ctrl] [--seconds 30]

Каждая команда — строка GESTURE=<команда> T=<секунды от старта>. Ctrl+C или --seconds — выход.
"""
import argparse
import logging
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from diktovka import win32_api  # noqa: E402
from diktovka.gesture_listener import GestureListener  # noqa: E402
from diktovka.keyboard_hook import KEY_CODES  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--key', default='right_ctrl', choices=sorted(KEY_CODES))
    parser.add_argument('--seconds', type=float, default=0, help='0 — пока не прервут')
    parser.add_argument('--verbose', action='store_true')
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING,
                        format='%(asctime)s %(name)s %(message)s')
    sys.stdout.reconfigure(encoding='utf-8', line_buffering=True)
    win32_api.make_process_dpi_aware()
    started = time.monotonic()

    def emit(command: str) -> None:
        print(f'GESTURE={command} T={time.monotonic() - started:.3f}', flush=True)

    listener = GestureListener(args.key, emit)
    listener.start()
    print(f'STATUS=listening KEY={args.key}', flush=True)
    try:
        while not args.seconds or time.monotonic() - started < args.seconds:
            time.sleep(0.05)
    except KeyboardInterrupt:
        pass
    listener.stop()
    print('STATUS=stopped', flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
