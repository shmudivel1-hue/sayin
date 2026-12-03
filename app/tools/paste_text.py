"""Вставить текст в активное окно, как это сделает приложение: python tools/paste_text.py "текст" [--enter] [--delay 2]

Печатает KEY=value: OK, HWND, TITLE, REASON, READ, PASTE_MS, MS (+ REASON_RU при отказе).
"""
import argparse
import logging
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from diktovka import text_inserter, win32_api  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('text')
    parser.add_argument('--enter', action='store_true', help='нажать Enter после вставки')
    parser.add_argument('--delay', type=float, default=0.0, help='подождать N секунд (успеть кликнуть в нужное окно)')
    parser.add_argument('--verbose', action='store_true')
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING,
                        format='%(asctime)s %(name)s %(message)s')
    win32_api.make_process_dpi_aware()
    time.sleep(args.delay)
    result = text_inserter.insert_text(args.text, press_enter=args.enter)
    sys.stdout.reconfigure(encoding='utf-8')
    print(result.as_key_values())
    if not result.ok:
        print(f'REASON_RU="{text_inserter.REASON_TEXT_RU.get(result.reason, result.reason)}"')
    return 0 if result.ok else 1


if __name__ == '__main__':
    sys.exit(main())
