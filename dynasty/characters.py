"""人物档案、任务计算、生命周期。运行时按稳定编号索引，可导出到独立 SQLite。"""

import sqlite3
from collections import Counter, defaultdict, deque
from contextlib import closing
from random import Random

from .character_data import APT, FILE, PERSON

HOURS = ("sleep", "work", "study", "training", "private")
DEFAULT = {
    "sleep": 8,
    "work": 8,
    "study": 2,
    "training": 1,
    "private": 5,
    "subject": "经学",
    "drill": "骑术",
}
LABELS = [
    ("雄心深藏", {"野心": 85, "权欲": 80, "谨慎": 80}),
    ("清正奉公", {"廉洁": 85, "公心": 85, "诚信": 80}),
    ("事必躬亲", {"勤勉": 80, "多疑": 75, "谨慎": 75}),
    ("贪财好奢", {"贪婪": 80, "享乐": 80, "廉洁": -25}),
    ("宽仁谦和", {"仁慈": 80, "宽容": 75, "权欲": -35}),
    ("雄武好战", {"野心": 80, "勇敢": 75, "尚武": 80}),
    ("隐忍记仇", {"记仇": 80, "耐心": 75, "谨慎": 75}),
]


def bound(n):
    return max(0, min(100, n))


def grade_curve(age, curves):
    return next(row for row in curves if row[0] <= age)


def duties(post, kind):
    if post:
        if post["force"]:
            return "整军训练"
        return {
            "皇帝": "考察百官",
            "西凉王": "治理州政",
            "户部尚书": "财政改革",
            "转运使": "转运征解",
            "劝农使": "督农水利",
            "刺史": "查办贪腐",
            "州都督": "巡防守备",
            "州牧": "治理州政",
            "直隶州牧": "治理州政",
            "御史大夫": "查办贪腐",
            "工部尚书": "督造器械",
            "司农卿": "督农水利",
            "太府卿": "转运征解",
            "枢密使": "统兵远征",
            "吏部尚书": "考察百官",
            "兵部尚书": "整军训练",
            "军器大监": "督造器械",
        }.get(post["office"].split("/")[-1], "巡防守备" if kind == "武" else "处置公文")
    return {"商贾": "商号经营", "世家": "经筵讲学"}.get(kind)


