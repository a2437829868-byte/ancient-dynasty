"""任官、判权、待遇。调用者只提供人物编号，身份由存档查得。"""
from .bureaucracy import connect, resolve
from .scenario import districts, load

KING = "封王/西凉王"
CROWN = "朝廷/皇帝"


def score(db, role, values):
    weights = dict(db.execute("SELECT metric,weight FROM review WHERE role=?", (role,)))
    if not weights or weights.keys() != values.keys() or any(
        type(v) is not int or not 0 <= v <= 100 for v in values.values()
    ):
        raise ValueError("指标不全或超出0至100")
    total = sum(values[k] * w for k,w in weights.items()) / 100
    row = db.execute("SELECT name,effect FROM rating WHERE minimum<=? ORDER BY minimum DESC LIMIT 1",
                     (total,)).fetchone()
    return total, row[0], row[1]


def contains(parent, target):
    return parent == "全国" or parent == target or target.startswith(parent + "/")


class Government:
    def __init__(self, *, units=(), crown_actor="天子", king_actor="初代西凉王"):
        self.unavailable = set()
        self.db = connect()
        self._day = 0
        data = load()
        self.levels = {d.key: d.level for d in districts(data)}
        self.levels["全国"] = "朝"
        self.military_scopes = {}
        for unit in units:
            if not unit.startswith("军/") or unit in self.levels:
                raise ValueError("军队编号应为军/编号")
            self.levels[unit] = "军"
        self.mandate = self.db.execute("SELECT * FROM mandate WHERE office=?", (KING,)).fetchone()
        f = data["frontier"]
        if (self.mandate["territory"], self.mandate["strength"], self.mandate["troops"],
            self.mandate["hereditary"], self.mandate["subordinate_to"]) != (
                f["province"], f["strength"], f["force"], f["hereditary"], CROWN):
            raise ValueError("凉州敕授数据过期，请重建官制库")
        self.register(crown_actor)
        self.register(king_actor, grade=2, merit=12)
        self._grant(crown_actor, CROWN, "全国", "实授", None, None)
        self._grant(king_actor, KING, self.mandate["territory"], "实授", None, None)
        self.db.commit()

    def register(self, actor, grade=None, peer=None, merit=None):
        if not actor:
            raise ValueError("人物编号不能为空")
        self.db.execute("INSERT INTO person VALUES(?,?,?,?)", (actor, grade, peer, merit))

    @property
    def day(self):
        return self._day

    def advance_to(self, day):
        if type(day) is not int or day < self.day:
            raise ValueError("日期不可倒退")
        self._day = day

    def _active(self, *, actor=None, area=None):
        query = """SELECT t.*, o.name, o.kind, o.scope, o.allowance_pct FROM tenure t
            JOIN office o ON t.office=o.id JOIN mode m ON m.name=t.mode
            WHERE m.effective AND t.start<=? AND (t.stop IS NULL OR t.stop>?)"""
        args = [self.day, self.day]
        if actor is not None:
            query += " AND t.actor=?"
            args.append(actor)
        if area is not None:
            query += " AND t.area=?"
            args.append(area)
        return self.db.execute(query + " ORDER BY t.id", args).fetchall()

    def _grant(self, actor, office, area, mode, until, issuer):
        return self.db.execute("""INSERT INTO tenure(actor,office,area,mode,start,stop,issuer)
            VALUES(?,?,?,?,?,?,?)""", (actor,office,area,mode,self.day,until,issuer)).lastrowid

    def powers(self, actor, area):
        """返回动作到授权任命编号的映射。所有角色均调用此函数。"""
        if area not in self.levels:
            raise ValueError("未知辖区")
        powers = {}
        if not actor or actor in self.unavailable:
            return {}
        for t in self._active(actor=actor):
            if not contains(t["area"], area):
                continue
            if t["name"].endswith("太守") and contains("凉州", t["area"]):
                continue
            rights = [r[0] for r in self.db.execute(
                "SELECT action FROM power WHERE office=?", (t["office"],))]
            if t["mode"] == "督":
                rights = ["督察履职"]
            for action in rights:
                powers.setdefault(action, []).append(t["id"])
        for r in self.db.execute("SELECT area,action FROM restraint"):
            if contains(r["area"], area):
                powers.pop(r["action"], None)
        return powers

    def can(self, actor, action, area):
        return action in self.powers(actor, area)

    def restrain(self, issuer, action, enabled=True):
        if not self.mandate["subordinate_to"] or not self.can(issuer, "下达节制令", "全国"):
            raise PermissionError("仅朝廷可下节制令")
        if not self.db.execute("SELECT 1 FROM power WHERE office=? AND action=?",
                               (KING, action)).fetchone():
            raise ValueError("仅节制西凉王法定权项")
        args = (self.mandate["territory"], action)
        if enabled:
            self.db.execute("INSERT OR REPLACE INTO restraint VALUES(?,?,?)", (*args, issuer))
        else:
            self.db.execute("DELETE FROM restraint WHERE area=? AND action=?", args)

    def _authorize(self, issuer, office, area):
        if office["id"] in (CROWN, KING):
            raise PermissionError("君位与王爵不走普通任免")
        if self.can(issuer, "任免百官", "全国"):
            return
        if (office["scope"] == "军" and area in self.military_scopes
                and self.can(issuer, "任免地方官", self.military_scopes[area])):
            return
        if (office["scope"] not in ("州","郡","县","乡","凉州")
                or not self.can(issuer, "任免地方官", area)):
            raise PermissionError("无权任免该职")

    def appoint(self, issuer, actor, title, area="全国", mode="实授", until=None):
        if actor in self.unavailable:
            raise PermissionError("失能或已故人物不得授职")
        key = resolve(self.db, title)
        post = self.db.execute("SELECT * FROM office WHERE id=?", (key,)).fetchone()
        self._authorize(issuer, post, area)
        if until is not None and (type(until) is not int or until <= self.day):
            raise ValueError("到期日须在未来")
        level = self.levels.get(area)
        scope = post["scope"]
        fixed = {"直隶":"直隶", "京兆":"直隶/1", "凉州":"凉州",
                 "京县":{"长安令":"直隶/1/1", "万年令":"直隶/1/2"}.get(post["name"])}
        if not level or (scope != "任" and
                         (area != fixed[scope] if scope in fixed else scope != level)):
            raise ValueError("官职与辖区不符")
        state = self.db.execute("SELECT effective FROM mode WHERE name=?", (mode,)).fetchone()
        if not state:
            raise ValueError("未知任职方式")
        if mode in ("行", "守"):
            grade = self.db.execute("SELECT grade_no FROM person WHERE id=?", (actor,)).fetchone()
            if not grade or not grade[0] or not post["grade_no"] or not (
                grade[0] < post["grade_no"] if mode == "行" else grade[0] > post["grade_no"]
            ):
                raise ValueError("行守与官资不符")
        if state[0]:
            same = self._active(area=area)
            incumbents = [t for t in same if t["office"] == key]
            slots = post["slots"]
            if (any(t["actor"] == actor for t in incumbents) or
                    (slots != "*" and len(incumbents) >= int(slots.split("-")[-1]))):
                raise ValueError("重复任命或员额已满")
            for group in ({"枢密使","知枢密院事"},{"州都督","州大都督"},
                          {"州牧","直隶州牧","西凉王"},
                          {"上郡太守","中郡太守","下郡太守","京兆尹"},
                          {"上县县令","中县县令","下县县令","长安令","万年令"}):
                if post["name"] in group and any(t["name"] in group for t in same):
                    raise ValueError("主官已存在")
            if ((area == "直隶" and post["name"] == "州牧") or
                (area == "直隶/1" and post["name"].endswith("太守")) or
                (area in ("直隶/1/1","直隶/1/2") and post["name"].endswith("县令"))):
                raise ValueError("京畿使用专职")
        return self._grant(actor, key, area, mode, until, issuer)

    def dismiss(self, issuer, tenure_id):
        row = self.db.execute("""SELECT o.*, t.area FROM tenure t JOIN office o ON o.id=t.office
            WHERE t.id=? AND (stop IS NULL OR stop>?)""", (tenure_id,self.day)).fetchone()
        if not row:
            raise ValueError("无有效任命")
        self._authorize(issuer, row, row["area"])
        self.db.execute("UPDATE tenure SET stop=? WHERE id=?", (self.day,tenure_id))

    def inherit(self, predecessor, heir):
        """仅由继承结算调用，传入已确定的合法继承人。"""
        old = next((t for t in self._active() if t["office"] == KING), None)
        if old is None and predecessor in self.unavailable:
            old = self.db.execute(
                "SELECT * FROM tenure WHERE office=? AND stop<=? ORDER BY id DESC LIMIT 1",
                (KING, self.day),
            ).fetchone()
        if (not old or predecessor != old["actor"] or heir == predecessor or not self.mandate["hereditary"]
                or not self.db.execute("SELECT 1 FROM person WHERE id=?", (heir,)).fetchone()
                or heir in self.unavailable or self.can(heir, "任免百官", "全国")):
            raise ValueError("承袭人或前任无效")
        with self.db:
            self.db.execute("UPDATE tenure SET stop=? WHERE id=? AND stop IS NULL", (self.day, old["id"]))
            return self._grant(heir, KING, old["area"], "实授", None, predecessor)

    def compensation(self, actor, *, frontier=False, wartime=False):
        """含已核定实封年入和当年特别赏赐的年化应得额，非入账凭证。"""
        result = self.pay(actor, frontier=frontier, wartime=wartime)
        extra = dict(self.db.execute("SELECT source,annual_wen FROM benefit WHERE actor=?", (actor,)))
        result["fief_wen"] = extra.get("实封", 0)
        result["reward_wen"] = extra.get("赏赐", 0)
        result["total_wen"] = sum(n for k,n in result.items() if k.endswith("_wen"))
        return result

    def pay(self, actor, *, frontier=False, wartime=False):
        """当日任职状态年化。钱用文，米用石。津贴条件由世界层提供。"""
        p = self.db.execute("""SELECT p.*,g.monthly_guan,g.annual_shi,m.annual_guan
            FROM person p LEFT JOIN grade g ON g.no=p.grade_no
            LEFT JOIN merit m ON m.turn=p.merit_turn WHERE p.id=?""",(actor,)).fetchone()
        if p is None:
            raise KeyError(actor)
        active = self._active(actor=actor)
        base = (p["monthly_guan"] or 0) * 12000
        pct = max((t["allowance_pct"] for t in active), default=0)
        extras = dict(self.db.execute("SELECT name,pct FROM stipend"))
        if frontier and active:
            pct += extras["苦寒边地"]
        if wartime and any(t["mode"] != "督" and (
                t["office"] == KING or t["office"].startswith(("行营/","方面/","行伍/"))
                or t["name"] in ("州都督","州大都督","郡都尉","王府典军","大将军","上将军","将军"))
                for t in active):
            pct += extras["战时统兵"]
        peer = self.mandate["peer"] if any(t["office"] == KING for t in active) else p["peer"]
        grant = self.db.execute("SELECT annual_guan FROM peerage WHERE name=?", (peer,)).fetchone()
        return dict(base_wen=base, allowance_wen=base*pct//100, rice_shi=p["annual_shi"] or 0,
                    peer_wen=grant[0]*1000 if grant else 0, merit_wen=(p["annual_guan"] or 0)*1000)
