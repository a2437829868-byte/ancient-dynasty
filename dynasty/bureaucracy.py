"""官制目录生成器。python -m dynasty.bureaucracy 仅重建静态模板。"""
import csv
import json
import sqlite3
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data"
TEMPLATE = DATA / "offices.db"

SCHEMA = """
PRAGMA foreign_keys=ON;
CREATE TABLE grade(no INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL,
 civil TEXT UNIQUE, military TEXT UNIQUE, monthly_guan INTEGER, annual_shi INTEGER);
CREATE TABLE office(id TEXT PRIMARY KEY, org TEXT, name TEXT, scope TEXT,
 kind TEXT, grade_no INTEGER REFERENCES grade, allowance_pct INTEGER, slots TEXT, note TEXT);
CREATE INDEX by_name ON office(name);
CREATE TABLE power(office TEXT REFERENCES office, action TEXT, PRIMARY KEY(office,action));
CREATE INDEX by_action ON power(action);
CREATE TABLE peerage(name TEXT PRIMARY KEY, precedence TEXT, annual_guan INTEGER);
CREATE TABLE merit(turn INTEGER PRIMARY KEY, name TEXT UNIQUE, annual_guan INTEGER);
CREATE TABLE mode(name TEXT PRIMARY KEY, effective INTEGER, meaning TEXT);
CREATE TABLE origin(name TEXT PRIMARY KEY, best INTEGER REFERENCES grade, worst INTEGER REFERENCES grade, entry TEXT);
CREATE TABLE track(route TEXT, step INTEGER, office TEXT REFERENCES office, PRIMARY KEY(route,step));
CREATE TABLE review(role TEXT, metric TEXT, weight INTEGER, PRIMARY KEY(role,metric));
CREATE TABLE rating(minimum INTEGER PRIMARY KEY, name TEXT, effect TEXT);
CREATE TABLE timing(rule TEXT PRIMARY KEY, years INTEGER);
CREATE TABLE stipend(name TEXT PRIMARY KEY, pct INTEGER);
CREATE TABLE mandate(office TEXT PRIMARY KEY REFERENCES office, peer TEXT REFERENCES peerage,
 territory TEXT, troops TEXT, strength INTEGER, hereditary INTEGER, subordinate_to TEXT REFERENCES office);
CREATE TABLE benefit(actor TEXT REFERENCES person, source TEXT CHECK(source IN ('实封','赏赐')), annual_wen INTEGER NOT NULL
    CHECK(annual_wen>=0), PRIMARY KEY(actor,source));
CREATE TABLE person(id TEXT PRIMARY KEY, grade_no INTEGER REFERENCES grade,
 peer TEXT REFERENCES peerage, merit_turn INTEGER REFERENCES merit);
CREATE TABLE tenure(id INTEGER PRIMARY KEY, actor TEXT REFERENCES person,
 office TEXT REFERENCES office, area TEXT, mode TEXT REFERENCES mode, start INTEGER,
 stop INTEGER, issuer TEXT REFERENCES person, CHECK(stop IS NULL OR stop>=start));
CREATE INDEX tenure_actor ON tenure(actor,stop);
CREATE INDEX tenure_area ON tenure(area,stop);
CREATE TABLE restraint(area TEXT, action TEXT, issuer TEXT REFERENCES person, PRIMARY KEY(area,action));
CREATE VIEW directory AS SELECT o.*,g.name grade, g.monthly_guan,g.annual_shi,
 (SELECT group_concat(action,'、') FROM power WHERE office=o.id) actions
 FROM office o LEFT JOIN grade g ON g.no=o.grade_no;
"""

ROUTES = {
    "清贵": "翰林编修 翰林修撰 中书舍人 翰林学士 中书侍郎 参知政事 同中书门下平章事 中书令",
    "地方": "县主簿 县丞 下县县令 郡丞 下郡太守 转运使 州牧 户部尚书 参知政事",
    "监察": "监察御史 殿中侍御史 侍御史 御史中丞 御史大夫 同中书门下平章事",
    "理财": "度支司主事 度支司员外郎 度支司郎中 转运副使 转运使 户部左侍郎 户部尚书 参知政事",
    "行伍": "士卒 伍长 什长 队正 都头 行伍/校尉 指挥使 都指挥使 军都指挥使 州都督 征西大将军 天下兵马大元帅",
    "禁军": "左羽林卫/校尉 左羽林卫/郎将 左羽林卫/中郎将 左羽林卫/将军 左羽林卫/大将军 殿前都指挥使 枢密使",
    "恩荫": "候补军官 右羽林卫/郎将 行伍/校尉 指挥使 都指挥使 州都督 镇西大将军",
}


def resolve(db, name):
    rows = db.execute("SELECT id FROM office WHERE name=? OR id=?", (name, name)).fetchall()
    if len(rows) != 1:
        raise ValueError(f"官名不存在或重名，请用机构/官名：{name}")
    return rows[0][0]


