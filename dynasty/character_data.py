"""人物库的规则与开局模板。运行 python -m dynasty.character_data 重建。"""

import sqlite3
from contextlib import closing
from pathlib import Path

FILE = Path(__file__).resolve().parents[1] / "data" / "characters.db"
APT = ["悟性", "记忆", "思辨", "洞察", "创造", "意志", "魅力", "体质", "敏捷", "膂力"]
PERSON = [
    "野心",
    "忠诚倾向",
    "贪婪",
    "仁慈",
    "谨慎",
    "自负",
    "勇敢",
    "诚信",
    "廉洁",
    "勤勉",
    "耐心",
    "多疑",
    "宽容",
    "记仇",
    "感恩",
    "好名",
    "权欲",
    "享乐",
    "嫉妒",
    "尚武",
    "守旧",
    "家族观念",
    "公心",
    "情绪稳定",
]
GROUPS = {
    "行政": ("财政 司法 组织 农政 水利 民政 监察 工务", "023 123 256 014 024 036 135 245"),
    "军事": ("战略 战术 练兵 统御 后勤 攻城 守御 军略情报", "123 034 056 356 125 024 235 013"),
    "商业": ("会计 估值 谈判 经营 风险判断 市场研判 商运 金融", "012 023 036 256 235 134 125 024"),
    "学术": ("经学 文学 数学 工程学 医学 天文历法 舆地 史学", "015 014 024 024 013 012 123 123"),
    "政治": ("识人 游说 协调 权谋 情报 御下 外交 制度", "036 046 356 234 135 356 136 024"),
    "武艺": ("刀术 剑术 枪矛 弓射 骑术 骑射 徒手 身法", "789 058 589 389 578 358 789 378"),
    "工艺": ("冶金 锻造 木作 机械 纺织 陶瓷 造船 造纸印刷", "024 589 248 024 018 048 124 014"),
}
TASKS = {
    "财政改革": (75, "财政30 制度20 组织15 监察15 协调10 数学10"),
    "统兵远征": (80, "战略25 后勤20 统御20 战术15 军略情报10 组织10"),
    "治理州政": (65, "民政20 组织20 财政15 农政15 司法10 御下10 协调10"),
    "查办贪腐": (70, "识人25 监察20 情报20 会计15 权谋10 司法10"),
    "转运征解": (60, "财政35 会计25 商运20 监察20"),
    "督农水利": (60, "农政45 水利30 工务15 工程学10"),
    "整军训练": (65, "练兵35 统御30 后勤15 战术10 组织10"),
    "巡防守备": (65, "守御30 统御25 战术20 军略情报15 练兵10"),
    "考察百官": (68, "识人30 御下20 协调15 制度20 情报15"),
    "商号经营": (55, "会计15 估值10 谈判10 经营20 风险判断10 市场研判15 商运10 金融10"),
    "工程研制": (70, "工程学30 数学20 机械25 工务15 冶金10"),
    "议和交涉": (65, "外交35 游说25 情报20 协调20"),
    "骑射校阅": (55, "骑术30 弓射25 骑射35 身法10"),
    "督造器械": (70, "锻造25 冶金25 机械20 木作20 工务10"),
    "经筵讲学": (60, "经学35 文学20 史学20 游说15 制度10"),
    "处置公文": (50, "组织30 文学25 司法15 制度15 协调15"),
}
# 名称、取得途径、约束说明、冲突项、实际作用及幅度
TRAITS = [
    ("过目不忘", "先天", "记忆≥90", "", "遗忘", -35),
    ("天生神力", "先天", "膂力≥90", "", "力量", 6),
    ("博闻强识", "教育", "三门学术达到70", "", "学术成长", 15),
    ("经世之才", "实践", "治理或财政实务累计2000小时", "", "政务成长", 12),
    ("算无遗策", "实践", "战略≥85且思辨≥80", "", "战略", 4),
    ("治军严整", "实践", "练兵≥80且勤勉≥70", "", "整军训练", 5),
    ("爱兵如子", "习惯", "统御≥70且仁慈≥80", "", "士气", 1),
    ("一身正气", "品性", "廉洁与公心均≥85", "", "拒贿", 12),
    ("八面玲珑", "习惯", "协调≥75且魅力≥75", "恃才傲物", "协调", 4),
    ("恃才傲物", "品性", "自负≥85且一技≥75", "八面玲珑", "协调", -6),
    ("刚愎自用", "品性", "自负≥80且宽容≤35", "", "纳谏", -15),
    ("体弱多病", "先天", "体质≤30", "", "致病", 40),
    ("身经百战", "经历", "累计百次参战", "", "战场压力", -30),
    ("久居深宫", "经历", "连续三年居宫", "", "地方认知", -8),
    ("名师高徒", "教育", "从师学习满180小时", "", "学习", 10),
    ("病后初愈", "伤病", "康复后15日", "", "精力", -8),
]
CURVES = [
    (0, "幼年", 40, 25, 65, 18000),
    (6, "童年", 65, 45, 115, 4500),
    (12, "少年", 85, 75, 125, 2000),
    (18, "青年", 100, 100, 110, 1800),
    (30, "壮年", 100, 100, 100, 2500),
    (45, "中年", 100, 89, 95, 6500),
    (60, "老年", 98, 70, 82, 26000),
    (75, "高龄", 88, 48, 68, 110000),
    (90, "耄耋", 75, 30, 48, 320000),
]
CONDITIONS = [
    ("风寒", "疾病", "全身", 12, 10),
    ("重病", "疾病", "全身", 36, 55),
    ("劳损", "伤病", "腰背", 24, 18),
    ("肩伤", "伤残", "右肩", 60, 30),
    ("腿伤", "伤残", "左腿", 75, 35),
    ("旧伤", "伤残", "左肩", -1, 7),
]
XP = [
    (0, 50),
    (20, 100),
    (40, 200),
    (60, 400),
    (70, 800),
    (80, 1600),
    (90, 3200),
    (95, 6400),
    (99, 12800),
]


