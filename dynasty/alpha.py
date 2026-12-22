"""运行 python -m dynasty.alpha 打开本地皇帝视角。"""

import argparse
import hashlib
import json
import secrets
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from .reign import Reign, date

ROOT = Path(__file__).resolve().parents[1]
SLOTS = ("auto", "1", "2", "3")
STATIC = {
    "/": ("alpha/index.html", "text/html"),
    "/app.js": ("alpha/app.js", "text/javascript"),
    "/style.css": ("alpha/style.css", "text/css"),
    "/favicon.ico": ("alpha/favicon.svg", "image/svg+xml"),
}


def fingerprint():
    h = hashlib.sha256(b"reign-1")
    for name in ("offices.db", "military.db", "economy.db", "zhonghua.json"):
        h.update((ROOT / "data" / name).read_bytes())
    return h.hexdigest()


class Session:
    def __init__(self, folder):
        self.folder = folder
        self.folder.mkdir(parents=True, exist_ok=True)
        self.version = fingerprint()
        self.game = self.read("auto") if self.path("auto").exists() else Reign()
        self.token = secrets.token_hex(16)

    def path(self, slot):
        if slot not in SLOTS:
            raise ValueError("未知存档位")
        return self.folder / (slot + ".json")

    def save(self, slot):
        dest = self.path(slot)
        tmp = dest.with_suffix(".tmp")
        tmp.write_text(
            json.dumps(
                {
                    "version": self.version,
                    "day": self.game.g.day,
                    "seed": self.game.seed,
                    "actions": self.game.actions,
                },
                ensure_ascii=False,
            ),
            encoding="utf8",
        )
        tmp.replace(dest)

    def read(self, slot):
        data = json.loads(self.path(slot).read_text(encoding="utf8"))
        if data["version"] != self.version:
            raise ValueError("开局模板或版本不同")
        game = Reign(data["seed"])
        try:
            for a in data["actions"]:
                game.act(a)
            if game.g.day != data["day"]:
                raise ValueError("存档时间不符")
        except Exception:
            game.close()
            raise
        return game

    def state(self):
        slots = {}
        for k in SLOTS:
            if self.path(k).is_file():
                data = json.loads(self.path(k).read_text(encoding="utf8"))
                slots[k] = date(data["day"]) + " · " + str(data["seed"])
        return {**self.game.state(), "slots": slots, "token": self.token}

    def change(self, req):
        if req["token"] != self.token or req["revision"] != len(self.game.actions):
            raise ValueError("本局已变更，请刷新页面")
        a = req["action"]
        if a["kind"] == "save":
            self.save(a["slot"])
            return
        if a["kind"] in ("new", "load"):
            new = Reign(a["seed"]) if a["kind"] == "new" else self.read(a["slot"])
            self.game.close()
            self.game = new
            self.token = secrets.token_hex(16)
        else:
            self.game.act(a)
        self.save("auto")


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(3)

    def log_message(self, format, *args):
        pass

    def local(self):
        host = f"127.0.0.1:{self.server.server_port}"
        return (
            self.headers.get("Host") == host
            and self.headers.get("Origin", "http://" + host) == "http://" + host
        )

    def reply(self, data, mime="application/json", status=200):
        raw = data if isinstance(data, bytes) else json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if not self.local():
            return self.send_error(403)
        if self.path == "/version":
            return self.reply({"game": "dynasty-reign-alpha"})
        if self.path == "/state":
            return self.reply(self.server.session.state())
        if self.path in STATIC:
            file, mime = STATIC[self.path]
            return self.reply((ROOT / file).read_bytes(), mime)
        self.send_error(404)

    def do_POST(self):
        if (
            not self.local()
            or self.path != "/act"
            or self.headers.get_content_type() != "application/json"
        ):
            return self.send_error(403)
        try:
            size = int(self.headers["Content-Length"])
            if not 0 < size <= 4096:
                raise ValueError("命令过长")
            self.server.session.change(json.loads(self.rfile.read(size)))
        except (KeyError, ValueError, TypeError, OSError) as e:
            return self.reply({"error": str(e)}, status=400)
        self.reply(self.server.session.state())


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--no-browser", action="store_true")
    args = p.parse_args()
    url = f"http://127.0.0.1:{args.port}/"
    if not args.no_browser:
        try:
            with urllib.request.urlopen(url + "version", timeout=2) as response:
                if json.load(response).get("game") == "dynasty-reign-alpha":
                    webbrowser.open(url)
                    return
        except (OSError, ValueError):
            pass
    with HTTPServer(("127.0.0.1", args.port), Handler) as server:
        server.session = Session(ROOT / "saves" / "alpha")
        print(url, flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.session.game.close()


if __name__ == "__main__":
    main()
