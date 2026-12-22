"""皇帝视角 Alpha。由三套开局库生成单局州级状态，日期共用 Government.day。"""

from random import Random

from .authority import Government, KING as KING_OFFICE
from .characters import Characters
from .demo import snapshot
from .economy import Economy
from .endowment import SHI
from .family import Family
from .family_assets import FamilyAssets
from .estates import Estates
from .genealogy import Genealogy
from .military import Military
from .names import woman_name
from .social import Society

KING = "P0023"
EMPEROR = "P0001"
FINANCE = "户部/户部尚书"
MONTHS = ["正", "二", "三", "四", "五", "六", "七", "八", "九", "十", "十一", "十二"]
RULERS = [
    "裴行简",
    "杜怀远",
    "陆秉文",
    "沈明远",
    "周定边",
    "崔景衡",
    "田知礼",
    "萧正则",
    "石守谦",
    "韩靖",
    "屈承安",
    "顾清和",
    "严维岳",
]


def period(day):
    return day // 365 * 12 + (day % 365) * 12 // 365


def first(month):
    return (month * 365 + 11) // 12


def date(day):
    m = period(day)
    return f"景和{day // 365 + 1}年{MONTHS[m % 12]}月{day - first(m) + 1}日"


def clamp(n):
    return min(100, max(0, n))


def part(total, month):
    return total * (month + 1) // 12 - total * month // 12


