"""稀疏社会关系、消息投递与承诺账。每局独立，不修改模板。"""

import json
import sqlite3
from contextlib import closing
from random import Random

from .character_data import FILE
from .social_data import AXES, OBJECTS, schema

C = "P0001"
K = "P0023"
CHANNELS = {
    "问政": (0, 1, "识人"),
    "查阅履历": (0, 1, "组织"),
    "派遣御史": (300, 8, "监察"),
    "查账": (200, 5, "会计"),
    "私人打听": (50, 3, "协调"),
    "安插耳目": (600, 10, "情报"),
    "交叉验证": (100, 2, "思辨"),
}
CHOICES = [
    "公开抗命",
    "暗中抵制",
    "请求复核",
    "拖延执行",
    "上疏争辩",
    "消极执行",
    "正常执行",
    "积极执行",
]


def limit(x, low=0):
    return max(low, min(100, round(x)))


class Society:
    def __init__(self, game, db=None):
        self.game = game
        self.people = game.people
        self.rows = game.characters.rows
        self.db = db or sqlite3.connect(":memory:")
        if db is None:
            schema(self.db)
            with closing(sqlite3.connect(FILE.as_uri() + "?mode=ro", uri=True)) as template:
                for table in (
                    "event_effect",
                    "event_rule",
                    "disposition_rule",
                    "relation_axis",
                    "inverse_role",
                    "identity_type",
                    "allegiance_type",
                ):
                    self.sql("DELETE FROM " + table)
                    for row in template.execute("SELECT * FROM " + table):
                        self.sql(
                            "INSERT INTO " + table + " VALUES(" + ",".join("?" * len(row)) + ")", *row
                        )
        self.db.execute("pragma foreign_keys=on")
        self.low = dict(self.sql("select name,minimum from relation_axis"))
        self.trait = dict(self.sql("select * from disposition_rule"))
        self.reverse = dict(self.sql("select * from inverse_role"))
        self.half = dict(self.sql("select * from event_rule"))
        self.next_day = None
        self.changed = set()
        # 同方向、同半衰期的影响可相加后统一衰减。原始逐条记忆仍可追溯。
        self.decay_groups = {}
        self.wallet = {}
        self.royal_units = {r["unit"] for r in game.m.target("西凉铁骑")[1]}
        self.cavalry = sum(
            r["strength"] for r in game.m.target("西凉铁骑")[1] if r["duty_commander"] == "封王/西凉王"
        )
        self.opening()
        self.db.commit()

    def sql(self, statement, *args):
        return self.db.execute(statement, args)

    @property
    def day(self):
        return self.game.g.day

    def opening(self):
        last_home = {}
        for a, p in self.people.items():
            t = self.rows[a]["personality"]
            self.wallet[a] = 0
            for circle, basis in [(p["home"], "籍贯"), (p["faction"], "开局立场")]:
                self.sql("INSERT INTO network_member VALUES(?,?,?)", circle, a, basis)
            other = last_home.setdefault(p["home"], [])
            for peer in other:
                self.link(a, peer, "同乡", "籍贯/" + p["home"])
            other.append(a)
            if a == C:
                continue
            values = [p["loyal"], t["忠诚倾向"], t["公心"], t["家族观念"], 50, 0]
            base = {
                "好感": 15,
                "信任": 25,
                "敬重": 45,
                "畏惧": 35,
                "依赖": 40 if p["post"] else 10,
                "忠附": p["loyal"],
            }
            if a == K:
                values = [72, 88, 85, 98, 60, 0]
                base = dict(zip(AXES, [25, 45, 78, 18, 15, 35, 55, 22, 12, 72, 68, 45], strict=True))
            self.sql("INSERT OR REPLACE INTO directed_edge VALUES(?,?,?)", a, C, json.dumps(base))
            for obj, n in zip(OBJECTS, values, strict=True):
                target = {
                    "君主": C,
                    "集团": p["faction"],
                    "皇室": "周氏",
                    "国家": "中华帝国",
                    "家族": a,
                }.get(obj, "")
                self.sql("INSERT INTO allegiance VALUES(?,?,?,?)", a, obj, target, n)
            p["loyal"] = values[0]
            if p["kind"] == "宗室":
                self.link(C, a, "宗亲", "周氏宗籍")
        for seat, post in self.game.posts.items():
            if post["actor"]:
                self.assign(seat, post["actor"])

    def register_birth(self, actor):
        p = self.people[actor]
        t = self.rows[actor]["personality"]
        self.wallet[actor] = 0
        self.sql("INSERT INTO directed_edge VALUES(?,?,?)", actor, C, json.dumps({"忠附": p["loyal"]}))
        for obj, target, value in zip(OBJECTS,
            (C, p["faction"], "周氏", "中华帝国", actor, ""),
            (p["loyal"], t["忠诚倾向"], t["公心"], t["家族观念"], 50, 0), strict=True):
            self.sql("INSERT INTO allegiance VALUES(?,?,?,?)", actor, obj, target, value)
        self.link(C, actor, "宗亲", "宗正登记/" + actor)
        self.db.commit()

    def assign(self, seat, a):
        if a == C:
            return
        area = self.game.posts[seat]["area"]
        province = self.game.provinces.get(area)
        head = self.game.posts[province["seat"]]["actor"] if province else C
        if province and province["seat"] == seat:
            head = C
            for key in province["team"]:
                sub = self.game.posts[key]["actor"]
                if sub:
                    self.link(a, sub, "上官", "差遣/" + key)
        if head:
            self.link(head, a, "上官", "差遣/" + seat)
        prince = self.game.prince
        if area in self.royal_units and prince and self.people[prince]["alive"]:
            self.link(prince, a, "主将", "军籍/" + seat)
        if province:
            for key in province["team"]:
                other = self.game.posts[key]["actor"]
                if other and other != a and seat != province["seat"]:
                    self.link(a, other, "同僚", "共事/" + area)

    def link(self, a, b, role, source, public=True):
        if not source or a == b or a not in self.people or b not in self.people:
            raise ValueError("关系缺少当事人或凭据")
        rev = self.reverse[role]
        for x, y, name in ((a, b, role), (b, a, rev)):
            self.sql(
                "INSERT INTO social_role VALUES(?,?,?,?,?,NULL,?) ON CONFLICT(actor,target,role,source) DO UPDATE SET stop=NULL,start=excluded.start WHERE stop IS NOT NULL",
                x,
                y,
                name,
                source,
                self.day,
                int(public),
            )
            self.sql("INSERT OR IGNORE INTO directed_edge VALUES(?,?,'{}')", x, y)
            self.cache(x, y)

    def cache(self, x, y):
        roles = [
            r[0]
            for r in self.sql(
                "select distinct role from social_role where actor=? and target=? and stop is null and public=1",
                x,
                y,
            )
        ]
        self.sql("INSERT OR REPLACE INTO network_cache VALUES(?,?,?)", x, y, "、".join(roles))

    def retire(self, a, b, seat):
        for x, y, source in list(
            self.sql(
                "select actor,target,source from social_role where (actor=? or target=?) and (source like '差遣/%' or source like '军籍/%' or source like '共事/%') and stop is null",
                a,
                a,
            )
        ):
            self.sql(
                "update social_role set stop=? where actor=? and target=? and source=?",
                self.day,
                x,
                y,
                source,
            )
            self.cache(x, y)
            if y == a and not source.startswith("共事/"):
                role = (
                    ("故将" if x == self.game.prince else "旧部")
                    if source.startswith("军籍/")
                    else ("旧主" if source == "差遣/" + seat else "故吏")
                )
                self.link(x, y, role, f"履历/{source}/{self.day}")
        if b:
            self.link(a, b, "前任", f"交接/{seat}/{self.day}")

    def delay(self, a):
        loc = self.rows[a]["location"]
        if loc == "直隶":
            return 0
        if loc == "凉州" or loc in self.royal_units:
            return 8
        return 10 if loc.startswith("军/") else 3 + list(self.game.provinces).index(loc) % 5

    def wake(self, day):
        self.next_day = day if self.next_day is None else min(self.next_day, day)

    def send(self, event, author, to, path, claim, confidence, evidence, delay):
        rid = self.sql(
            "INSERT INTO report VALUES(NULL,?,?,?,?,?,?)",
            event,
            author,
            path,
            claim,
            confidence,
            evidence,
        ).lastrowid
        at = self.day + delay
        self.sql("INSERT INTO dispatch VALUES(?,?,?,0)", rid, to, at)
        if delay:
            self.wake(at)
        else:
            self.receive(rid, to)
        return rid

    def record_event(
        self, event, actor, target, source_id, detail="", value=0, witnesses=(), delay=None
    ):
        if (
            not source_id
            or actor == target
            or actor not in self.people
            or target not in self.people
            or event not in self.half
        ):
            raise ValueError("事件来源或人物无效")
        if (
            any(w not in self.people for w in witnesses)
            or type(value) is not int
            or value < 0
            or (delay is not None and (type(delay) is not int or delay < 0))
        ):
            raise ValueError("事件参数无效")
        if not self.sql(
            "INSERT OR IGNORE INTO social_event VALUES(?,?,?,?,?,?,?)",
            source_id,
            self.day,
            event,
            actor,
            target,
            detail,
            value,
        ).rowcount:
            return False
        for a, part in [(actor, "发起"), (target, "当事"), *((w, "见证") for w in witnesses)]:
            self.sql("INSERT OR IGNORE INTO witness VALUES(?,?,?)", source_id, a, part)
        if event != "察觉监视":
            self.send(source_id, actor, actor, "亲历", event, 100, source_id, 0)
        self.send(
            source_id,
            actor,
            target,
            "文书",
            event,
            100,
            source_id,
            self.delay(target) if delay is None else delay,
        )
        for w in witnesses:
            if w not in (actor, target):
                self.send(source_id, actor, w, "见证", event, 100, source_id, 0)
        return True

    def receive(self, rid, a):
        if not self.sql(
            "update dispatch set delivered=1 where report=? and recipient=? and delivered=0", rid, a
        ).rowcount:
            return
        if not self.people[a]["alive"]:
            prize = self.sql(
                "select e.value from report r join social_event e on r.event=e.id where r.id=? and e.kind='赏赐财物' and e.target=?",
                rid,
                a,
            ).fetchone()
            if prize:
                self.game.funds["内库"] += prize[0]
            return
        eid, claim, confidence, actor, target, value, day, path = self.sql(
            "select r.event,r.claim,r.confidence,e.actor,e.target,e.value,e.day,r.path from report r join social_event e on r.event=e.id where r.id=?",
            rid,
        ).fetchone()
        self.sql("INSERT INTO knowledge VALUES(?,?,?)", a, rid, self.day)
        if path in CHANNELS:
            self.sql(
                "INSERT OR IGNORE INTO memory VALUES(?,?,?,?,?,?,0)", a, eid, self.day, 730, claim, "{}"
            )
            self.sql("INSERT INTO memory_history VALUES(?,?,?,?)", a, eid, self.day, "收到情报")
            self.game.log(path + "回报 · " + self.people[target]["name"] + "，见情报档案")
            return
        if self.sql("select 1 from memory where owner=? and event=?", a, eid).fetchone():
            return
        t = self.rows[a]["personality"]
        effects = {}
        half = self.half[claim]
        if a == target:
            count = self.sql(
                "select count(*) from social_event where actor=? and target=? and kind=? and day>=? and day<=? and rowid<(select rowid from social_event where id=?)",
                actor,
                a,
                claim,
                day - 29,
                day,
                eid,
            ).fetchone()[0]
            repeat = (
                [1, 0.6, 0.35, 0.2, 0.1][min(count, 4)]
                if claim in ("赏赐财物", "日常召见", "当众训斥", "授职", "许诺")
                else 1
            )
            benefit = 1
            if claim == "赏赐财物":
                benefit = max(
                    0.1, min(2, value / max(100, self.people[a]["pay"] / 12000 + self.wallet[a] / 20))
                )
                self.wallet[a] += value
            for axis, n in self.sql("select axis,delta from event_effect where kind=?", claim):
                trait = t[self.trait[axis]]
                if axis == "信任" and n > 0:
                    trait = 100 - trait
                factor = 0.5 + trait / 100
                if axis == "怨恨":
                    factor *= 1.5 - t["宽容"] / 100
                if claim in ("诛杀至亲", "保全家族", "灭族"):
                    factor *= 0.5 + t["家族观念"] / 100
                if half <= 730:
                    factor *= 1.25 - t["情绪稳定"] / 200
                effects[axis] = round(n * factor * benefit * repeat * confidence / 100, 3)
            if "怨恨" in effects:
                half *= 1.25 - t["宽容"] / 200
            if claim in ("违背承诺", "出卖盟友", "泄密", "毁约"):
                half *= 0.75 + t["多疑"] / 200
            if "感恩" in effects or "怨恨" in effects:
                half *= 0.5 + t["感恩" if "感恩" in effects else "记仇"] / 100
            if claim in ("并肩作战", "结为姻亲", "合伙经商", "结义", "收徒"):
                self.link(
                    actor,
                    a,
                    {
                        "并肩作战": "袍泽",
                        "结为姻亲": "姻亲",
                        "合伙经商": "合伙人",
                        "结义": "结义兄弟",
                        "收徒": "授业恩师",
                    }[claim],
                    eid,
                )
            if claim in ("举荐入仕", "救命之恩", "战场相救", "拜师"):
                role = {"举荐入仕": "举主", "拜师": "授业恩师"}.get(claim, "救命恩人")
                self.link(actor, a, role, eid)
                self.sql("delete from allegiance where actor=? and object='私人恩主' and target=''", a)
                self.sql(
                    "insert or replace into allegiance values(?,?,?,?)",
                    a,
                    "私人恩主",
                    actor,
                    limit(40 + t["感恩"] * 0.5),
                )
            self.sql("INSERT OR IGNORE INTO directed_edge VALUES(?,?,'{}')", a, actor)
        half = round(half * (0.5 + self.rows[a]["apt"]["记忆"] / 100))
        resolved = bool(
            self.sql(
                "select 1 from obligation where id=? and state not in ('待履行','逾期')", eid
            ).fetchone()
        )
        self.sql(
            "INSERT INTO memory VALUES(?,?,?,?,?,?,?)",
            a,
            eid,
            self.day,
            half,
            claim,
            json.dumps(effects),
            resolved,
        )
        self.sql("INSERT INTO memory_history VALUES(?,?,?,?)", a, eid, self.day, "获知")
        if effects:
            groups = self.decay_groups.setdefault((a, actor), {})
            previous, totals = groups.get(half, (self.day, {}))
            scale = 2 ** (-(self.day - previous) / half) if half else 1
            totals = {k: v * scale for k, v in totals.items()}
            for key, n in effects.items():
                totals[key] = totals.get(key, 0) + n
            groups[half] = self.day, totals
        if effects and actor == C:
            self.changed.add(a)
            self.refresh(a, eid)

    def get(self, a, b):
        row = self.sql("select baseline from directed_edge where actor=? and target=?", a, b).fetchone()
        result = dict.fromkeys(AXES, 0)
        if row:
            result.update(json.loads(row[0]))
        for half, (received, payload) in self.decay_groups.get((a, b), {}).items():
            scale = 2 ** (-(self.day - received) / half) if half else 1
            for key, n in payload.items():
                result[key] += scale * n
        return {k: limit(n, self.low[k]) for k, n in result.items()}

    def refresh(self, a, source):
        v = self.get(a, C)
        n = limit(
            v["忠附"]
            + 0.18 * (v["感恩"] - v["怨恨"] - (33 if a == K else 0))
            + 0.12 * (v["信任"] - (45 if a == K else 25))
        )
        delta = n - self.people[a]["loyal"]
        if delta:
            self.sql("update allegiance set value=? where actor=? and object='君主'", n, a)
            self.sql(
                "insert into allegiance_history values(?,?,?,?,?,?)",
                a,
                "君主",
                C,
                self.day,
                delta,
                source,
            )
            self.people[a]["loyal"] = n

    def tick(self):
        if self.next_day is not None and self.next_day <= self.day:
            for rid, a in list(
                self.sql(
                    "select report,recipient from dispatch where delivered=0 and arrival<=? order by arrival,report",
                    self.day,
                )
            ):
                self.receive(rid, a)
            for (key,) in list(
                self.sql("select id from obligation where state='待履行' and due<?", self.day)
            ):
                kind, a, n = self.sql(
                    "select o.kind,p.actor,o.amount from obligation o join obligation_party p on o.id=p.contract where o.id=? and role='承诺人'",
                    key,
                ).fetchone()
                if kind == "借款" and self.people[a]["alive"] and self.balance(a) >= n:
                    self.settle(key, "履行", "到期扣还")
                else:
                    self.settle(key, "逾期", "期限届满")
            self.next_day = self.sql(
                "select min(d) from (select min(arrival) d from dispatch where delivered=0 union all select min(due)+1 from obligation where state='待履行')"
            ).fetchone()[0]
        for a in sorted(self.changed):
            if not self.people[a]["alive"]:
                continue
            interval = 1 if self.delay(a) == 0 else 10 if self.people[a]["post"] else 30
            if self.day % interval == 0:
                self.refresh(a, "记忆衰减")

    def incident(self, a, kind, detail="", value=0):
        key = f"诏/{len(self.game.actions)}/{kind}/{a}/{detail}"
        return self.record_event(kind, C, a, key, detail, value)

    def pending(self, a):
        return list(
            self.sql(
                """select o.id,o.kind,o.amount,o.due,o.state,p.actor,q.actor from obligation o
         join obligation_party p on p.contract=o.id and p.role='承诺人'
         join obligation_party q on q.contract=o.id and q.role='相对人'
         where (p.actor=? or q.actor=?) and o.state in ('待履行','逾期')""",
                a,
                a,
            )
        )

    def create(self, key, kind, a, b, amount, due):
        if (
            not key
            or a not in self.people
            or b not in self.people
            or not self.people[a]["alive"]
            or not self.people[b]["alive"]
            or kind not in ("借款", "许官", "赏金")
            or a == b
            or due <= self.day
            or type(amount) is not int
            or amount < 0
        ):
            raise ValueError("约定无效")
        if self.sql("select 1 from social_event where id=?", key).fetchone():
            raise ValueError("凭据已存在")
        if any(r[1] == kind and r[5:] == (a, b) for r in self.pending(a)):
            raise ValueError("尚有同类约定")
        if kind == "借款" and (not amount or self.balance(b) < amount):
            raise ValueError("出借余额不足")
        self.sql(
            "insert into obligation values(?,?,?,?,?,'待履行',?)", key, kind, self.day, due, amount, key
        )
        for person, role in ((a, "承诺人"), (b, "相对人")):
            self.sql("insert into obligation_party values(?,?,?)", key, person, role)
        if kind == "借款":
            self.transfer(b, a, amount)
            self.link(b, a, "债权人", key, False)
        self.record_event(
            {"借款": "订立借据", "许官": "许官", "赏金": "许诺"}[kind], a, b, key, kind, amount
        )
        self.wake(due + 1)

    def balance(self, a):
        return self.game.funds["内库"] if a == C else self.wallet[a]

    def transfer(self, a, b, amount):
        if type(amount) is not int or amount <= 0 or self.balance(a) < amount:
            raise ValueError("付款余额不足")
        for person, n in ((a, -amount), (b, amount)):
            if person == C:
                self.game.funds["内库"] += n
            else:
                self.wallet[person] += n

    def settle(self, key, action, evidence):
        row = self.sql(
            """select kind,amount,state,p.actor,q.actor from obligation o
        join obligation_party p on o.id=p.contract and p.role='承诺人'
        join obligation_party q on o.id=q.contract and q.role='相对人' where o.id=?""",
            key,
        ).fetchone()
        if not row or row[2] not in ("待履行", "逾期") or not evidence:
            raise ValueError("无有效约定")
        kind, n, state, a, b = row
        x, y = a, b
        if action == "逾期" and state == "待履行":
            event = "违背承诺"
        elif action == "履行":
            if kind == "许官":
                if (
                    not self.people[b]["post"]
                    or evidence != self.people[b]["post"]
                    or not self.sql(
                        "select 1 from social_event where actor=? and target=? and kind='授职' and detail=? and day>=(select opened from obligation where id=?)",
                        a,
                        b,
                        evidence,
                        key,
                    ).fetchone()
                ):
                    raise ValueError("未实际任命")
            else:
                self.transfer(a, b, n)
            event = "偿还借款" if kind == "借款" else "兑现承诺"
        elif action == "免除" and kind == "借款":
            x, y = b, a
            event = "免除债务"
        elif action in ("协商解约", "依法处置"):
            event = action
        else:
            raise ValueError("处置无效")
        self.sql("update obligation set state=? where id=?", action, key)
        self.sql("insert into settlement values(?,?,?,?)", key, self.day, action, evidence)
        if action != "逾期":
            self.sql(
                "update social_role set stop=? where source=? and role in ('债权人','债务人')",
                self.day,
                key,
            )
            self.sql("update memory set resolved=1 where event=?", key)
            self.sql(
                "insert into memory_history select owner,event,?,? from memory where event=?",
                self.day,
                action,
                key,
            )
        self.record_event(event, x, y, key + "/" + action, evidence, n)
        if C in (a, b):
            self.game.log(f"{kind} · {action} · {self.people[b if a == C else a]['name']}")

    def evaluate(self, a, order):
        if a == C or a not in self.people:
            raise ValueError("须为臣属")
        if order not in ("政令", "调骑", "削藩"):
            raise ValueError("未知命令")
        g = self.game
        if order != "政令" and a != g.prince:
            raise ValueError("须为西凉王")
        right = {"政令": "裁定国政", "调骑": "批准调兵", "削藩": "下达节制令"}[order]
        legal = g.g.can(C, right, "全国")
        if order == "调骑":
            legal = legal and g.g.can(g.prince, "统领西凉铁骑", "凉州")
        if not legal or a in g.g.unavailable or not self.people[a]["post"]:
            return {"choice": "不可执行", "parts": {}}
        rel = self.get(a, C)
        loyalty = dict(self.sql("select object,value from allegiance where actor=?", a))
        family = loyalty["家族"]
        terms = [
            t
            for t in self.pending(a)
            if self.sql("select 1 from memory where owner=? and event=?", a, t[0]).fetchone()
        ]
        interest = (100 + rel["利益一致"]) / 2
        patrons = list(
            self.sql(
                "select target,value from allegiance where actor=? and object='私人恩主' and target<>''",
                a,
            )
        )
        for patron, n in patrons:
            interest += self.get(a, patron)["政治理想认同"] * n / 1000
        context = {}
        if a == g.prince:
            threat = limit(100 - g.provinces["凉州"]["order"] + 30)
            reliance = limit(
                100 * (g.debt[0] + g.royal_pay) / (g.funds["王府"] + g.royal_pay + g.debt[0])
            )
            alert = limit(75 + rel["怨恨"] - rel["感恩"] / 5 - 11)
            context = {
                "在册铁骑": self.cavalry,
                "边患估计": threat,
                "王府财力压力": reliance,
                "近期朝廷拨款依赖": limit(
                    100
                    * sum(
                        r[0]
                        for r in self.sql(
                            "select e.value from social_event e join memory m on e.id=m.event where e.kind='拨付军资' and m.owner=? and m.received>=?",
                            a,
                            self.day - 365,
                        )
                    )
                    / max(1, g.royal_pay)
                ),
                "铁骑欠饷": g.debt[0],
                "朝廷军事依赖": 15,
                "削藩警惕": alert,
                "世袭权维护": 100,
            }
            if order == "调骑":
                interest -= 0.5 * threat * (self.cavalry / 8000) + 0.25 * alert - 0.15 * 15
            if order == "削藩":
                interest -= family + alert
            interest += context["近期朝廷拨款依赖"] * 0.1 - min(35, g.debt[0] / 1000) - reliance * 0.1
        factors = [
            100,
            loyalty["君主"],
            (loyalty["国家"] + loyalty["皇室"]) / 2,
            limit(interest),
            50 + rel["信任"] / 2,
            (rel["畏惧"] + g.power) / 2,
            50 + rel["政治理想认同"] / 2,
            limit(65 - 25 * sum(t[4] == "逾期" for t in terms)),
        ]
        weights = {
            "政令": [20, 15, 15, 15, 10, 10, 10, 5],
            "调骑": [15, 15, 10, 30, 10, 10, 5, 5],
            "削藩": [10, 10, 5, 50, 10, 5, 5, 5],
        }[order]
        parts = dict(
            zip(
                ["合法性", "忠附", "国家皇室", "利益", "信任", "违抗风险", "政见", "承诺"],
                zip(factors, weights),
                strict=True,
            )
        )
        score = sum(v * w for v, w in parts.values()) / 100
        return {
            "choice": CHOICES[min(7, int(score // 12))],
            "score": round(score, 2),
            "parts": parts,
            "context": context,
        }

    def investigate(self, a, key, channel):
        cost, days, skill = CHANNELS[channel]
        g = self.game
        if self.balance(C) < cost:
            raise ValueError("内库不足")
        reports = list(
            self.sql(
                "select distinct r.author,r.claim,r.confidence from investigation i join report r on i.report=r.id join knowledge k on k.report=r.id where i.subject=? and k.owner=? and i.channel!='交叉验证'",
                a,
                C,
            )
        )
        reports = list(
            {r[0]: r for r in reports if r[1] in ("倾向支持", "有所保留", "恐有抵触")}.values()
        )
        if channel == "交叉验证" and len({r[0] for r in reports}) < 2:
            raise ValueError("需要两位不同来源的已到报告")
        if channel == "问政" and self.delay(a):
            raise ValueError("此人尚未入京")
        if (
            channel == "私人打听"
            and not self.sql(
                "select 1 from social_role where actor=? and target=? and stop is null", C, a
            ).fetchone()
        ):
            raise ValueError("尚无人脉")
        rights = {
            "派遣御史": ["统领监察", "指派监察"],
            "查账": ["主持财政预算", "统领监察"],
            "查阅履历": ["主持文官铨选"],
            "安插耳目": ["长安巡禁"],
        }.get(channel)
        author = C
        if rights:
            author = next(
                (
                    s["actor"]
                    for right in rights
                    for s in g.posts.values()
                    if s["actor"]
                    and s["actor"] != a
                    and right in s["rights"]
                    and g.g.can(s["actor"], right, "全国")
                ),
                None,
            )
            if not author:
                raise ValueError("缺少可独立核查的在职官员")
        if channel == "私人打听":
            author = next(
                (
                    b
                    for (b,) in self.sql(
                        "select x.target from social_role x join social_role y on x.target=y.target where x.actor=? and y.actor=? and x.stop is null and y.stop is null and x.public=1 and y.public=1 order by x.target",
                        C,
                        a,
                    )
                    if self.people[b]["alive"]
                ),
                None,
            )
            if not author:
                raise ValueError("暂无共同联系人")
        aptitude = (
            self.rows[author]["apt"]["思辨"]
            if skill == "思辨"
            else g.characters.effective(author, skill)
        )
        confidence = limit(40 + 0.55 * aptitude)
        rng = Random(f"{g.seed}/{key}/{a}")
        estimate = self.people[a]["loyal"] + rng.randint(-100, 100) * (100 - confidence) / 100
        claim = "倾向支持" if estimate >= 70 else "有所保留" if estimate >= 45 else "恐有抵触"
        if channel == "交叉验证":
            votes = [r[1] for r in reports]
            claim = (
                max(votes, key=votes.count)
                if max(map(votes.count, votes)) > len(votes) / 2
                else "各方说法相左"
            )
            confidence = limit(
                sum(r[2] for r in reports) / len(reports) + (10 if len(set(votes)) == 1 else -20)
            )
        if channel == "查账":
            claim = (
                f"收赏与借贷账户余 {self.wallet[a]} 贯，未结约定 {len(self.pending(a))} 件，往来方 "
                + (
                    "、".join(self.people[t[5] if t[6] == a else t[6]]["name"] for t in self.pending(a))
                    or "无"
                )
            )
        if channel == "查阅履历":
            claim = self.people[a]["career"][-1]
        if channel in ("查阅履历", "查账"):
            confidence = 100
        if channel in ("安插耳目", "派遣御史") and rng.randrange(100) < confidence:
            hidden = self.sql(
                "select target,role from social_role where actor=? and public=0 and stop is null and target<>? order by start desc limit 1",
                a,
                C,
            ).fetchone()
            if hidden:
                claim += f" · 据报为{self.people[hidden[0]]['name']}的{hidden[1]}，待核实"
        g.funds["内库"] -= cost
        self.sql(
            "insert into social_event values(?,?,?,?,?,?,?)",
            key,
            self.day,
            channel,
            C,
            a,
            channel,
            cost,
        )
        rid = self.send(key, author, C, channel, claim, confidence, key, days + 2 * self.delay(a))
        self.sql("insert into investigation values(?,?,?,?,?,?)", key, a, channel, self.day, cost, rid)
        if channel == "安插耳目" and rng.randrange(100) > confidence:
            self.record_event("察觉监视", C, a, key + "/暴露", delay=days + self.delay(a))

    def command(self, req):
        a = req["actor"]
        op = req["op"]
        g = self.game
        key = f"御令/{len(g.actions)}"
        if (
            a == C
            or not g.g.can(C, "裁定国政", "全国")
            or (not self.people[a]["alive"] and op not in ("免除", "履行", "查阅履历", "查账"))
        ):
            raise ValueError("无有效对象或职权")
        if op in CHANNELS:
            self.investigate(a, key, op)
        elif op in ("赏赐财物", "当众训斥", "日常召见"):
            if op == "日常召见" and (self.delay(a) or a in g.g.unavailable):
                raise ValueError("此人无法入见")
            n = req.get("amount", 0) if op == "赏赐财物" else 0
            if op == "赏赐财物" and (type(n) is not int or not 1 <= n <= self.balance(C)):
                raise ValueError("赏金或内库余额不足")
            g.funds["内库"] -= n
            self.record_event(op, C, a, key, value=n)
        elif op in ("许官", "赏金", "借款"):
            if op == "许官" and (self.people[a]["post"] or self.people[a]["kind"] not in ("文", "武")):
                raise ValueError("只能向文武候补许官")
            n = req.get("amount") if op != "许官" else 0
            if op != "许官" and (type(n) is not int or not 1 <= n <= 100000000):
                raise ValueError("金额无效")
            self.create(key, op, *((a, C) if op == "借款" else (C, a)), n, self.day + 30)
        elif op in ("履行", "免除"):
            item = next((r for r in self.pending(a) if C in r[5:] and r[0] == req["contract"]), None)
            if not item or (op == "免除" and item[6] != C) or item[1] == "许官":
                raise ValueError("须由相应当事人履行")
            if item[1] == "借款" and op == "履行":
                raise ValueError("借款到期自动清偿，可免除")
            self.settle(item[0], op, key)
        else:
            raise ValueError("未知谕令")
        g.log(
            f"{op} · {self.people[a]['name']}"
            + (f" · 预计 {CHANNELS[op][1] + 2 * self.delay(a)} 日后回报" if op in CHANNELS else "")
        )

    def reports(self, viewer, subject=None):
        return list(
            self.sql(
                """select i.subject,r.author,r.path,i.day,k.received,r.confidence,r.claim,r.evidence from knowledge k
        join report r on k.report=r.id join investigation i on i.report=r.id where k.owner=? and (? is null or i.subject=?) order by k.received desc,r.id desc""",
                viewer,
                subject,
                subject,
            )
        )

    def visible(self, viewer, a):
        known = list(
            self.sql(
                """select s.target,s.role,s.source,s.start,s.stop from social_role s
          where s.actor=? and (s.public=1 or s.actor=? or s.target=?) order by s.start desc""",
                a,
                viewer,
                viewer,
            )
        )
        history = list(
            self.sql(
                """select e.day,k.received,e.actor,e.target,r.claim,e.detail,e.value,r.evidence from knowledge k
         join report r on k.report=r.id join social_event e on e.id=r.event
         where k.owner=? and (e.actor=? or e.target=?) and r.path in ('亲历','见证','文书') order by k.received desc,r.id desc""",
                viewer,
                a,
                a,
            )
        )
        return {
            "roles": known,
            "events": history,
            "reports": self.reports(viewer, a),
            "terms": [row for row in self.pending(viewer) if a in row[5:]],
            "channels": CHANNELS,
        }

    def query(self, a, b):
        result = []
        for eid, day, received, half, claim, effects, resolved in self.sql(
            """select m.event,e.day,m.received,m.half_life,m.impression,m.effects,m.resolved from memory m join social_event e on m.event=e.id where m.owner=? and (e.actor=? or e.target=?) order by m.received desc""",
            a,
            b,
            b,
        ):
            strength = 2 ** (-(self.day - received) / half) if half else 1
            result.append(
                {
                    "source": eid,
                    "day": day,
                    "received": received,
                    "claim": claim,
                    "half": half,
                    "strength": round(strength, 5),
                    "resolved": bool(resolved),
                    "effects": json.loads(effects),
                }
            )
        return result

    def debug(self, a):
        return {
            "axes": self.get(a, C) if a != C else {},
            "loyalties": list(self.sql("select object,target,value from allegiance where actor=?", a)),
            "orders": {
                order: self.evaluate(a, order)
                for order in (["政令", "调骑", "削藩"] if a == self.game.prince else ["政令"])
            }
            if a != C
            else {},
            "memories": self.query(a, C),
        }

    def export(self, db):
        """把当前关系网与消息明细写到空库或已导出的人物快照中。"""
        schema(db)
        tables = [
            row[0]
            for row in self.sql("select name from sqlite_master where type='table' order by rowid")
        ]
        rules = {
            "event_effect",
            "event_rule",
            "disposition_rule",
            "relation_axis",
            "inverse_role",
            "identity_type",
            "allegiance_type",
        }
        with db:
            for table in tables:
                if table in rules:
                    continue
                rows = self.sql("select * from " + table)
                db.executemany(
                    "insert into " + table + " values(" + ",".join("?" * len(rows.description)) + ")",
                    rows,
                )
