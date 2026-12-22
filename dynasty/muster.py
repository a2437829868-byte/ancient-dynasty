"""按军制配置和现有官制、州郡开局重建 SQLite 模板。"""
import json
import sqlite3
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

from .atlas import areas, UNITS
from .bureaucracy import DATA, connect
from .scenario import load

TEMPLATE = DATA / "military.db"


def populate(db):
    db.executescript((DATA / "military.sql").read_text(encoding="utf8"))
    cfg = json.loads((DATA / "military.json").read_text(encoding="utf8"))
    scenario = load()
    regions = {r["name"]: r for r in areas(scenario) if r["level"] == "郡"}
    from contextlib import closing
    with closing(connect()) as civil:
        posts = civil.execute("""SELECT id,grade,monthly_guan*12000,annual_shi,allowance_pct
            FROM directory WHERE kind IN ('武','文武','差遣','君主','特封') ORDER BY id""").fetchall()
    db.executemany("INSERT INTO post VALUES(?,?,?,?,?)", posts)

    def rows(key):
        return cfg[key][1:]

    def insert(table, *values):
        db.execute(f"INSERT INTO {table} VALUES({','.join('?' for _ in values)})", values)

    for r in regions.values():
        insert("area", r["id"], r["name"], r["province"], r["population"],
               r["population"] // 100, r["geography"])
        for product, amount in r["annual"].items():
            insert("resource", r["id"], product, amount, UNITS[product])
    for key, table in [("echelons","echelon"), ("budget","budget")]:
        for row in rows(key):
            if row[0] != "合计":
                insert(table, *row)
    for action, *rules in rows("powers"):
        for role, rule in zip(cfg["powers"][0][1:], rules, strict=True):
            insert("command_rule", action, role, rule)
    for name, amount, _ in rows("pay"):
        insert("pay", name, int(amount) * 1000)
    for key, table in [("bonus","premium"), ("rates","parameter"), ("horse_stock","horse_stock")]:
        for name, value in cfg[key].items():
            insert(table, name, value)
    for name, ratio, price, desc in rows("horse_types"):
        insert("horse_grade", name, int(ratio.rstrip("%")), price, desc)
    for name, price, years in rows("gear"):
        insert("equipment", name, int(Decimal(price)*1000), int(years) if years.isdigit() else None)
    categories = {arm: k for k, arms in cfg["classes"].items() for arm in arms}
    for name, kit, purpose, cost in rows("arms"):
        insert("arm", name, categories[name], kit, purpose, cost)
    for role, count in [("队正",40),("队副",40),("都头",20),("副都头",20),
                        ("校尉",4),("副校尉",4),("指挥使",1),("指挥同知",1)]:
        insert("officer_scale", "行伍/"+role, count)

    # 特殊番号是母军内部的一组营，不另立兵额。
    special = defaultdict(list)

    def detach(name, alias, kind, mission, parents, count, site=None):
        insert("detachment", name, alias, kind, mission)
        amount, rest = divmod(int(count), len(parents)*500)
        if rest:
            raise ValueError(name)
        for parent in parents:
            special[parent].extend([(name, site, kind)] * amount)

    def pair(name):
        return ["左"+name, "右"+name]

    for name, count, src, task in rows("watches"):
        detach(name, None, "殿前六直", task, pair(src), count)
    for src, name, alias, count, site, task in rows("cavalry"):
        detach(name, alias, "西凉铁骑", task, [src], count, site)
    for name, src, count, task in rows("honors"):
        detach(name, None, "精锐", task, pair(src) if src == "羽林卫" else [src], count)

    mounted = Counter({k: n//500 for k,n in cfg["mounted"].items()})
    for name, arm in cfg["specialty"].items():
        if arm in mounted:
            mounted[arm] -= sum(1 for units in special.values() for tag,_,_ in units if tag == name)
    cursor = Counter()
    branch_pay = {"禁军":"禁军","中央军":"中央野战军","边军":"边防军","郡兵":"地方郡兵","水师":"水师"}

    def form(name, branch, count, registry, commander, mission, sites, mix, base=None):
        uid = "军/" + name
        n = int(count)
        if sum(mix)*500 != n or n % (len(sites)*500):
            raise ValueError(f"{name} 兵额不符")
        insert("unit", uid, name, branch, n, registry, commander, mission, base or "、".join(sites))
        db.execute("INSERT INTO service(unit) VALUES(?)", (uid,))
        for dimension in "帝国认同 皇室忠诚 皇帝忠诚 主将依附 饷源依赖 地方认同 传统认同 派系倾向".split():
            insert("allegiance", uid, dimension, None)
        slots = Counter({s: n//(500*len(sites)) for s in sites})
        remaining = dict(zip(cfg["quotas"][0][1:], mix, strict=True))
        parts = []
        for tag, site, kind in special.pop(name, []):
            arm = cfg["specialty"][tag]
            remaining[categories[arm]] -= 1
            slot = site or sites[0]
            slots[slot] -= 1
            parts.append((slot,arm,tag,kind))
        if min(remaining.values()) < 0 or min(slots.values()) < 0:
            raise ValueError(f"{name} 荣誉营超额")
        # 每郡、每军只分配一次兵种余额；多郡交错分配，避免骑兵全部集中一地。
        for cat, amount in remaining.items():
            choices = cfg["classes"][cat]
            for _ in range(amount):
                if cat == "骑兵":
                    arm = max(mounted, key=mounted.get)
                    mounted[arm] -= 1
                else:
                    arm = choices[cursor[cat] % len(choices)]
                    cursor[cat] += 1
                slot = max(slots, key=slots.get)
                slots[slot] -= 1
                parts.append((slot,arm,None,None))
        for i,(site,arm,tag,kind) in enumerate(parts):
            rate = kind if kind in ("殿前六直","西凉铁骑") else branch_pay[branch]
            duty = ("城防","巡防","武备","辎重工役")[i%4] if branch=="郡兵" else mission
            insert("battalion", f"{uid}/{i+1:02}", uid, regions[site]["id"], 500, arm, tag, rate, duty)
        if branch == "水师":
            for ship, total in cfg["ships"].items():
                insert("vessel", uid, ship, total//len(rows("fleets")))

    for name,n,base,duty in rows("guards"):
        site = base if base in regions else "京兆郡"
        form(name,"禁军",n,name,name+"/上将军",duty,[site],cfg["mix"][name[1:]],base)
    for key, branch in [("field","中央军"),("border","边军"),("fleets","水师")]:
        for name,n,*extra,state,sites,duty in rows(key):
            sites = sites.split("、")
            if any(regions[s]["province"] != state for s in sites):
                raise ValueError(name)
            registry = extra[0]+"都督府" if extra else state+"都督府"
            if state == "凉州":
                registry = "西凉王府"
            if branch == "水师":
                registry = "水师"
            form(name,branch,n,registry,"行伍/军都指挥使",duty,sites,cfg["mix"].get(name,cfg["mix"][branch]))
    reinforced = {r[1] for r in rows("reinforcements")}
    index = 0
    for site,region in regions.items():
        groups = 2 if site in reinforced else 1
        mix = [0,0,0,0,0,0]
        for _ in range(groups):
            mix[1] += 2
            mix[2] += 1
            mix[5] += 1
            # 每十五个指挥中四个设重步，轮换挤占普通、弓弩和辅助名额。
            replace = {0:1,4:1,8:2,12:5}.get(index % 15)
            if replace:
                mix[replace] -= 1
                mix[0] += 1
            index += 1
        form(site+"兵","郡兵",2000*groups,site+"都尉府","郡军府/郡都尉",
             "守城与治安",[site],mix)
    if special or any(mounted.values()):
        raise ValueError("荣誉营或骑兵定额未闭合")
    verify(db,cfg,scenario)
    db.commit()


def verify(db, cfg, scenario):
    def check(actual, expected):
        if actual != expected:
            raise ValueError(f"军籍不符 {actual} != {expected}")

    for p,pop,*counts,total,_,reserve in cfg["provinces"][1:]:
        where, args = ("",()) if p=="全国" else (" WHERE province=?", (p,))
        check(db.execute("SELECT sum(population),sum(regular),sum(reserve) FROM garrison"+where,
                         args).fetchone(), (int(pop),int(total),int(reserve)))
        groups = Counter(dict(db.execute("SELECT branch,sum(strength) FROM roster"+where+
                                         " GROUP BY branch", args)))
        check([groups[k] for k in cfg["provinces"][0][2:7]], list(map(int, counts)))
    for branch,*sizes in cfg["quotas"][1:-1]:
        counts = Counter(dict(db.execute("SELECT category,sum(strength) FROM roster WHERE branch=? "
                                         "GROUP BY category", (branch,))))
        check([counts[k] for k in cfg["quotas"][0][1:]], [int(x)*10000 for x in sizes])
    for name,grade,month,rice in cfg["officers"][1:]:
        check(db.execute("SELECT grade,annual_wen,rice_shi FROM post WHERE id=?",
                         ("行伍/"+name,)).fetchone(), (grade,int(month)*12000,int(rice)))
    check(db.execute("SELECT sum(strength) FROM battalion WHERE pay_class='西凉铁骑'").fetchone()[0],
          scenario["frontier"]["strength"])
    check(db.execute("SELECT count(*) FROM garrison WHERE non_serving<reserve_left").fetchone()[0],0)
    check(db.execute("SELECT sum(ships) FROM vessel").fetchone()[0],1720)
    check(db.execute("SELECT sum(strength) FROM battalion WHERE pay_class='殿前六直'").fetchone()[0],6000)
    check(db.execute("SELECT count(*) FROM battalion").fetchone()[0],1800)
    check(db.execute("SELECT sum(share_pct) FROM horse_grade").fetchone()[0],100)
    check(db.execute("SELECT count(*) FROM unit u WHERE establishment != "
                     "(SELECT sum(strength) FROM battalion WHERE unit=u.id)").fetchone()[0],0)
    check(db.execute("PRAGMA foreign_key_check").fetchall(), [])


def rebuild():
    with TemporaryDirectory(dir=DATA) as tmp:
        path = Path(tmp) / TEMPLATE.name
        db = sqlite3.connect(path)
        try:
            populate(db)
        finally:
            db.close()
        path.replace(TEMPLATE)


if __name__ == "__main__":
    rebuild()