class Reign:
    def __init__(self, seed=617, *, legacy=False, names_version=2):
        if type(seed) is not int or not 0 <= seed <= 99999999:
            raise ValueError("种子须为零至八位正整数")
        if type(names_version) is not int or names_version not in (1, 2):
            raise ValueError("姓名规则版本无效")
        self.names_version = names_version
        self.seed = seed
        self.rng = Random(seed)
        self.emperor = EMPEROR
        self.characters = None
        self.month_hours = 0
        self.migration = 0
        self.social = None
        self.genealogy = None
        self.family = None
        self.assets = None
        self.asset_replay_until = 0
        self.estates = None
        self.social_start = 0
        self.aliases = {}
        self.e = Economy(Military(Government(crown_actor=EMPEROR, king_actor=KING)))
        self.g = self.e.gov
        self.m = self.e.m
        self.actions = []
        self.people = {}
        self.posts = {}
        self.events = []
        self.books = []
        self.pending = []
        self.decisions = 0
        self.power = 78
        self.arrears = 0
        self.debt = [0, 0, 0]
        self.sales = 0
        self.transfers = 0
        self.policy = "常赋"
        self.grades = {r[0]: r[1] for r in self.g.db.execute("SELECT * FROM grade")}
        self.provinces = {r["province"]: r for r in snapshot()["states"]}
        self.budget = [dict(r) for r in self.e.db.execute("SELECT * FROM budget")]
        self.army = self.m.needs()
        self.funds = {k: self.e.balance(k) // 1000 for k in ("国库", "军需", "内库", "王府")}
        self.funds["地方"] = (
            self.e.db.execute(
                "SELECT sum(qty) FROM opening WHERE account LIKE '郡库/%' AND asset='文'"
            ).fetchone()[0]
            // 1000
        )
        self.share = self.e.split("武威郡", "田赋", 100)["王府"]
        # 铁骑在全国军费中只列一次，按兵额比例扣除军官名额。
        self.royal_pay = (
            sum(
                self.m.salary(b["banner"], b["arm"], special=b["special"]) * b["strength"]
                for b in self.m.target("西凉铁骑")[1]
            )
            * (self.army["regular"] - self.army["officers"])
            // (self.army["regular"] * 1000)
        )
        self.troops = [
            dict(r)
            for r in self.m.db.execute("""SELECT u.id,u.name,u.branch,u.commander,u.mission,
              sum(r.strength) strength FROM unit u JOIN roster r ON u.id=r.unit
              WHERE u.branch!='郡兵' GROUP BY u.id ORDER BY u.rowid""")
        ]
        for name, p in self.provinces.items():
            p.update(
                mood=62 if p["net_kg"] < 0 else 73,
                order=76,
                works=0,
                tax_grain=self.e.db.execute(
                    """SELECT sum(grain_g) FROM assessment JOIN district ON area=id WHERE province=? AND tax='田赋'""",
                    (name,),
                ).fetchone()[0]
                // SHI,
                tax=self.e.db.execute(
                    """SELECT sum(wen) FROM assessment JOIN district ON area=id
                     WHERE province=? AND tax='田赋'""",
                    (name,),
                ).fetchone()[0]
                // 1000,
            )
        self._court()
        self.initial_pay = self._salary()
        self.log("景和改元，天子临御长安。十三州上计，西凉王遣使入朝。")
        for index in range(3):
            self._memorial(index)
        self.g.db.commit()
        if not legacy:
            self.upgrade()
            self.start_society()

    def start_society(self):
        if self.names_version == 2:
            self._name_women()
        self.social_start = len(self.actions)
        self.social = Society(self)
        self.genealogy = Genealogy(self.people, royal=True)
        self.family = Family(self)
        self.assets = FamilyAssets(self)
        self.estates = Estates(self)

    @property
    def prince(self):
        return self.posts[self.provinces["凉州"]["seat"]]["actor"]

    def royal_predecessor(self):
        if self.prince is not None:
            return None
        row = self.g.db.execute(
            "SELECT actor FROM tenure WHERE office=? AND stop<=? ORDER BY id DESC LIMIT 1",
            (KING_OFFICE,self.g.day),
        ).fetchone()
        return row[0] if row else None

    def succeed_king(self, predecessor, heir):
        if (self.royal_predecessor() != predecessor or self.people[predecessor]["alive"]
            or not self.people[heir]["alive"] or self.people[heir]["post"]):
            raise ValueError("爵位未空缺、前任不符或承袭人另有现任差遣")
        seat = self.provinces["凉州"]["seat"]
        self.characters.flush(heir)
        self.characters.settle_practice(heir)
        tenure = self.g.inherit(predecessor, heir)
        self.posts[seat].update(actor=heir, tenure=tenure)
        self.people[heir]["post"] = seat
        self.people[heir]["career"].append(date(self.g.day) + "　承袭西凉王")
        self._pay(heir)
        self.characters.assign(heir)
        self.social.assign(seat, heir)
        for key, post in self.posts.items():
            if post["actor"] and post["area"] in self.social.royal_units:
                self.social.link(heir, post["actor"], "主将", "军籍/" + key)
        self.log(self.people[heir]["name"] + "承袭西凉王；兵籍未增，朝廷节制令照旧。")

    def _name_women(self):
        occupied = {p["name"] for p in self.people.values()}
        for actor,p in sorted(self.people.items()):
            if p["sex"] != "女":
                continue
            old = p["name"]
            name = woman_name(old[0], self.seed, actor, occupied)
            occupied.add(name)
            p["name"] = name
            self.aliases.pop(old, None)
            self.aliases[name] = actor

    def upgrade(self):
        self.migration = len(self.actions)
        self.characters = Characters(self)

    def vacate(self, actor, cause):
        p = self.people[actor]
        if self.social:
            if p["post"]:
                self.social.retire(actor, None, p["post"])
            if actor != EMPEROR:
                self.social.record_event(
                    "身故", actor, EMPEROR, f"讣告/{actor}", cause, delay=self.social.delay(actor)
                )
        if self.family:
            self.family.death(actor)
        if self.assets:
            self.assets.death(actor)
        if p["post"]:
            post = self.posts[p["post"]]
            self.characters.duty_hours.pop(p["post"], None)
            self.g.db.execute(
                "UPDATE tenure SET stop=? WHERE actor=? AND stop IS NULL", (self.g.day, actor)
            )
            self.g.db.commit()
            post.update(actor=None, tenure=None)
            p["post"] = None
        p.update(pay=0, rice=0)
        p["career"].append(date(self.g.day) + "　身故 · " + cause)
        if actor == EMPEROR:
            self.log("天子驾崩，本局结束。可读取存档或另开新局。")

    def close(self):
        if self.genealogy:
            self.genealogy.close()
        if self.social:
            self.social.db.close()
        for db in (self.e.db, self.m.db, self.g.db):
            db.close()

    def log(self, text):
        self.events.insert(0, {"date": date(self.g.day), "text": text})

    def _person(self, actor, name, kind, grade, home=None):
        r = self.rng
        if actor not in (KING, EMPEROR):
            self.g.register(actor, grade=grade)
        stats = [r.randint(38, 95) for _ in range(5)]
        if kind == "武":
            stats[2] = r.randint(68, 97)
        p = {
            "id": actor,
            "name": name,
            "kind": kind,
            "grade": grade,
            "home": home or r.choice(list(self.provinces)),
            "age": r.randint(28, 58),
            "admin": stats[0],
            "finance": stats[1],
            "war": stats[2],
            "virtue": stats[3],
            "ambition": stats[4],
            "loyal": r.randint(55, 94),
            "favor": 45,
            "post": None,
            "faction": r.choice(["清议派", "经世派", "勋贵派", "中立"]),
            "trait": r.choice(["慎重", "刚直", "果决", "好名", "务实", "圆融"]),
            "origin": {
                "文": "进士出身",
                "武": "行伍出身",
                "宗室": "周氏宗亲",
                "商贾": "商户",
                "世家": "士族",
            }[kind],
            "career": [],
            "pay": 0,
            "rice": 0,
        }
        if actor in self.people:
            raise ValueError("人物编号冲突")
        self.aliases[{EMPEROR: "天子", KING: "初代西凉王"}.get(actor, name)] = actor
        self.people[actor] = p
        return p

    def spawn_child(self, actor, name, sex, home):
        if actor in self.people:
            raise ValueError("新生人物编号冲突")
        self.g.register(actor)
        p = self.people[actor] = dict(id=actor, name=name, kind="宗室", grade=None,
            home=home, age=0, admin=0, finance=0, war=0, virtue=50, ambition=50,
            loyal=65, favor=0, post=None, faction="宗室", trait="慎重", origin="宗室出身",
            career=[date(self.g.day) + "　出生 · 宗正登记"], pay=0, rice=0)
        self.characters.spawn(actor, p, born=(self.g.day, sex))
        self.social.register_birth(actor)

    def _court(self):
        rng = self.rng
        used = set(RULERS + ["周承钧", "谢怀瑾"])

        def newname(kind):
            while True:
                surname = (
                    "周"
                    if kind == "宗室"
                    else rng.choice("谢王李赵卢许程蒋柳杜林苏沈白叶钟夏裴郑贺顾徐高韩陆萧范陈唐")
                )
                name = (
                    surname
                    + rng.choice("玄知景守文怀彦元明弘秉仲启行伯令清")
                    + rng.choice("之宁和远正安玉礼昭敬平义德诚渊羽衡钧峻济修文")
                )
                if name not in used:
                    used.add(name)
                    return name

        def seat(office, area="全国", name=None, force=None):
            row = self.g.db.execute("SELECT * FROM office WHERE id=?", (office,)).fetchone()
            key = office if area == "全国" else area + "·" + office
            kind = "武" if row["kind"] == "武" else "文"
            rank = row["grade_no"] or 2
            name = name or newname(kind)
            actor = {"封王/西凉王": KING, "朝廷/皇帝": EMPEROR}.get(
                office, f"P{len(self.people) + 1:04d}"
            )
            lock = actor in (KING, EMPEROR)
            p = self._person(actor, name, "宗室" if lock else kind, None if actor == EMPEROR else rank)
            if lock:
                t = 1 if actor == EMPEROR else 2
                p.update(
                    faction="宗室",
                    age=34 if actor == EMPEROR else 47,
                    home="直隶" if actor == EMPEROR else "凉州",
                )
            else:
                t = self.g.appoint(EMPEROR, actor, office, area)
            label = (area.removeprefix("军/") + " · " if area != "全国" else "") + (
                office.replace("/", " · ") if force and area == "全国" else row["name"]
            )
            self.posts[key] = {
                "id": key,
                "office": office,
                "label": label,
                "area": area,
                "kind": kind,
                "grade": rank,
                "locked": lock,
                "actor": actor,
                "tenure": t,
                "rights": [
                    r[0]
                    for r in self.g.db.execute("SELECT action FROM power WHERE office=?", (office,))
                ],
                "force": force,
            }
            p.update(post=key, career=["开局　" + label])
            self._pay(actor)
            return key

        seat("朝廷/皇帝", name="周承钧")
        seat(FINANCE, name="谢怀瑾")
        self.people[self.aliases["谢怀瑾"]].update(finance=88, admin=83, virtue=77)
        for i, (name, p) in enumerate(self.provinces.items()):
            office = {"凉州": "封王/西凉王", "直隶": "京畿/直隶州牧"}.get(name, "州府/州牧")
            p["seat"] = seat(office, name, RULERS[i])
            p["team"] = [
                seat(o, name) for o in ("转运司/转运使", "州都督府/州都督", "州府/刺史", "州府/劝农使")
            ]
        for u in self.troops:
            u["seat"] = seat(
                u["commander"], "全国" if u["branch"] == "禁军" else u["id"], force=u["name"]
            )
            u["morale"] = 75
        for (
            office,
        ) in self.g.db.execute("""SELECT id FROM office WHERE scope='朝' AND kind IN ('文','武')
                   AND slots='1' AND grade_no IS NOT NULL ORDER BY grade_no,id"""):
            if office not in self.posts and office != "枢密院/知枢密院事" and len(self.posts) < 170:
                seat(office)
        for kind, count in [
            ("宗室", 18),
            ("商贾", 12),
            ("世家", 12),
            ("武", 20),
            ("文", 260 - len(self.people) - 62),
        ]:
            for _ in range(count):
                name = newname(kind)
                p = self._person(
                    f"P{len(self.people) + 1:04d}",
                    name,
                    kind,
                    rng.randint(5, 12) if kind in ("文", "武") else None,
                )
                if kind == "宗室":
                    p["faction"] = "宗室"
                p["career"] = ["开局　" + ("在京候补" if p["grade"] else p["origin"])]

    def _pay(self, actor):
        pay = self.g.compensation(actor)
        self.people[actor].update(pay=pay["total_wen"], rice=pay["rice_shi"])

    def _salary(self):
        active = [p for p in self.people.values() if p["post"]]
        return sum(p["pay"] for p in active) // 1000, sum(p["rice"] for p in active)

    def holder(self, seat):
        return self.people.get(self.posts[seat]["actor"])

    def skill(self, seat, key):
        p = self.holder(seat)
        if not p or p["id"] in self.g.unavailable:
            if self.month_hours and seat in self.characters.prior_service and key != "virtue":
                return round(self.characters.prior_service[seat] / self.month_hours)
            return 20
        if not self.characters:
            return p[key]
        actor = p["id"]
        r = self.characters.rows[actor]
        if key == "virtue" and r["duty"] != "查办贪腐":
            return r["personality"]["廉洁"]
        task = r["duty"]
        if self.month_hours:
            hours = self.characters.duty_hours[seat]
            total = (
                self.characters.prior_service[seat]
                + self.characters.evaluate(actor, task)["score"] * hours
            )
            return round(total / self.month_hours)
        return round(self.characters.suitability(actor, task))

    def staff(self, seat, actor):
        post = self.posts[seat]
        if post["locked"]:
            raise PermissionError("皇位与世袭王爵不走普通任免")
        old = self.holder(seat)
        new = self.people[actor] if actor is not None else None
        if new and (new["kind"] != post["kind"] or new["post"]):
            raise ValueError("须从同一文武序列的候补人员中选任")
        if not new and not old:
            raise ValueError("此职已空缺")
        if self.characters:
            if new and actor in self.g.unavailable:
                raise ValueError("该人物无法履职")
            for p in (old, new):
                if p:
                    self.characters.flush(p["id"])
                    self.characters.settle_practice(p["id"])
            if old and not old["alive"]:
                raise ValueError("原任已故，请刷新官缺")
        with self.g.db:
            if old:
                self.g.dismiss(EMPEROR, post["tenure"])
            t = self.g.appoint(EMPEROR, actor, post["office"], post["area"]) if new else None
        post.update(actor=actor, tenure=t)
        if old:
            if self.characters:
                self.characters.retire(seat, old["id"])
            old["post"] = None
            old["career"].append(date(self.g.day) + "　卸任" + post["label"])
            if self.social:
                self.social.retire(old["id"], actor, seat)
                self.social.incident(old["id"], "被迫卸任" if new else "无故罢官", seat)
            else:
                old["loyal"] = clamp(old["loyal"] - 8)
            self._pay(old["id"])
            if self.characters:
                self.characters.assign(old["id"])
        if new:
            new["post"] = seat
            new["career"].append(date(self.g.day) + "　授" + post["label"])
            if not self.social:
                new["loyal"] = clamp(new["loyal"] + 5)
            self._pay(actor)
            if self.characters:
                self.characters.assign(actor)
            if self.social:
                self.social.assign(seat, actor)
                self.social.incident(actor, "授职", seat)
                for key, kind, _, _, _, a, b in self.social.pending(actor):
                    if kind == "许官" and a == EMPEROR and b == actor:
                        self.social.settle(key, "履行", seat)
        self.log(
            post["label"]
            + "　"
            + (old["name"] if old else "空缺")
            + " → "
            + (new["name"] if new else "暂缺")
        )

    def promote(self, actor):
        p = self.people[actor]
        if (
            actor in self.g.unavailable
            or p["kind"] not in ("文", "武")
            or not p["post"]
            or p["grade"] <= 1
        ):
            raise ValueError("此人不可晋阶")
        if self.g.day - p.get("last", -365) < 365:
            raise ValueError("距上次晋阶未满一年")
        p["grade"] -= 1
        self.g.db.execute("UPDATE person SET grade_no=? WHERE id=?", (p["grade"], actor))
        self.g.db.commit()
        self._pay(actor)
        p["last"] = self.g.day
        if self.social:
            self.social.incident(actor, "正常晋升", self.grades[p["grade"]])
        else:
            p["loyal"] = clamp(p["loyal"] + 6)
        text = p["name"] + "晋官资至" + self.grades[p["grade"]] + "，原差遣不变。"
        p["career"].append(date(self.g.day) + "　" + text)
        self.log(text)

    def _memorial(self, index):
        i = index % 6
        name = ["凉州", "雍州", "豫州"][i] if index < 3 else self.rng.choice(list(self.provinces))
        if i == 0:
            name = "凉州"
        p = self.provinces[name]
        # 每项依次为国库支出、地方民心、治安、呈奏人忠诚、皇权、水利、拨入王府。
        cases = [
            (
                "河西军马告急",
                "西凉王奏称，马料腾贵，边骑缺饷。请拨国帑整备八千铁骑。",
                [
                    ("足额拨付", 800000, 2, 6, 8, -2, 0, 800000),
                    ("拨半，令王府自筹", 400000, 0, 3, 2, 0, 0, 400000),
                    ("驳回所请", 0, -2, -5, -8, 2, 0, 0),
                ],
            ),
            (
                "青黄不接",
                "州中粮商惜售，贫户无力籴粮。请发钱赈济，安抚流民。",
                [
                    ("拨资赈济", 300000, 9, 4, 3, 1, 0, 0),
                    ("小额抚恤", 80000, 3, 1, 0, 0, 0, 0),
                    ("地方自解", 0, -6, -4, -3, -1, 0, 0),
                ],
            ),
            (
                "修渠兴农",
                "水渠淤积，劝农使请疏浚旧渠。完工后可增田赋及税粮。",
                [
                    ("全线兴修", 360000, 4, 0, 4, 0, 3, 0),
                    ("修葺险段", 120000, 1, 0, 1, 0, 1, 0),
                    ("暂缓", 0, -2, 0, -1, 0, 0, 0),
                ],
            ),
            (
                "巡察吏治",
                "御史台收到匿名书信，称属官侵吞仓储。州府请旨是否派员会勘。",
                [("派御史巡按", 90000, 3, 5, -3, 3, 0, 0), ("交州府自查", 0, -1, -1, 4, -1, 0, 0)],
            ),
            (
                "乡兵请练",
                "盗匪截道，商旅不通。州都督请购置军械，加强关津巡防。",
                [("整训巡骑", 180000, 2, 8, 3, 1, 0, 0), ("征民协防", 0, -4, 3, 1, 0, 0, 0)],
            ),
            (
                "书院请立",
                "诸生借寺讲学，地方大族愿捐地兴办书院，请朝廷赐额。",
                [("官办书院", 160000, 6, 2, 1, 2, 0, 0), ("准许私办", 0, 2, 0, 3, -2, 0, 0)],
            ),
        ]
        title, body, options = cases[i]
        seat = p["team"][{2: 3, 3: 2, 4: 1}.get(i, 0)] if i in (2, 3, 4) else p["seat"]
        author = self.holder(seat)
        self.pending.append(
            {
                "id": index,
                "area": name,
                "title": title,
                "body": body,
                "author": author["id"] if author else None,
                "office": self.posts[seat]["label"],
                "options": options,
                "until": self.g.day + 60,
                "deadline": date(self.g.day + 60),
                "urgent": i in (0, 1, 4),
            }
        )
        self.log("收到奏折 · " + name + "《" + title + "》")

    def decide(self, index, choice):
        r = next((x for x in self.pending if x["id"] == index), None)
        if not r or type(choice) is not int or not 0 <= choice < len(r["options"]):
            raise ValueError("奏折或批复无效")
        text, cost, mood, order, loyal, power, works, transfer = r["options"][choice]
        if cost > self.funds["国库"]:
            raise ValueError("国库存款不足")
        self.funds["国库"] -= cost
        self.funds["王府"] += transfer
        self.decisions += cost - transfer
        p = self.provinces[r["area"]]
        p.update(
            mood=clamp(p["mood"] + mood),
            order=clamp(p["order"] + order),
            works=min(30, p["works"] + works),
        )
        self.power = clamp(self.power + power)
        if r["author"] and self.people[r["author"]].get("alive", True):
            a = self.people[r["author"]]
            if self.social:
                self.social.incident(
                    a["id"],
                    "拨付军资" if transfer else "支持奏议" if loyal >= 0 else "驳回奏议",
                    r["title"] + " · " + text,
                    transfer,
                )
            else:
                a["loyal"] = clamp(a["loyal"] + loyal)
        self.pending.remove(r)
        self.log(f"御批 · {r['area']}《{r['title']}》{text}，国库支出 {cost:,} 贯。")

    def _month(self, m):
        # 以全国合并预算为基准，地方与王府分别保有余额。只摊付官俸相对开局的差额。
        if self.characters:
            self.month_hours = 8 * (first(m + 1) - max(first(m), self.characters.start))
        fiscal = self.skill(FINANCE, "finance")
        levies = {"轻徭": -6, "常赋": 0, "加征": 6}[self.policy]
        income = rice = expense = grain = military = royal = 0
        pay, stipend = self._salary()
        expense = part(pay, m) - part(self.initial_pay[0], m)
        grain = part(stipend, m) - part(self.initial_pay[1], m)
        for line in self.budget:
            item = line["item"]
            cash = part(line["wen"] // 1000, m)
            food = part(line["grain_g"] // SHI, m)
            if line["side"] == "支出":
                if item == "军费":
                    military = cash
                else:
                    expense += cash
                grain += food
            elif item not in ("田赋", "商税"):
                income += cash
        trade = next(x["wen"] // 1000 for x in self.budget if x["item"] == "商税")
        for name, p in self.provinces.items():
            seat = p["seat"]
            admin = self.skill(seat, "admin")
            honest = self.skill(seat, "virtue")
            customs = self.skill(p["team"][0], "finance")
            farm = self.skill(p["team"][3], "admin")
            pct = (
                100
                + levies
                + (fiscal - 75) // 4
                + (admin + honest + customs - 200) // 9
                + (p["order"] - 70) // 8
            )
            field = pct + p["works"] + (farm - 65) // 6
            tax = part(p["tax"], m) * field // 100
            commerce = part(trade * p["population"] // 150000000, m) * pct // 100
            harvest = part(p["tax_grain"], m) * field // 100
            p["last"] = tax + commerce
            if name == "凉州":
                royal = p["last"] * self.share // 100
            income += p["last"]
            rice += harvest
            p["stock"] += harvest
            if (m + 1) % 3 == 0:
                p["mood"] = clamp(
                    p["mood"] + (admin + honest - 130) // 28 - levies // 3 + self.rng.randint(-2, 2)
                )
                p["order"] = clamp(
                    p["order"]
                    + (self.skill(p["team"][1], "war") + self.skill(p["team"][2], "virtue") - 130) // 30
                    + self.rng.randint(-2, 2)
                )
        total_stock = sum(p["stock"] for p in self.provinces.values())
        food_paid = min(grain, total_stock)
        remaining = food_paid
        for p in self.provinces.values():
            use = min(p["stock"], remaining * p["stock"] // total_stock if total_stock else 0)
            remaining -= use
            total_stock -= p["stock"]
            p["stock"] -= use
        f = self.funds
        f["国库"] += income - royal
        f["王府"] += royal
        cavalry = part(self.royal_pay, m)
        short = 0
        for j, (amount, accounts) in enumerate(
            [(cavalry, ["王府"]), (military - cavalry, ["军需", "国库"]), (expense, ["国库", "地方"])]
        ):
            amount += self.debt[j]
            for account in accounts:
                paid = min(f[account], amount)
                f[account] -= paid
                amount -= paid
            short += amount
            self.debt[j] = amount
        paid = expense + military + self.arrears - short
        self.arrears = short
        self.books.insert(
            0,
            {
                "month": date(first(m))[:-2],
                "income": income,
                "royal": royal,
                "expense": expense,
                "military": military,
                "paid": paid,
                "arrears": short,
                "rice": rice,
                "grain": food_paid,
                "extra": self.decisions,
                "treasury": f["国库"],
                "net": income + self.sales - paid - self.decisions,
                "sales": self.sales,
                "transfers": self.transfers,
            },
        )
        self.sales = self.transfers = 0
        self.decisions = 0
        self.log(f"月结 · 实收 {income:,} 贯，实付 {paid:,} 贯，欠付 {short:,} 贯。")
        if short or food_paid < grain:
            self.power = clamp(self.power - 2)
            for p in self.provinces.values():
                p["mood"] = clamp(p["mood"] - 2)
        if (m + 1) % 3 == 0:
            for u in self.troops:
                u["morale"] = clamp(
                    u["morale"] + (self.skill(u["seat"], "war") - 65) // 12 - (5 if short else 0)
                )
                if (
                    self.characters
                    and (chief := self.holder(u["seat"]))
                    and chief["id"] not in self.g.unavailable
                ):
                    u["morale"] = clamp(
                        u["morale"] + self.characters.rows[chief["id"]]["effects"]["士气"]
                    )
            self._memorial(3 + (m + 1) // 3 - 1)
        if (m + 1) % 12 == 0:
            for a in self.people.values():
                if not self.characters:
                    a["age"] += 1
                if not self.social and a["post"] and a["id"] != EMPEROR:
                    a["loyal"] = clamp(a["loyal"] + (self.power - a["ambition"]) // 20 - 1)
            self.log(
                "岁终考课 · 忠附按已获知的经历结算。"
                if self.social
                else "岁终考课 · 官员年岁与忠诚已更新。"
            )

        if self.characters:
            self.characters.duty_hours.clear()
            self.characters.prior_service.clear()
            self.month_hours = 0

    def advance(self, step):
        day = self.g.day
        m = period(day)
        end = {
            "日": day + 1,
            "旬": min(first(m + 1), first(m) + 10 * ((day - first(m)) // 10 + 1)),
            "月": first(m + 1),
            "年": first(m + 12),
        }[step]
        if step == "旬" and first(m + 1) - end <= 1:
            end = first(m + 1)
        while self.g.day < end:
            if self.characters and self.characters.ended:
                break
            m = period(self.g.day)
            nxt = min(end, first(m + 1), *(r["until"] for r in self.pending))
            if self.characters:
                while self.g.day < nxt:
                    self.g.advance_to(self.g.day + 1)
                    self.characters.tick(self.g.day, m, self.g.day == first(m + 1))
                    if self.social:
                        self.social.tick()
                    if self.characters.ended:
                        return
                    if self.family:
                        self.family.tick()
                    if self.assets:
                        self.assets.tick()
            else:
                self.g.advance_to(nxt)
            for r in list(self.pending):
                if r["until"] <= nxt:
                    p = self.provinces[r["area"]]
                    p["mood"] = clamp(p["mood"] - 4)
                    self.power = clamp(self.power - 2)
                    self.pending.remove(r)
                    self.log("逾期未批 · " + r["title"] + "，当地民心减四，皇权减二。")
            if nxt == first(m + 1):
                self._month(m)

    def act(self, action, *, replay_asset_record=False):
        kind = action["kind"]
        if kind == "assets" and not replay_asset_record:
            raise ValueError("家产与经营为只读；旧版手填案卷仅在回放旧档时处理。")
        if self.characters and self.characters.ended:
            raise ValueError("本局已结束")
        charge = self.characters and kind not in ("advance", "schedule")
        if charge:
            self.characters.check_time(EMPEROR, 1)
        if kind == "social" and self.social:
            self.social.command(action)
        elif kind == "family" and self.family:
            self.family.command(action)
        elif kind == "assets" and self.assets:
            self.assets.command(action)
            self.asset_replay_until = len(self.actions) + 1
        elif kind == "estate" and self.estates:
            self.estates.command(action)
        elif kind == "schedule":
            self.characters.schedule(action["actor"], action["plan"])
            self.log(self.people[action["actor"]]["name"] + " 调整每日安排。")
        elif kind == "advance":
            self.advance(action["step"])
        elif kind == "staff":
            self.staff(action["seat"], action["actor"])
        elif kind == "promote":
            self.promote(action["actor"])
        elif kind == "decide":
            self.decide(action["id"], action["choice"])
        elif kind == "policy":
            if action["value"] not in ("轻徭", "常赋", "加征"):
                raise ValueError("税制无效")
            self.policy = action["value"]
            self.log("诏行" + self.policy + "，下次月结生效。")
        elif kind == "sell":
            p = self.provinces[action["area"]]
            if p["province"] == "凉州":
                raise PermissionError("王府仓储不列入常规出售")
            if p["stock"] < 1000000:
                raise ValueError("该州仓粮不足一百万石")
            if self.sales >= 1800000:
                raise ValueError("本月已售足二百万石")
            p["stock"] -= 1000000
            p["mood"] = clamp(p["mood"] - 3)
            self.sales += 900000
            self.funds["国库"] += 900000
            self.log("出粜" + p["province"] + "仓粮一百万石，国库入九十万贯，当地民心减三。")
        elif kind == "transfer":
            if self.funds["内库"] < 1000000:
                raise ValueError("内库不足百万贯")
            self.funds["内库"] -= 1000000
            self.funds["国库"] += 1000000
            self.transfers += 1000000
            self.log("拨内库百万贯充国库。")
        elif kind == "restrain":
            right = action["right"]
            if type(action["enabled"]) is not bool:
                raise ValueError("节制状态无效")
            before = right in self.g.powers(self.prince, "凉州")
            self.g.restrain(EMPEROR, right, action["enabled"])
            if self.social and before != (right in self.g.powers(self.prince, "凉州")):
                self.social.incident(self.prince, "下诏节制" if action["enabled"] else "解除节制", right)
            self.log(("下诏节制" if action["enabled"] else "解除节制") + "西凉王 · " + right)
        else:
            raise ValueError("命令无效")
        if charge:
            self.characters.rows[EMPEROR]["spent"] += 1
        self.actions.append(action)

    def state(self):
        return {
            "emperor": EMPEROR,
            "prince": self.prince,
            "ended": bool(self.characters and self.characters.ended),
            "hours": self.characters.rows[EMPEROR]["schedule"]["work"]
            - self.characters.rows[EMPEROR]["spent"]
            if self.characters
            else None,
            "day": self.g.day,
            "date": date(self.g.day),
            "seed": self.seed,
            "people": self.people,
            "posts": self.posts,
            "provinces": self.provinces,
            "troops": self.troops,
            "army": self.army,
            "books": self.books[:24],
            "funds": self.funds,
            "power": self.power,
            "policy": self.policy,
            "pending": self.pending,
            "events": self.events[:120],
            "grades": self.grades,
            "arrears": self.arrears,
            "extra": self.decisions,
            "sales": self.sales,
            "transfers": self.transfers,
            "king": sorted(self.g.powers(self.prince, "凉州")),
            "share": self.share,
            "revision": len(self.actions),
        }