class Characters:
    def __init__(self, game, db=None):
        self.game = game
        if db is None:
            with closing(sqlite3.connect(FILE.as_uri() + "?mode=ro", uri=True)) as template:
                self.rules(template)
        else:
            self.rules(db)
        self.duty_hours = Counter()
        self.prior_service = Counter()
        self.rows = {}
        self.active = set()
        self.ended = False
        self.start = self.now = game.g.day
        self.wake = defaultdict(set)
        for actor, p in game.people.items():
            self.spawn(actor, p)
        self.refresh()
        for post in game.posts.values():
            post["task"] = duties(post, post["kind"])

    def rules(self, db):
        self.groups = dict(db.execute("SELECT name,category FROM skill_definition"))
        self.physical = {
            r[0] for r in db.execute("SELECT name FROM skill_definition WHERE curve='体力'")
        }
        self.deps = {s: [] for s in self.groups}
        for s, a in db.execute("SELECT * FROM skill_dependency"):
            self.deps[s].append(a)
        self.difficulty = dict(db.execute("SELECT * FROM task_definition"))
        self.tasks = {t: {} for t in self.difficulty}
        for t, s, w in db.execute("SELECT * FROM task_skill_weight"):
            self.tasks[t][s] = w
        if any(sum(w.values()) != 100 for w in self.tasks.values()):
            raise ValueError("任务权重之和必须为100")
        self.curves = db.execute("SELECT * FROM age_curve ORDER BY minimum DESC").fetchall()
        self.xp = db.execute("SELECT * FROM growth_rule ORDER BY minimum DESC").fetchall()
        self.conditions = {r[0]: r[1:] for r in db.execute("SELECT * FROM condition_definition")}
        self.traits = {
            r[0]: r[1:]
            for r in db.execute("SELECT * FROM trait_definition JOIN trait_effect ON trait=name")
        }
        self.preference = dict(db.execute("SELECT * FROM personality_definition"))

    def spawn(self, actor, p, *, born=None):
        rng = Random(f"{self.game.seed}:{actor}:life")
        apt = {k: round(bound(rng.gauss(57, 16))) for k in APT}
        personality = {k: rng.randint(10, 95) for k in PERSON}
        personality.update(野心=p["ambition"], 廉洁=p["virtue"])
        legacy = {
            "慎重": "谨慎",
            "刚直": "诚信",
            "果决": "勇敢",
            "好名": "好名",
            "务实": "勤勉",
            "圆融": "宽容",
        }
        personality[legacy[p["trait"]]] = rng.randint(75, 93)
        birth = born[0] if born else self.now - p["age"] * 365 - rng.randrange(365)
        post = self.game.posts.get(p["post"])
        task = duties(post, p["kind"])
        schedule = DEFAULT.copy()
        if task:
            schedule["subject"] = next(iter(self.tasks[task]))
        if p["kind"] == "武":
            schedule.update(training=2, private=4, drill="骑射")
        prof = {"文": "行政", "武": "军事", "商贾": "商业", "世家": "学术", "宗室": "政治"}[p["kind"]]
        skills = {}
        for s, g in self.groups.items():
            aptitude = sum(apt[a] for a in self.deps[s]) / 3
            base = rng.gauss(25, 11) + 0.22 * (aptitude - 50)
            if g == prof:
                base = rng.gauss(59, 10)
            if g == "武艺" and prof == "军事":
                base += 26
            if g == "政治" and post:
                base += 20
            if g == "学术" and p["kind"] == "文":
                base += 23
            if task and s in self.tasks[task]:
                base = rng.gauss(69, 9)
            base = {"财政": p["finance"], "组织": p["admin"], "统御": p["war"]}.get(s, min(95, base))
            base = 0.0 if born else round(bound(base), 2)
            potential = round(min(100, max(base + 2, 42 + 0.65 * aptitude + rng.randint(-9, 9))), 2)
            skills[s] = {
                "base": base,
                "potential": potential,
                "proficiency": 100.0,
                "experience": 0.0,
                "recent": 0.0,
                "last": None,
                "aptitude": round(aptitude, 2),
            }
        sex = (
            "女" if p["kind"] in ("世家", "商贾", "宗室") and not post and rng.random() < 0.48 else "男"
        )
        if born:
            sex = born[1]
            schedule.update(sleep=14, work=0, study=0, training=0, private=10)
        self.rows[actor] = r = {
            "apt": apt,
            "personality": personality,
            "skills": skills,
            "schedule": schedule,
            "rng": rng,
            "birth": birth,
            "born_in_game": bool(born),
            "sex": sex,
            "alive": True,
            "status": "正常履职",
            "health": 93,
            "energy": 90,
            "fatigue": 8,
            "stress": 16,
            "nutrition": 85,
            "conditions": {},
            "traits": {},
            "life": [],
            "xp_log": deque(maxlen=144),
            "activity": deque(maxlen=72),
            "effects": Counter(),
            "last": self.now,
            "last_quarter": self.now,
            "worked": 0,
            "battles": 0,
            "mentor": 0,
            "home_days": 0,
            "spent": 0,
            "practice": Counter(),
            "recent": set(),
            "focus": set(),
            "medical": 0,
            "body_day": self.now,
            "birth_next": birth + (p["age"] + 1) * 365,
            "ill_due": self.now + rng.randint(1, 365),
        }
        p.update(alive=True, status=r["status"], sex=sex, birth=birth)
        for when in (r["birth_next"], r["ill_due"]):
            self.wake[when].add(actor)
        self.assign(actor)
        self.update_traits(actor)
        if actor == self.game.emperor:
            self.active.add(actor)

    def assign(self, actor):
        r = self.rows[actor]
        p = self.game.people[actor]
        post = self.game.posts.get(p["post"])
        r["duty"] = duties(post, p["kind"])
        r["location"] = (
            post["area"] if post and post["area"] != "全国" else "直隶" if post else p["home"]
        )
        r["life"].append([self.now, p["career"][-1]])

    def change_trait(self, actor, name, enabled, days=None):
        r = self.rows[actor]
        source, rule, conflict, _, target, delta = self.traits[name]
        if enabled and name not in r["traits"]:
            if conflict and conflict in r["traits"]:
                return
            r["traits"][name] = {
                "start": self.now,
                "expires": self.now + days if days else None,
                "source": source,
                "rule": rule,
                "target": target,
                "delta": delta,
            }
            r["effects"][target] += delta
            r["life"].append([self.now, "获得特质 · " + name])
        elif not enabled and name in r["traits"]:
            del r["traits"][name]
            r["effects"][target] -= delta
            r["life"].append([self.now, "失去特质 · " + name])

    def update_traits(self, actor):
        r = self.rows[actor]
        a, v, s = r["apt"], r["personality"], r["skills"]
        checks = {
            "过目不忘": a["记忆"] >= 90,
            "天生神力": a["膂力"] >= 90,
            "博闻强识": sum(s[k]["base"] >= 70 for k, g in self.groups.items() if g == "学术") >= 3,
            "经世之才": r["worked"] >= 2000,
            "算无遗策": s["战略"]["base"] >= 85 and a["思辨"] >= 80,
            "治军严整": s["练兵"]["base"] >= 80 and v["勤勉"] >= 70,
            "爱兵如子": s["统御"]["base"] >= 70 and v["仁慈"] >= 80,
            "一身正气": v["廉洁"] >= 85 and v["公心"] >= 85,
            "恃才傲物": v["自负"] >= 85 and max(x["base"] for x in s.values()) >= 75,
            "八面玲珑": s["协调"]["base"] >= 75 and a["魅力"] >= 75,
            "刚愎自用": v["自负"] >= 80 and v["宽容"] <= 35,
            "体弱多病": a["体质"] <= 30,
            "身经百战": r["battles"] >= 100,
            "久居深宫": r["home_days"] >= 1095,
            "名师高徒": r["mentor"] >= 180,
        }
        for name, ok in checks.items():
            self.change_trait(actor, name, ok)

    def preferences(self, actor):
        r = self.rows[actor]
        v = r["personality"]
        result = {self.preference[k]: n for k, n in v.items()}
        result.update(
            拒贿=bound(v["廉洁"] + r["effects"]["拒贿"]),
            纳谏=bound(100 - v["自负"] + r["effects"]["纳谏"]),
            效忠倾向=(v["忠诚倾向"] + self.game.people[actor]["loyal"]) // 2,
        )
        return result

    def modifiers(self, actor):
        r = self.rows[actor]
        if r["status"] in ("失能", "已故"):
            return 0.0, 0.0
        curve = grade_curve(self.game.people[actor]["age"], self.curves)
        mental = (1 - max(0, r["stress"] - 35) / 200) * curve[2]
        physical = curve[3] * (1 - max(0, 65 - r["nutrition"]) / 160)
        shared = (
            (1 - max(0, 80 - r["health"]) / 160)
            * (1 - max(0, r["fatigue"] - 20) / 170)
            * (1 - max(0, 60 - r["energy"]) / 200)
        )
        return mental * shared / 100, physical * shared / 100

    def effective(self, actor, skill, mods=None):
        r = self.rows[actor]
        m = mods or self.modifiers(actor)
        s = r["skills"][skill]
        physical = skill in self.physical
        bonus = r["effects"][skill]
        if "膂力" in self.deps[skill]:
            bonus += r["effects"]["力量"]
        injury = sum(self.conditions[c][3] for c in r["conditions"] if self.conditions[c][0] == "伤残")
        value = (s["base"] + bonus) * (0.6 + s["proficiency"] * 0.004) * m[physical]
        if physical:
            value *= max(0.1, 1 - injury / 100)
        return round(bound(value), 2)

    def evaluate(self, actor, task, *, team=0, information=0, resistance=0, roll=0, difficulty=None):
        if (
            any(type(x) is not int or not 0 <= x <= 100 for x in (team, information, resistance))
            or type(roll) is not int
            or abs(roll) > 5
        ):
            raise ValueError("协助、信息损失与阻力须在0到100，扰动不得超过5")
        difficulty = self.difficulty[task] if difficulty is None else difficulty
        if type(difficulty) is not int or not 0 <= difficulty <= 100:
            raise ValueError("任务难度无效")
        r = self.rows[actor]
        mods = self.modifiers(actor)
        parts = {
            s: {"effective": self.effective(actor, s, mods), "weight": w}
            for s, w in self.tasks[task].items()
        }
        raw = sum(x["effective"] * x["weight"] for x in parts.values()) / 100
        extra = r["effects"][task]
        if task == "治理州政":
            extra += r["effects"]["地方认知"]
        available = r["status"] not in ("失能", "已故")
        score = round(bound(raw + extra), 2) if available else 0
        margin = (
            round(score + team - difficulty - information - resistance + roll, 2) if available else None
        )
        return {
            "task": task,
            "parts": parts,
            "bonus": extra,
            "score": score,
            "available": available,
            "margin": margin,
            "team": team,
            "difficulty": difficulty,
            "information": information,
            "resistance": resistance,
            "roll": roll,
        }

    def refresh(self):
        for actor, p in self.game.people.items():
            r = self.rows[actor]
            mods = self.modifiers(actor)
            p.update(
                admin=round(self.effective(actor, "组织", mods)),
                finance=round(self.effective(actor, "财政", mods)),
                war=round(self.effective(actor, "统御", mods)),
                ambition=r["personality"]["野心"],
                virtue=r["personality"]["廉洁"],
            )
            scores = sorted(r["personality"], key=r["personality"].get, reverse=True)
            p["trait"] = "、".join(self.labels(actor) or [scores[0] + "突出"])

    def labels(self, actor):
        v = self.rows[actor]["personality"]
        return [
            label
            for label, rule in LABELS
            if all(v[k] >= n if n >= 0 else v[k] <= -n for k, n in rule.items())
        ]

    def schedule(self, actor, plan):
        if self.game.people[actor]["age"] < 6:
            raise ValueError("幼儿使用照护日程，不能自行安排公务与练习")
        if (
            not isinstance(plan, dict)
            or plan.keys() != DEFAULT.keys()
            or any(type(plan[k]) is not int or plan[k] < 0 for k in HOURS)
            or sum(plan[k] for k in HOURS) != 24
        ):
            raise ValueError("每日各项必须是非负整数小时，合计24小时")
        if (
            plan["private"] < 2
            or plan["subject"] not in self.groups
            or self.groups.get(plan["drill"]) != "武艺"
        ):
            raise ValueError("至少留两小时日用，并选择有效的学习和武艺方向")
        r = self.rows[actor]
        if not r["alive"] or plan["work"] < r["spent"]:
            raise ValueError("日程与已用公务时间冲突")
        self.flush(actor)
        self.settle_practice(actor)
        r["custom"] = True
        r["schedule"] = dict(plan)
        self.active.add(actor)
        r["life"].append([self.now, "调整日程 · " + plan["subject"] + "、" + plan["drill"]])

    def check_time(self, actor, hours):
        r = self.rows[actor]
        if type(hours) is not int or hours <= 0 or r["status"] in ("失能", "已故"):
            raise ValueError("当前无法履职")
        if r["spent"] + hours > r["schedule"]["work"]:
            raise ValueError("今日公务时间不足，请推进日期或调整日程")

    def experience(self, actor, skill, hours, source, difficulty, guidance=1.0):
        r = self.rows[actor]
        if not r["alive"] or hours <= 0:
            return
        s = r["skills"][skill]
        v = s["base"]
        age = grade_curve(self.game.people[actor]["age"], self.curves)[4] / 100
        challenge = max(0.12, 1 - abs(v - difficulty) / 70)
        repeat = 1 / (1 + s["recent"] / 100) if difficulty < v else 1
        condition = (r["health"] + r["energy"] + 200 - r["fatigue"] - r["stress"]) / 400
        effect = r["effects"]["学术成长"] if self.groups[skill] == "学术" else 0
        if source in self.tasks:
            effect += (r["personality"]["勤勉"] - 50) / 4
        if source == "研读":
            effect += r["effects"]["学习"]
        if source in ("治理州政", "财政改革"):
            effect += r["effects"]["政务成长"]
        gain = round(
            hours
            * 0.65
            * challenge
            * repeat
            * (0.45 + s["aptitude"] / 100)
            * guidance
            * age
            * max(0, condition)
            * (1 + effect / 100),
            4,
        )
        if not gain:
            return
        s["experience"] = round(s["experience"] + gain, 4)
        s["recent"] += gain
        r["recent"].add(skill)
        s["last"] = self.now
        s["proficiency"] = min(100, s["proficiency"] + hours * 0.4)
        cost = next(cost for start, cost in self.xp if v >= start)
        space = max(0.08, min(1, (s["potential"] - v) / 15))
        s["base"] = round(bound(v + gain * space / cost), 6)
        s["potential"] = max(s["potential"], s["base"])
        r["xp_log"].append([self.now, skill, source, round(hours, 3), gain, round(s["base"] - v, 6)])

    def record(self, actor, kind, hours):
        """供实际战报和师承系统调用。只从当天未用工时扣时，不能凭职位刷取。"""
        if kind not in ("参战", "从师"):
            raise ValueError("未知经历")
        self.check_time(actor, hours)
        self.flush(actor)
        r = self.rows[actor]
        r["spent"] += hours
        r["external"] = r.get("external", 0) + hours
        self.active.add(actor)
        if kind == "参战":
            r["battles"] += 1
            r["stress"] = bound(r["stress"] + 10 + r["effects"]["战场压力"] / 10)
            self.experience(actor, "战术", hours, kind, 80)
        else:
            r["mentor"] += hours
            self.experience(actor, r["schedule"]["subject"], hours, kind, 70, 1.4)
        self.update_traits(actor)

    def condition(self, actor, name):
        r = self.rows[actor]
        if not r["alive"] or name in r["conditions"]:
            return
        self.flush(actor)
        _, part, duration, burden = self.conditions[name]
        r["conditions"][name] = {"start": self.now, "remaining": duration, "part": part}
        r["health"] = bound(r["health"] - burden)
        r["life"].append([self.now, "患病或受伤 · " + name])
        self.active.add(actor)
        self.status(actor, name)

    def status(self, actor, cause="衰老"):
        r = self.rows[actor]
        if not r["alive"]:
            return
        p = self.game.people[actor]
        old = r["status"]
        if r["health"] <= 0:
            r["alive"] = False
            state = "已故"
        elif r["health"] < 35 or r["fatigue"] >= 95 or "重病" in r["conditions"]:
            state = "失能"
        elif r["conditions"]:
            state = "带病"
        elif r["fatigue"] >= 65:
            state = "疲惫"
        else:
            state = "正常履职"
        r["status"] = state
        p.update(status=state, alive=r["alive"])
        if state in ("失能", "已故"):
            self.game.g.unavailable.add(actor)
        else:
            self.game.g.unavailable.discard(actor)
        if state != old:
            text = state + (" · " + cause if state == "已故" else "")
            r["life"].append([self.now, text])
            if "失能" in (state, old) or state == "已故":
                self.game.log(p["name"] + " · " + text)
        if not r["alive"]:
            self.active.discard(actor)
            self.game.vacate(actor, cause)
            if actor == self.game.emperor:
                self.ended = True
        elif state == "失能":
            self.active.add(actor)

    def flush(self, actor):
        r = self.rows[actor]
        days = self.now - r["last"]
        if days <= 0 or not r["alive"]:
            return
        r["last"] = self.now
        plan = r["schedule"]
        rest = plan["sleep"]
        work = plan["work"] if r["duty"] else 0
        study, training = plan["study"], plan["training"]
        disabled = r["status"] == "失能"
        external = r.pop("external", 0)
        if disabled:
            work = study = training = 0
            rest = max(10, rest)
        work = max(0, work * days - external)
        study *= days
        training *= days
        if r["conditions"] and any(c in r["conditions"] for c in ("腿伤", "肩伤", "劳损")):
            training = 0
        r["spent"] = 0
        r["activity"].append(
            [
                self.now,
                days,
                work + external,
                study,
                training,
                24 * days - work - external - study - training,
            ]
        )
        effort = (work + external + study + training * 2) / days
        a = r["apt"]
        v = r["personality"]
        r["fatigue"] = bound(
            r["fatigue"] + days * (effort - 1.6 * rest + (55 - a["体质"]) / 60 - r["fatigue"] * 0.038)
        )
        r["stress"] = bound(
            r["stress"]
            + days * (effort - 12.4 + (100 - v["情绪稳定"] - a["意志"]) / 55 - r["stress"] * 0.04)
        )
        r["nutrition"] = bound(r["nutrition"] + days * (1 if plan["private"] >= 3 else -1))
        r["energy"] = bound(
            98 - r["fatigue"] * 0.65 - r["stress"] * 0.15 - max(0, 7 - rest) * 4 + r["effects"]["精力"]
        )
        if r["conditions"]:
            for name, c in list(r["conditions"].items()):
                if c["remaining"] < 0:
                    continue
                c["remaining"] -= days
                if c["remaining"] <= 0:
                    del r["conditions"][name]
                    r["life"].append([self.now, "康复 · " + name])
                    self.change_trait(actor, "病后初愈", True, 15)
        if "病后初愈" in r["traits"] and r["traits"]["病后初愈"]["expires"] <= self.now:
            self.change_trait(actor, "病后初愈", False)
        risk = max(0, r["fatigue"] - 70) + max(0, r["stress"] - 80) + max(0, 60 - r["nutrition"])
        cap = 100 - sum(self.conditions[n][3] for n in r["conditions"]) * 0.7
        healing = (a["体质"] + r["nutrition"]) / 120
        r["health"] = bound(min(cap, r["health"] + days * (healing - risk / 22)))
        self.status(actor, "伤病与过劳")
        if not r["alive"]:
            return
        if actor == self.game.emperor and r["location"] == "直隶":
            r["home_days"] += days
        seat = self.game.people[actor]["post"]
        if seat:
            self.duty_hours[seat] += min(work, days * 8)
        r["practice"]["work"] += work
        r["practice"]["study"] += study
        r["practice"]["training"] += training

    def settle_practice(self, actor):
        r = self.rows[actor]
        if not r["alive"]:
            return
        plan = r["schedule"]
        times = r["practice"]
        task = r["duty"]
        if task and times["work"]:
            if task in ("财政改革", "治理州政"):
                r["worked"] += times["work"]
            for skill, weight in self.tasks[task].items():
                self.experience(actor, skill, times["work"] * weight / 100, task, self.difficulty[task])
        if times["study"]:
            self.experience(actor, plan["subject"], times["study"], "研读", 55)
        if times["training"]:
            self.experience(actor, plan["drill"], times["training"], "操练", 60)
        times.clear()

    def quarter(self, actor):
        r = self.rows[actor]
        forget = (1.3 - r["apt"]["记忆"] / 100) * (1 + r["effects"]["遗忘"] / 100)
        for k, s in r["skills"].items():
            if self.now - (s["last"] if s["last"] is not None else self.start) > 180:
                s["proficiency"] = max(0, s["proficiency"] - forget * 2)
        for k in r["recent"]:
            r["skills"][k]["recent"] *= 0.55
        if r["stress"] >= 80:
            r["personality"]["情绪稳定"] = max(0, r["personality"]["情绪稳定"] - 1)
        elif r["schedule"]["study"] >= 4:
            r["personality"]["耐心"] = bound(r["personality"]["耐心"] + 1)
        self.update_traits(actor)

    def tick(self, day, month, month_end):
        """活跃人物每天更新，其他按旬；生日和生命事件按实际日期唤醒。"""
        from .reign import first

        self.now = day
        batch = month_end or day - first(month) in (10, 20)
        actors = set(self.rows) if batch else self.active.copy()
        actors.update(self.wake.pop(day, ()))
        for actor in sorted(actors):
            r = self.rows[actor]
            if not r["alive"]:
                continue
            self.flush(actor)
            if not r["alive"]:
                continue
            p = self.game.people[actor]
            if day == r["birth_next"]:
                p["age"] = (day - r["birth"]) // 365
                if r["born_in_game"] and not r.get("custom"):
                    if p["age"] == 6:
                        r["schedule"].update(sleep=10, study=2, private=12)
                    if p["age"] == 18:
                        r["schedule"] = DEFAULT.copy()
                r["birth_next"] += 365
                self.wake[r["birth_next"]].add(actor)
            if day == r["ill_due"]:
                r["ill_due"] += 365
                self.wake[r["ill_due"]].add(actor)
                roll = r["rng"].random
                risk = grade_curve(p["age"], self.curves)[5] * (150 - r["apt"]["体质"]) / 100
                if roll() * 1000000 < risk * (1 + (100 - r["health"]) / 50):
                    r["health"] = 0
                    self.status(actor, "病故" if p["age"] < 60 else "衰老")
                    continue
                odds = (0.24 + (100 - r["health"]) / 150) * (1 + r["effects"]["致病"] / 100)
                if roll() < odds:
                    self.condition(actor, "重病" if roll() < 0.12 else "风寒")
                elif p["kind"] == "武" and roll() < 0.12:
                    self.condition(actor, r["rng"].choice(["肩伤", "腿伤", "劳损"]))
            if month_end:
                self.settle_practice(actor)
                if (month + 1) % 3 == 0:
                    self.quarter(actor)
                if (
                    actor != self.game.emperor
                    and not r["conditions"]
                    and r["status"] == "正常履职"
                    and not r.get("custom")
                    and "病后初愈" not in r["traits"]
                ):
                    self.active.discard(actor)
        if month_end:
            self.refresh()

    def retire(self, seat, actor):
        hours = self.duty_hours.pop(seat, 0)
        if hours:
            self.prior_service[seat] += hours * self.evaluate(actor, self.rows[actor]["duty"])["score"]

    def suitability(self, actor, task):
        r = self.rows[actor]
        result = self.evaluate(actor, task)
        return round(result["score"] * min(8, r["schedule"]["work"]) / 8, 2)

    def detail(self, actor, task=None):
        r = self.rows[actor]
        mods = self.modifiers(actor)
        p = self.game.people[actor]
        role = task or r["duty"] or "处置公文"
        return {
            "id": actor,
            "day": self.now,
            "birthday": r["birth"] % 365 + 1,
            "stage": grade_curve(p["age"], self.curves)[1],
            "apt": r["apt"],
            "personality": r["personality"],
            "preferences": self.preferences(actor),
            "skills": {
                k: {
                    **s,
                    "group": self.groups[k],
                    "effective": self.effective(actor, k, mods),
                    "deps": self.deps[k],
                }
                for k, s in r["skills"].items()
            },
            "traits": r["traits"],
            "conditions": r["conditions"],
            "labels": self.labels(actor),
            "body": {k: round(r[k], 1) for k in ("energy", "fatigue", "stress", "health", "nutrition")},
            "task": self.evaluate(actor, role),
            "tasks": list(self.tasks),
            "duty": r["duty"],
            "schedule": r["schedule"],
            "spent": r["spent"],
            "location": r["location"],
            "life": r["life"],
            "xp_log": list(r["xp_log"]),
            "activity": list(r["activity"]),
            "as_of": r["last"],
            "modifiers": mods,
            "active": actor in self.active,
        }

    def export(self, db):
        """输出当前全员快照。传入空数据库时同时复制规则表。"""
        from .character_data import schema

        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='character'").fetchone():
            schema(db)

        def put(table, values):
            rows = list(values)
            if rows:
                db.executemany(
                    f"INSERT INTO {table} VALUES(" + ",".join("?" * len(rows[0])) + ")", rows
                )

        with db:
            for actor, r in self.rows.items():
                p = self.game.people[actor]
                put(
                    "character",
                    [
                        (
                            actor,
                            p["name"],
                            r["sex"],
                            r["birth"],
                            p["home"],
                            p["kind"],
                            r["alive"],
                            r["status"],
                            r["location"],
                        )
                    ],
                )
                for t, k in [("character_aptitude", "apt"), ("character_personality", "personality")]:
                    put(t, [(actor, n, v) for n, v in r[k].items()])
                mods = self.modifiers(actor)
                put(
                    "character_skill",
                    [
                        (
                            actor,
                            k,
                            s["base"],
                            s["potential"],
                            s["proficiency"],
                            self.effective(actor, k, mods),
                            s["experience"],
                            s["recent"],
                            s["last"],
                        )
                        for k, s in r["skills"].items()
                    ],
                )
                put(
                    "character_trait",
                    [(actor, k, t["start"], t["expires"], t["source"]) for k, t in r["traits"].items()],
                )
                put(
                    "character_condition",
                    [(actor, k, c["start"], c["remaining"]) for k, c in r["conditions"].items()],
                )
                put("physical_state", [(actor, r["health"], r["energy"], r["fatigue"], r["nutrition"])])
                put("mental_state", [(actor, r["stress"])])
                put("daily_schedule", [(actor, *(r["schedule"][k] for k in DEFAULT))])
                put("character_history", [(actor, i, n) for i, n in enumerate(p["career"])])
                for t, k in [
                    ("life_event", "life"),
                    ("activity_log", "activity"),
                    ("experience_log", "xp_log"),
                ]:
                    put(t, [(actor, *row) for row in r[k]])
