"""Поддельный GitHub Releases API на 127.0.0.1 для проверки обновлялки. Печатает KEY=value.

  python tools/fake_release_server.py --port 8765 --version 9.9.9 [--no-digest] [--bad-sha] [--truncate] [--payload файл]
                                      [--notes release-notes.txt]
Отдаёт /repos/test/skazal/releases/latest и /download/Skazal-Setup.exe.
--no-digest — эталон только в теле релиза (формат release-notes.txt); --truncate — файл короче заявленного.
"""
import argparse
import hashlib
import http.server
import json


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--version", default="9.9.9")
    parser.add_argument("--no-digest", action="store_true")
    parser.add_argument("--bad-sha", action="store_true")
    parser.add_argument("--truncate", action="store_true")
    parser.add_argument("--payload", default="", help="отдавать этот файл (настоящий Skazal-Setup.exe) вместо заглушки")
    parser.add_argument("--notes", default="", help="тело релиза из этого файла (настоящий release-notes.txt)")
    args = parser.parse_args()
    payload = open(args.payload, "rb").read() if args.payload else b"MZ" + b"fake Skazal installer " * 4000
    sha = "0" * 64 if args.bad_sha else hashlib.sha256(payload).hexdigest()
    base = f"http://127.0.0.1:{args.port}"
    notes = f"Сказал {args.version}\nSHA256: {sha}\nSize: {len(payload)}\nЧто нового:\n- тестовый релиз\n"
    if args.notes:
        notes = open(args.notes, encoding="utf-8").read()
    asset = {"name": "Skazal-Setup.exe", "browser_download_url": f"{base}/download/Skazal-Setup.exe",
             "size": 0 if args.no_digest else len(payload), "digest": None if args.no_digest else "sha256:" + sha}
    routes = {
        "/repos/test/skazal/releases/latest": json.dumps(
            {"tag_name": "v" + args.version, "body": notes, "assets": [asset]}).encode(),
        "/download/Skazal-Setup.exe": payload[:-500] if args.truncate else payload,
    }

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            body = routes.get(self.path)
            self.send_response(200 if body is not None else 404)
            self.send_header("Content-Length", str(len(body or b"")))
            self.end_headers()
            self.wfile.write(body or b"")

    print(f"FAKE_API={base} REPO=test/skazal PAYLOAD_SHA256={hashlib.sha256(payload).hexdigest()} "
          f"SERVED_SHA256={sha}", flush=True)
    http.server.HTTPServer(("127.0.0.1", args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
