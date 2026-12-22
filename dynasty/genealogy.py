"""有凭据的宗谱；宗籍、血缘、收养与婚姻各自独立。"""

import sqlite3
from pathlib import Path

SCHEMA = Path(__file__).resolve().parents[1] / "data" / "genealogy.sql"
TABLES = ("clan", "clan_branch", "clan_membership", "parentage", "marriage", "guardian", "family_event")


class Genealogy:
    def __init__(self, people, *, royal=False):
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.db.executescript("PRAGMA foreign_keys=ON; CREATE TABLE character(id TEXT PRIMARY KEY);")
        self.db.executemany("INSERT INTO character VALUES(?)", ((p,) for p in people))
        self.db.executescript(SCHEMA.read_text(encoding="utf8"))
        if royal:
            self.clan("ZHOU", "周氏", "开局周氏宗籍")
            for person, row in people.items():
                if row["kind"] == "宗室":
                    self.member("ZHOU/" + person, person, "ZHOU", source="开局周氏宗籍", status="宗室")

    def register(self, actor):
        with self.db:
            self.db.execute("INSERT INTO character VALUES(?)", (actor,))

    def close(self):
        self.db.close()

    def _rows(self, sql, args=()):
        return [dict(row) for row in self.db.execute(sql, args)]

    def _insert(self, table, values, source):
        if not isinstance(source, str) or not source.strip():
            raise ValueError("宗谱记录缺少凭据")
        if not isinstance(values[0], str) or not values[0].strip():
            raise ValueError("宗谱记录缺少编号")
        try:
            with self.db:
                self.db.execute(
                    f"INSERT INTO {table} VALUES({','.join('?' for _ in values)})", values
                )
        except sqlite3.IntegrityError as exc:
            raise ValueError("宗谱记录重复、引用无效或不符合约束") from exc

    def clan(self, key, name, source):
        self._insert("clan", (key, name, source), source)

    def branch(self, key, clan, name, source):
        self._insert("clan_branch", (key, clan, name, source), source)

    def member(self, key, person, clan, *, source, branch=None, start=0, stop=None,
               descent="未载", status="未载", public=True):
        self._insert(
            "clan_membership", (key, person, clan, branch, start, stop, descent, status, source, public), source
        )

    def parent(self, key, parent, child, *, source, kind="血缘", start=0, stop=None,
               descent="未载", status="未载", public=True):
        # 检查记录涉及的整张谱。历史关系仍属家世，不能借停记日期绕过环路。
        if self.db.execute(
            """WITH RECURSIVE up(person) AS (
                 SELECT ? UNION SELECT t.parent FROM parentage t JOIN up ON t.child=up.person
               ) SELECT 1 FROM up WHERE person=?""",
            (parent, child),
        ).fetchone():
            raise ValueError("亲子记录会形成循环")
        self._insert(
            "parentage", (key, parent, child, kind, start, stop, descent, status, source, public), source
        )

    def marry(self, key, a, b, *, source, start=0, stop=None, status="未载", public=True):
        a, b = sorted((a, b))
        self._insert("marriage", (key, a, b, start, stop, status, source, public), source)

    def ancestors(self, person, day, *, kind="血缘", viewer=None, depth=3):
        """返回已知祖先及最短代距；不从隐藏的中间亲子边推知更远祖先。"""
        if kind not in ("血缘", "收养", "兼查"):
            raise ValueError("未知亲缘口径")
        if type(depth) is not int or not 1 <= depth <= 32:
            raise ValueError("查谱深度须在一至三十二代之间")
        return self._rows(
            """WITH RECURSIVE up(person, generation) AS (
                 SELECT :person,0 UNION
                 SELECT t.parent,up.generation+1 FROM parentage t JOIN up ON t.child=up.person
                 WHERE up.generation<:depth AND (:kind='兼查' OR t.kind=:kind)
                   AND t.start<=:day AND (t.stop IS NULL OR :day<t.stop)
                   AND (t.public=1 OR :viewer IN (t.parent,t.child))
               ) SELECT person,min(generation) AS generation FROM up WHERE generation>0
                 GROUP BY person ORDER BY generation,person""",
            dict(person=person, depth=depth, kind=kind, day=day, viewer=viewer),
        )

    def profile(self, person, day, viewer):
        params = dict(person=person, day=day, viewer=viewer)
        memberships = self._rows(
            """SELECT m.*,c.name AS clan,b.name AS branch FROM clan_membership m
               JOIN clan c ON c.id=m.clan_id LEFT JOIN clan_branch b ON b.id=m.branch_id
               WHERE m.person=:person AND m.start<=:day AND (m.public=1 OR m.person=:viewer)
               ORDER BY m.start,m.id""", params,
        )
        relatives = self._rows(
            """SELECT * FROM parentage WHERE :person IN (parent,child) AND start<=:day
               AND (public=1 OR :viewer IN (parent,child)) ORDER BY start,id""", params,
        )
        marriages = self._rows(
            """SELECT * FROM marriage WHERE :person IN (spouse_a,spouse_b) AND start<=:day
               AND (public=1 OR :viewer IN (spouse_a,spouse_b)) ORDER BY start,id""", params,
        )
        # 将来日期的结束信息属于尚未知的事实，不提前传给玩家。
        for row in memberships + relatives + marriages:
            if row["stop"] is not None and row["stop"] > day:
                row["stop"] = None
        return dict(
            memberships=memberships, relatives=relatives, marriages=marriages,
            ancestors=self.ancestors(person, day, viewer=viewer),
            legal_ancestors=self.ancestors(person, day, kind="兼查", viewer=viewer),
        )

    def export(self, db):
        """在已有角色表的人物库快照中写入宗谱，保留人物外键。"""
        db.executescript(SCHEMA.read_text(encoding="utf8"))
        with db:
            for table in TABLES:
                rows = list(self.db.execute(f"SELECT * FROM {table} ORDER BY id"))
                if rows:
                    db.executemany(
                        f"INSERT INTO {table} VALUES({','.join('?' for _ in rows[0])})", rows
                    )
            if db.execute("PRAGMA foreign_key_check").fetchone():
                raise ValueError("宗谱快照引用失效")
