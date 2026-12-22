"""宗正已具凭据的家事登记；法律记录与亲缘事实分开。"""

from random import Random

from .names import woman_name

ADULT = 18
GESTATION = 280
OPERATIONS = ("婚姻", "出生", "收养", "监护")


class Family:
    def __init__(self, game):
        self.game = game
        self.book = game.genealogy
        self.db = self.book.db
        self.next_day = None

    @property
    def day(self):
        return self.game.g.day

    def royal(self, actor):
        return self.db.execute(
            """SELECT 1 FROM clan_membership
               WHERE person=? AND clan_id='ZHOU' AND public=1 AND start<=?
               AND (stop IS NULL OR stop>?)""",
            (actor, self.day, self.day),
        ).fetchone() is not None

    def _alive(self, actor):
        if not isinstance(actor, str) or not self.game.people.get(actor, {}).get("alive"):
            raise ValueError("须选在册的存世人物")
        return self.game.people[actor]

    def _right(self):
        g = self.game
        if not g.people[g.emperor]["alive"] or not g.g.can(g.emperor, "裁定国政", "全国"):
            raise ValueError("须由有权的天子批核宗正案卷")

    def _ancestors(self, actor, close=False):
        if not close:
            return {r[0] for r in self.db.execute(
                """WITH RECURSIVE up(id) AS (
                     SELECT parent FROM parentage WHERE child=?
                     UNION SELECT p.parent FROM parentage p JOIN up ON p.child=up.id
                   ) SELECT id FROM up""", (actor,)
            )}
        return {r[0] for r in self.db.execute(
            """WITH RECURSIVE up(id,depth) AS (
                 SELECT parent,1 FROM parentage WHERE child=?
                 UNION SELECT p.parent,up.depth+1 FROM parentage p JOIN up ON p.child=up.id WHERE up.depth<3
               ) SELECT DISTINCT id FROM up""", (actor,)
        )}

    def _marriage(self, actor):
        return self.db.execute(
            """SELECT * FROM marriage WHERE ? IN (spouse_a,spouse_b) AND start<=?
               AND (stop IS NULL OR stop>?) AND legal_status='在册'
               ORDER BY start DESC,id LIMIT 1""", (actor, self.day, self.day)
        ).fetchone()

    def _guardian(self, ward):
        return self.db.execute("SELECT * FROM guardian WHERE ward=? AND stop IS NULL", (ward,)).fetchone()

    def _check(self, op, actor, other, marriage=None, skip=None):
        p, q = self._alive(actor), self._alive(other)
        if actor == other:
            raise ValueError("须有两位不同当事人")
        if not (self.royal(actor) or (op in ("婚姻", "出生") and self.royal(other))):
            raise ValueError("此登记仅处理周氏宗籍相关案卷")
        if op == "婚姻":
            if min(p["age"], q["age"]) < ADULT or p["sex"] == q["sex"]:
                raise ValueError("本期婚配须为一男一女且均已成年")
            if self._marriage(actor) or self._marriage(other):
                raise ValueError("一方已有有效婚姻")
            if other in self._ancestors(actor) or actor in self._ancestors(other) or (
                self._ancestors(actor, True) & self._ancestors(other, True)
            ):
                raise ValueError("不得在直系或三代同祖范围内婚配（含收养）")
            if self.db.execute(
                """SELECT 1 FROM family_event WHERE kind='婚姻' AND status='待结算'
                   AND id<>? AND (actor IN (?,?) OR other IN (?,?))""",
                (skip or "", actor, other, actor, other),
            ).fetchone():
                raise ValueError("一方已有待结算婚案")
        elif op == "出生":
            registered = self._marriage(actor)
            if (not registered or registered["id"] != marriage or
                {actor, other} != {registered["spouse_a"], registered["spouse_b"]}):
                raise ValueError("出生登记须有持续有效的已登记婚姻")
            mother = p if p["sex"] == "女" else q
            if skip is None and not ADULT <= mother["age"] <= 45:
                raise ValueError("母亲不符合本期模拟的登记年龄")
            if self.db.execute(
                "SELECT 1 FROM family_event WHERE marriage_id=? AND status='待结算' AND id<>?",
                (marriage, skip or ""),
            ).fetchone():
                raise ValueError("这桩婚姻已有待产记录")
            if self.db.execute(
                "SELECT 1 FROM family_event WHERE marriage_id=? AND status='已登记' AND settled>?",
                (marriage, self.day - 180),
            ).fetchone():
                raise ValueError("同一家庭产后至少间隔一百八十日才受理新案")
        else:
            if p["age"] >= ADULT or q["age"] < ADULT:
                raise ValueError("须为未成年宗室及一位成年承办人")
            if op == "收养":
                if q["age"] < 25 or q["age"] - p["age"] < 18:
                    raise ValueError("养亲须满二十五岁且年长至少十八岁")
                if self.db.execute(
                    "SELECT 1 FROM parentage WHERE child=? AND (kind='收养' OR parent=?)",
                    (actor, other),
                ).fetchone() or actor in self._ancestors(other):
                    raise ValueError("已有养亲、重复亲子或形成谱系循环")
            elif self._guardian(actor):
                raise ValueError("已登记有效监护人")
            if self.db.execute(
                """SELECT 1 FROM family_event WHERE kind IN ('收养','监护')
                   AND actor=? AND status='待结算' AND id<>?""",
                (actor, skip or ""),
            ).fetchone():
                raise ValueError("此人另有待结算收养或监护案")

    def command(self, req):
        self._right()
        op, actor, other, proof = (
            req.get("op"), req.get("actor"), req.get("other"), req.get("evidence")
        )
        if op not in OPERATIONS:
            raise ValueError("未知家事登记")
        if req.get("attested") is not True or not isinstance(proof, str):
            raise ValueError("须核验当事人呈请、法定监护人同意或有效裁定")
        proof = proof.strip()
        if not (3 <= len(proof) <= 80 and proof.isprintable()):
            raise ValueError("请输入三至八十字的案牍编号或凭据")
        self._alive(actor)
        marriage = None
        if op == "出生":
            row = self._marriage(actor)
            if not row:
                raise ValueError("须先登记有效婚姻")
            marriage = row["id"]
            other = row["spouse_b"] if row["spouse_a"] == actor else row["spouse_a"]
        self._check(op, actor, other, marriage)
        due = self.day + (GESTATION if op == "出生" else 1)
        key = f"F{len(self.game.actions)+1:08d}"
        with self.db:
            self.db.execute(
                """INSERT INTO family_event(id,kind,actor,other,filed,due,evidence,marriage_id,status)
                   VALUES(?,?,?,?,?,?,?,?,'待结算')""",
                (key, op, actor, other, self.day, due, proof, marriage),
            )
        self._wake(due)
        self.game.log(f"宗正受理{op}案 {key}，第 {due} 日结算。")

    def _wake(self, day):
        self.next_day = day if self.next_day is None else min(self.next_day, day)

    def _finish_guard(self, ward, reason):
        self.db.execute(
            "UPDATE guardian SET stop=?,reason=? WHERE ward=? AND stop IS NULL",
            (self.day, reason, ward),
        )

    def _settle(self, row):
        key, op, actor, other = (row[k] for k in ("id", "kind", "actor", "other"))
        source = f"宗正/{key} · {row['evidence']}"
        self._check(op, actor, other, row["marriage_id"], skip=key)
        child = None
        if op == "婚姻":
            self.book.marry(key, actor, other, source=source, start=self.day, status="在册")
            self.game.social.record_event("结为姻亲", actor, other, key, "宗正登记",
                                          witnesses=(self.game.emperor,))
        elif op == "出生":
            p, q = self.game.people[actor], self.game.people[other]
            father, mother = (p, q) if p["sex"] == "男" else (q, p)
            rng = Random(f"{self.game.seed}/{key}/birth")
            child = "N" + key[1:]
            name = father["name"][0] + rng.choice("宜允清定宁嘉谦瑞明") + rng.choice("宁之和安礼远瑜信平")
            sex = rng.choice(("男", "女"))
            if self.game.names_version == 2:
                occupied = {v["name"] for v in self.game.people.values()}
                if sex == "女":
                    name = woman_name(father["name"][0], self.game.seed, child, occupied | {name})
                elif name in occupied:
                    spare = [father["name"][0] + a + b for a in "宜允清定宁嘉谦瑞明"
                             for b in "宁之和安礼远瑜信平"
                             if father["name"][0] + a + b not in occupied]
                    if spare:
                        name = rng.choice(spare)
                    else:
                        spare = [father["name"][0] + t + a + b
                                 for t in "季仲伯叔" for a in "宜允清定宁嘉谦瑞明"
                                 for b in "宁之和安礼远瑜信平"
                                 if father["name"][0] + t + a + b not in occupied]
                        if not spare:
                            raise ValueError("此姓可用男名已尽")
                        name = rng.choice(spare)
            self.game.spawn_child(child, name, sex, father["home"])
            self.book.register(child)
            for i in (actor, other):
                self.book.parent(f"{key}/{i}", i, child, source=source, start=self.day,
                                 kind="血缘", status="在册")
            self.book.member(f"{key}/宗籍", child, "ZHOU", source=source, start=self.day, status="宗室")
        elif op == "收养":
            self.book.parent(key, other, actor, source=source, start=self.day, kind="收养", status="在册")
            self._finish_guard(actor, "养亲承接监护")
        else:
            expires = self.game.characters.rows[actor]["birth"] + ADULT * 365
            if expires <= self.day:
                raise ValueError("已满十八岁，无须另立监护")
            self.db.execute("INSERT INTO guardian VALUES(?,?,?,?,?,NULL,?,NULL)",
                            (key, actor, other, self.day, expires, source))
        return child

    def tick(self):
        if self.next_day is None or self.day < self.next_day:
            return
        due = self.db.execute(
            "SELECT * FROM family_event WHERE status='待结算' AND due<=? ORDER BY due,id",
            (self.day,),
        ).fetchall()
        with self.db:
            self.db.execute(
                "UPDATE guardian SET stop=?,reason='成年' WHERE stop IS NULL AND expires<=?",
                (self.day, self.day),
            )
        for row in due:
            try:
                child = self._settle(row)
                status, result = "已登记", "登记完成"
            except ValueError as exc:
                child, status, result = None, "退回", str(exc)
            with self.db:
                self.db.execute(
                    "UPDATE family_event SET status=?,result=?,child=?,settled=? WHERE id=?",
                    (status, result, child, self.day, row["id"]),
                )
            self.game.log(f"宗正 · {row['kind']}案 {row['id']} · {status}。")
        self.next_day = self.db.execute(
            """SELECT min(due) FROM (
                SELECT min(due) due FROM family_event WHERE status='待结算'
                UNION ALL SELECT min(expires) FROM guardian WHERE stop IS NULL
            )"""
        ).fetchone()[0]

    def death(self, actor):
        with self.db:
            self.db.execute(
                """UPDATE marriage SET stop=max(?,start+1),legal_status='丧偶'
                   WHERE ? IN (spouse_a,spouse_b) AND stop IS NULL AND legal_status='在册'""",
                (self.day, actor),
            )
            self.db.execute(
                """UPDATE guardian SET stop=?,reason='当事人身故'
                   WHERE ? IN (ward,guardian) AND stop IS NULL""",
                (self.day, actor),
            )

    def visible(self, actor):
        guardians = self.book._rows(
            "SELECT * FROM guardian WHERE ? IN (ward,guardian) ORDER BY start DESC,id DESC", (actor,)
        )
        for row in guardians:
            row["active"] = row["stop"] is None
        events = self.book._rows(
            "SELECT * FROM family_event WHERE ? IN (actor,other,child) ORDER BY filed DESC,id DESC LIMIT 30",
            (actor,),
        )
        return dict(guardians=guardians, events=events, jurisdiction=self.royal(actor))
