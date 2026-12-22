"""运行 python -m dynasty.alpha 打开本地皇帝视角。"""

import argparse
import hashlib
import json
import secrets
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .hierarchy import dossier_hierarchy
from .reign import Reign, date

ROOT = Path(__file__).resolve().parents[1]
V2 = "22b6439bbd013a4751cc7e37c6b9f22c293e4a569842ddba79da16157f523298"
SLOTS = ("auto", "1", "2", "3")
STATIC = {
    "/": ("alpha/index.html", "text/html"),
    "/app.js": ("alpha/app.js", "text/javascript"),
    "/style.css": ("alpha/style.css", "text/css"),
    "/shell.css": ("alpha/shell.css", "text/css"),
    "/workspaces.css": ("alpha/workspaces.css", "text/css"),
    "/theme.css": ("alpha/theme.css", "text/css"),
    "/favicon.ico": ("alpha/favicon.svg", "image/svg+xml"),
}

PORTRAITS = json.loads((ROOT / "alpha" / "portraits" / "manifest.json").read_text(encoding="utf8"))
for _actor in PORTRAITS:
    STATIC[f"/portraits/{_actor}.webp"] = (f"alpha/portraits/{_actor}.webp", "image/webp")


def portrait_url(actor, person, seed):
    art = PORTRAITS.get(actor)
    if not art or person["name"] not in (art["name"], art.get("revised_name", art["name"])) or art["sex"] != person["sex"]:
        return None
    if art["default_seed_only"] and seed != 617:
        return None
    return f"/portraits/{actor}.webp"


def fingerprint(legacy=False, previous=False, previous_family=False, previous_names=False, previous_assets=False, previous_wealth=False):
    salt = b"reign-1" if legacy else b"reign-3" if previous else b"reign-4" if previous_family else b"reign-5" if previous_names else b"reign-6" if previous_assets else b"reign-7" if previous_wealth else b"reign-8"
    h = hashlib.sha256(salt)
    files = ["offices.db", "military.db", "economy.db", "zhonghua.json"]
    if not legacy:
        files.append("characters.db")
    for name in files:
        h.update((ROOT / "data" / name).read_bytes())
    return h.hexdigest()