def schema(db):
    db.executescript(FILE.with_suffix(".sql").read_text(encoding="utf8"))
    db.executemany(
        "INSERT INTO aptitude_definition VALUES(?,?)",
        zip(
            APT,
            [
                "理解新知",
                "知识保持",
                "逻辑推断",
                "辨察异常",
                "技术创新",
                "承压",
                "社交感染力",
                "健康恢复",
                "骑射反应",
                "负重格斗",
            ],
            strict=True,
        ),
    )
    db.executemany(
        "INSERT INTO personality_definition VALUES(?,?)",
        zip(
            PERSON,
            [
                "求仕",
                "守义",
                "逐利",
                "救济",
                "审慎",
                "自信",
                "冒险",
                "守约",
                "拒贿",
                "实践",
                "等待",
                "核验",
                "谅解",
                "报复",
                "报恩",
                "求名",
                "掌权",
                "享受",
                "争胜",
                "用兵",
                "守成",
                "护族",
                "公益",
                "镇定",
            ],
            strict=True,
        ),
    )
    for group, (names, codes) in GROUPS.items():
        db.execute("INSERT INTO skill_category VALUES(?)", (group,))
        for name, code in zip(names.split(), codes.split(), strict=True):
            curve = "体力" if group == "武艺" or name == "锻造" else "心智"
            db.execute("INSERT INTO skill_definition VALUES(?,?,?)", (name, group, curve))
            db.executemany(
                "INSERT INTO skill_dependency VALUES(?,?)", [(name, APT[int(i)]) for i in code]
            )
    for name, (difficulty, values) in TASKS.items():
        db.execute("INSERT INTO task_definition VALUES(?,?)", (name, difficulty))
        db.executemany(
            "INSERT INTO task_skill_weight VALUES(?,?,?)",
            [(name, s[:-2], int(s[-2:])) for s in values.split()],
        )
    db.executemany("INSERT INTO growth_rule VALUES(?,?)", XP)
    db.executemany("INSERT INTO age_curve VALUES(?,?,?,?,?,?)", CURVES)
    db.executemany("INSERT INTO trait_definition VALUES(?,?,?,?)", [t[:4] for t in TRAITS])
    db.executemany("INSERT INTO trait_effect VALUES(?,?,?)", [(t[0], *t[4:]) for t in TRAITS])
    db.executemany("INSERT INTO condition_definition VALUES(?,?,?,?,?)", CONDITIONS)
    db.commit()


def build(db):
    from .characters import Characters
    from .reign import Reign

    schema(db)
    game = Reign(legacy=True)
    try:
        from .social import Society
        from .social_data import schema as social_schema

        game.characters = Characters(game, db)
        game.characters.export(db)
        social_schema(db)
        Society(game, db)
        if db.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("人物库引用失效")
    finally:
        game.close()


if __name__ == "__main__":
    with closing(sqlite3.connect(":memory:")) as db:
        build(db)
        tmp = FILE.with_suffix(".new")
        with closing(sqlite3.connect(tmp)) as dest:
            db.backup(dest)
        tmp.replace(FILE)