def build(db):
    db.executescript(SCHEMA)
    civil = "开府仪同三司 特进 光禄大夫 金紫光禄大夫 银青光禄大夫 正议大夫 通议大夫 太中大夫 中散大夫 朝议大夫 朝议郎 承议郎 朝请郎 宣德郎 给事郎 承奉郎 儒林郎 将仕郎"
    military = "天策上将 骠骑大将军 辅国大将军 镇军大将军 冠军大将军 云麾将军 忠武将军 壮武将军 宣威将军 明威将军 昭武校尉 振威校尉 致果校尉 翊麾校尉 宣节校尉 御侮校尉 仁勇校尉 陪戎校尉"
    names = [p + n + "品" for n in "一二三四五六七八九" for p in "正从"]
    pay = [300,240,190,150,120,95,75,60,48,38,30,24,18,15,12,10,8,6]
    rice = [1200,1000,800,650,500,400,320,260,200,160,130,100,80,65,50,40,30,24]
    db.executemany("INSERT INTO grade VALUES(?,?,?,?,?,?)",
                   zip(range(1,19), names, civil.split(), military.split(), pay, rice, strict=True))
    with (DATA / "offices.csv").open(encoding="utf-8") as stream:
        for r in csv.DictReader(stream):
            actions = r.pop("actions")
            r["grade_no"] = r["grade_no"] or None
            db.execute("INSERT INTO office VALUES(:id,:org,:name,:scope,:kind,:grade_no,:allowance_pct,:slots,:note)", r)
            db.executemany("INSERT INTO power VALUES(?,?)",
                           [(r["id"], a) for a in actions.split("|") if a])
    db.executemany("INSERT INTO peerage VALUES(?,?,?)", zip(
        "亲王 公 侯 伯 子 男".split(), "超品 超品 正二品 正三品 正四品 正五品".split(),
        [6000,3000,1500,800,400,200]))
    merits = "武骑尉 云骑尉 飞骑尉 骁骑尉 骑都尉 上骑都尉 轻车都尉 上轻车都尉 护军 上护军 柱国 上柱国"
    db.executemany("INSERT INTO merit VALUES(?,?,?)",
                   [(i, n, 12*i) for i,n in enumerate(merits.split(), 1)])
    modes = {"实授":"正式到任","领":"兼领正职","兼":"兼任","权":"代理",
             "行":"高资低任","守":"低资高任","知":"主持","判":"以他官主持",
             "督":"仅督察","遥领":"名义","待阙":"未到任","丁忧":"离任守制","致仕":"退休"}
    db.executemany("INSERT INTO mode VALUES(?,?,?)",
                   [(n, int(n not in ("遥领","待阙","丁忧","致仕")), v) for n,v in modes.items()])
    db.executemany("INSERT INTO origin VALUES(?,?,?,?)", [
        ("状元",12,12,"翰林修撰"),("榜眼",13,13,"翰林编修"),("探花",13,13,"翰林编修"),
        ("二甲进士",13,15,None),("三甲进士",14,17,None),("举人候补",17,18,None),
        ("荫补",None,None,"按恩荫资格"),("吏员出职",18,18,None),("技术特授",13,18,None),
        ("武举",None,None,"武选"),("行伍",None,None,"士卒")])
    for route, path in ROUTES.items():
        db.executemany("INSERT INTO track VALUES(?,?,?)",
                       [(route, i, resolve(db, n)) for i,n in enumerate(path.split(), 1)])
    for role, labels, weights in [
        ("太守","财政 民生 治安司法 农业产业 灾荒 行政 廉洁",[20,20,15,15,10,10,10]),
        ("武将","任务 战绩 保存 军纪 训练 后勤 军报",[30,20,15,10,10,10,5]),
        ("任用","政绩 资历 专业 举荐 信任 集团 声誉",[25,15,15,15,15,10,5])]:
        db.executemany("INSERT INTO review VALUES(?,?,?)",
                       [(role,k,v) for k,v in zip(labels.split(),weights,strict=True)])
    db.executemany("INSERT INTO rating VALUES(?,?,?)", zip(
        [95,90,85,75,65,55,45,30,0], "上上 上中 上下 中上 中中 中下 下上 下中 下下".split(),
        "申请破格 优先升迁 加速积资 正常积资 留任 延缓升迁 降低优先级 降调审查 罢免审查".split()))
    db.executemany("INSERT INTO timing VALUES(?,?)", [("考课",1),("任期",3),("磨勘",6)])
    db.executemany("INSERT INTO stipend VALUES(?,?)", [("苦寒边地",30),("战时统兵",50)])
    frontier = json.loads((DATA / "zhonghua.json").read_text(encoding="utf8"))["frontier"]
    db.execute("INSERT INTO mandate VALUES(?,?,?,?,?,?,?)",
               (resolve(db, frontier["governor"]), frontier["title"], frontier["province"],
                frontier["force"], frontier["strength"], frontier["hereditary"],
                resolve(db, "皇帝") if frontier["court_supervision"] else None))
    for flag, rights in [("local_appointments", ["任免地方官"]),
                         ("military_command", ["统领西凉铁骑", "指挥州军"])]:
        if not frontier[flag]:
            db.executemany("DELETE FROM power WHERE office='封王/西凉王' AND action=?",
                           [(right,) for right in rights])
    db.commit()


def connect():
    db = sqlite3.connect(":memory:")
    with sqlite3.connect(TEMPLATE.as_uri() + "?mode=ro", uri=True) as src:
        src.backup(db)
    db.execute("PRAGMA foreign_keys=ON")
    db.row_factory = sqlite3.Row
    return db


if __name__ == "__main__":
    with sqlite3.connect(":memory:") as source:
        build(source)
        target = TEMPLATE.with_suffix(".new")
        with sqlite3.connect(target) as destination:
            source.backup(destination)
        destination.close()
        target.replace(TEMPLATE)