class Session:
    def __init__(self, folder, legacy=None, previous=None, relations=None, family=None, assets=None):
        self.previous = previous
        self.relations = relations
        self.family = family
        self.assets = assets
        self.legacy = legacy
        self.folder = folder
        self.folder.mkdir(parents=True, exist_ok=True)
        self.version = fingerprint()
        self.game = self.read("auto") if self.source("auto").exists() else Reign()
        self.token = secrets.token_hex(16)

    def path(self, slot):
        if slot not in SLOTS:
            raise ValueError("未知存档位")
        return self.folder / (slot + ".json")

    def source(self, slot):
        path = self.path(slot)
        if not path.is_file() and self.assets and (self.assets / path.name).is_file():
            return self.assets / path.name
        if not path.is_file() and self.family and (self.family / path.name).is_file():
            return self.family / path.name
        if not path.is_file() and self.relations and (self.relations / path.name).is_file():
            return self.relations / path.name
        if not path.is_file() and self.previous and (self.previous / path.name).is_file():
            return self.previous / path.name
        if not path.is_file() and self.legacy:
            return self.legacy / path.name
        return path

    def save(self, slot):
        dest = self.path(slot)
        tmp = dest.with_suffix(".tmp")
        tmp.write_text(
            json.dumps(
                {
                    "version": self.version,
                    "day": self.game.g.day,
                    "seed": self.game.seed,
                    "names_version": self.game.names_version,
                    "asset_replay_until": self.game.asset_replay_until,
                    "actions": self.game.actions,
                    "migration": self.game.migration,
                    "social_start": self.game.social_start,
                },
                ensure_ascii=False,
            ),
            encoding="utf8",
        )
        tmp.replace(dest)

    def read(self, slot):
        data = json.loads(self.source(slot).read_text(encoding="utf8"))
        old = data["version"] == fingerprint(legacy=True)
        v6 = fingerprint(previous_assets=True)
        v7 = fingerprint(previous_wealth=True)
        if not old and data["version"] not in (self.version, fingerprint(previous=True), fingerprint(previous_family=True), fingerprint(previous_names=True), v6, v7, V2):
            raise ValueError("开局模板或版本不同")
        count = len(data["actions"]) if old else data.get("migration", 0)
        if not 0 <= count <= len(data["actions"]):
            raise ValueError("迁移记录无效")
        start = len(data["actions"]) if old or data["version"] == V2 else data.get("social_start", 0)
        if not count <= start <= len(data["actions"]):
            raise ValueError("关系库迁移点无效")
        names_version = data["names_version"] if data["version"] in (self.version, fingerprint(previous_names=True), v6, v7) else 1
        asset_until = (len(data["actions"]) if data["version"] == v6 else
                       data.get("asset_replay_until", 0) if data["version"] in (self.version, v7) else 0)
        if type(asset_until) is not int or not 0 <= asset_until <= len(data["actions"]):
            raise ValueError("旧版资产回放区段无效")
        game = Reign(data["seed"], legacy=bool(start), names_version=names_version)
        if start and not count:
            game.upgrade()
        try:
            for i, a in enumerate(data["actions"]):
                if old and a.get("actor"):
                    a["actor"] = game.aliases[a["actor"]]
                game.act(a, replay_asset_record=i < asset_until)
                if i + 1 == count:
                    game.upgrade()
                if i + 1 == start:
                    game.start_society()
            if game.g.day != data["day"]:
                raise ValueError("存档时间不符")
        except Exception:
            game.close()
            raise
        return game

    def state(self):
        slots = {}
        for k in SLOTS:
            if self.source(k).is_file():
                data = json.loads(self.source(k).read_text(encoding="utf8"))
                slots[k] = date(data["day"]) + " · " + str(data["seed"])
        g = self.game
        state = g.state()
        reports = g.social.reports(g.emperor)
        known = {}
        for a, _, channel, _, _, _, claim, _ in reports:
            if channel not in ("查账", "查阅履历"):
                known.setdefault(a, claim)
        people = {}
        for a, p in g.people.items():
            person = p.copy()
            person["portrait"] = portrait_url(a, p, g.seed)
            if a != g.emperor:
                person.update(
                    loyal=known.get(a, "未探明"),
                    trait="待考察",
                    faction="宗室" if p["kind"] == "宗室" else "未核定",
                )
                for k in ("ambition", "favor"):
                    person.pop(k, None)
                for k in ("admin", "finance", "war", "virtue"):
                    person[k] = round(p[k] / 10) * 10
            people[a] = person
        state["pending"] = [
            dict(r, options=[[*o[:4], 0, *o[5:]] for o in r["options"]]) for r in g.pending
        ]
        return {
            **state,
            "people": people,
            "slots": slots,
            "token": self.token,
            "reports": reports,
            "terms": g.social.pending(g.emperor),
        }

    def profile(self, a, task, debug=False):
        g = self.game
        data = g.characters.detail(a, task)
        data["social"] = g.social.visible(g.emperor, a)
        data["genealogy"] = g.genealogy.profile(a, g.g.day, g.emperor)
        data["genealogy"]["family"] = g.family.visible(a)
        data["assets"] = g.assets.visible(a)
        data["estate"] = g.estates.visible(a)
        data["hierarchy"] = dossier_hierarchy(g, a, g.emperor, data["genealogy"], data["social"]["roles"])
        if debug:
            data["debug"] = g.social.debug(a)
        elif a != g.emperor:
            data.update(
                personality={}, preferences={}, traits={}, labels=[], xp_log=[], activity=[], apt={}
            )
            for s in data["skills"].values():
                for k in ("base", "effective", "potential", "proficiency"):
                    s[k] = round(s[k] / 10) * 10
                for k in ("recent", "last", "experience", "aptitude"):
                    s[k] = 0
            task = data["task"]
            for part in task["parts"].values():
                part["effective"] = round(part["effective"] / 10) * 10
            task["bonus"] = 0
            task["score"] = (
                round(sum(x["effective"] * x["weight"] for x in task["parts"].values()) / 100)
                if task["available"]
                else 0
            )
            task["margin"] = task["score"] - task["difficulty"] if task["available"] else None
        return data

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
            return self.reply({"game": "dynasty-family-wealth"})
        if urlsplit(self.path).path == "/candidates":
            game = self.server.session.game
            key = parse_qs(urlsplit(self.path).query).get("seat", [""])[0]
            if key not in game.posts:
                return self.reply({"error": "未知差遣"}, status=400)
            post = game.posts[key]
            return self.reply(
                {
                    actor: round(game.characters.suitability(actor, post["task"]) / 10) * 10
                    for actor, p in game.people.items()
                    if p["kind"] == post["kind"] and not p["post"] and p["alive"]
                }
            )
        if urlsplit(self.path).path == "/character":
            query = parse_qs(urlsplit(self.path).query)
            try:
                return self.reply(
                    self.server.session.profile(
                        query["id"][0], query.get("task", [None])[0], query.get("debug") == ["1"]
                    )
                )
            except (KeyError, ValueError):
                return self.reply({"error": "未知人物或任务"}, status=400)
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
        except (KeyError, ValueError, PermissionError, TypeError, OSError) as e:
            return self.reply({"error": str(e)}, status=400)
        self.reply(self.server.session.state())


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=8767)
    p.add_argument("--no-browser", action="store_true")
    p.add_argument("--save-dir", type=Path, help="使用单独试玩档目录，不读取旧档")
    args = p.parse_args()
    url = f"http://127.0.0.1:{args.port}/"
    if not args.no_browser:
        try:
            with urllib.request.urlopen(url + "version", timeout=2) as response:
                if json.load(response).get("game") == "dynasty-family-wealth":
                    webbrowser.open(url)
                    return
        except (OSError, ValueError):
            pass
    with HTTPServer(("127.0.0.1", args.port), Handler) as server:
        server.session = (Session(args.save_dir) if args.save_dir else Session(
            ROOT / "saves" / "wealth", ROOT / "saves" / "alpha", ROOT / "saves" / "characters",
            relations=ROOT / "saves" / "society", family=ROOT / "saves" / "family",
            assets=ROOT / "saves" / "assets",
        ))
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
