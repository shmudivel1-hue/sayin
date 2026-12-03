"""Проверить обновление на GitHub Releases (и по желанию скачать со сверкой размера и SHA256). Печатает KEY=value.

  python tools/check_update.py [--repo OWNER/REPO] [--api-base URL] [--current 1.0.0] [--download DIR]
Без --repo берётся UPDATE_REPO из diktovka/update_source.py. 404 (релизов нет) → UPDATE=none.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8")

from diktovka import VERSION, updater  # noqa: E402
from diktovka.update_source import GITHUB_API_BASE, resolve_repo  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", default="")
    parser.add_argument("--api-base", default=GITHUB_API_BASE)
    parser.add_argument("--current", default=VERSION)
    parser.add_argument("--download", default="")
    args = parser.parse_args()
    repo = args.repo or resolve_repo()
    if not repo:
        print("REPO=none UPDATE=skipped")
        return 0
    try:
        info = updater.check(repo, api_base=args.api_base, current=args.current)
    except updater.UpdateError as error:
        print(f"REPO={repo} ERROR={error}")
        return 2
    if not info:
        print(f"REPO={repo} CURRENT={args.current} UPDATE=none")
        return 0
    print(f"REPO={repo} CURRENT={args.current} UPDATE={info.version} URL={info.url} SIZE={info.size} SHA256={info.sha256}")
    if args.download:
        try:
            path = updater.download(info, Path(args.download))
        except updater.UpdateError as error:
            print(f"DOWNLOAD=failed ERROR={error} LEFT_FILES={len(list(Path(args.download).glob('*')))}")
            return 3
        print(f"DOWNLOAD={path} BYTES={path.stat().st_size} SIZE_SHA256_OK=1")
    return 0


if __name__ == "__main__":
    sys.exit(main())
