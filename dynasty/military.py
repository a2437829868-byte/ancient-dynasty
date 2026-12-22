"""军籍查询、军令占用与府兵动员。正式命令从 Government 取得当日权限。"""
import argparse
import json
import sqlite3
from contextlib import closing
from collections import Counter

from .authority import Government
from .muster import TEMPLATE


def connect():
    db = sqlite3.connect(":memory:")
    with closing(sqlite3.connect(TEMPLATE.as_uri()+"?mode=ro", uri=True)) as source:
        source.backup(db)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    return db


class Military:
    def __init__(self, government=None):
        self.gov = government or Government()
        if hasattr(self.gov, "_muster"):
            raise ValueError("同一政府不能重复初始化军籍")
        self.db = connect()
        self.gov._muster = self.db
        self.units = {r["name"]:r for r in self.db.execute("SELECT * FROM unit")}
        self.sites = {r["name"]:r["id"] for r in self.db.execute("SELECT * FROM area")}
        for r in self.units.values():
            self.gov.levels[r["id"]] = "军"
        self.gov.military_scopes = {r["id"]:r["province"] for r in self.db.execute(
            "SELECT DISTINCT unit id,province FROM roster WHERE branch='边军'")}
        self.alias = {r["alias"]:r["name"] for r in self.db.execute(
            "SELECT * FROM detachment WHERE alias IS NOT NULL")}

    def area(self, key):
        code = self.sites.get(key, key)
        if code not in self.sites.values():
            raise KeyError(key)
        return code

    def district(self, key):
        code = self.area(key)
        result = dict(self.db.execute("SELECT * FROM garrison JOIN supply USING(id) WHERE id=?",
                                      (code,)).fetchone())
        result["resources"] = [dict(r) for r in self.db.execute(
            "SELECT product,annual,unit FROM resource WHERE area=?", (code,))]
        result["units"] = dict(self.db.execute(
            "SELECT banner,sum(strength) FROM roster WHERE area=? GROUP BY banner",(code,)))
        return result

    def target(self, key):
        name = self.alias.get(key, key)
        if name.startswith("军/"):
            name = name[2:]
        if name in self.units:
            clause, value = "unit", self.units[name]["id"]
        elif name in ("西凉铁骑","殿前六直"):
            clause, value = "pay_class", name
        else:
            clause, value = "special", name
        rows = self.db.execute(f"SELECT * FROM roster WHERE {clause}=? ORDER BY id", (value,)).fetchall()
        if not rows:
            raise KeyError(key)
        return name, rows

    def summary(self, key):
        name, rows = self.target(key)
        result = {"name":name,"strength":sum(r["strength"] for r in rows),
                  "free":sum(r["strength"] for r in rows if r["order_id"] is None)}
        for field in ("banner","area_name","arm","special","commander","duty_commander","registry"):
            counts = Counter()
            for r in rows:
                if r[field]:
                    counts[r[field]] += r["strength"]
            result[field] = dict(counts)
        return result

    def command_posts(self, actor, key):
        """实际任命与军籍关联。日常管理不等同获准出征。"""
        _, rows = self.target(key)
        posts = set()
        if not actor:
            return []
        for r in rows:
            post = r["duty_commander"]
            scope = {"郡兵":r["area"], "禁军":"全国"}.get(r["branch"],r["unit"])
            if r["pay_class"]=="西凉铁骑":
                scope = r["province"]
            for t in self.gov._active(actor=actor, area=scope):
                if t["office"] == post and t["mode"] != "督":
                    posts.add(post)
        return sorted(posts)

    def salary(self, banner, arm, rank="士卒", *, campaign=False, special=None):
        """单名士兵应得年饷，按真实在编组合取档。入品军官用 Government.compensation。"""
        if rank not in ("士卒","伍长","什长"):
            raise ValueError("入品军官走官俸")
        r = self.db.execute("SELECT * FROM roster WHERE banner=? AND arm=? AND special IS ? LIMIT 1",
                            (banner,arm,self.alias.get(special,special))).fetchone()
        if not r:
            raise ValueError("无此兵种及番号组合")
        rates = dict(self.db.execute("SELECT * FROM pay"))
        bonus = dict(self.db.execute("SELECT * FROM premium"))
        pct = bonus.get(rank,0)
        if r["category"]=="骑兵":
            pct += bonus["具装重骑" if arm=="具装重骑" else "骑兵"]
        if arm=="工程兵":
            pct += bonus[arm]
        if special and r["pay_class"] not in ("殿前六直","西凉铁骑"):
            pct += bonus["精锐"]
        if campaign:
            pct += bonus["出征"]
        return rates[r["pay_class"]] * (100+pct) // 100

    def provision(self, key):
        """军马替补、草料需求仅按本地骑兵编制试算，不擅分全国备用和驮运马。"""
        district = self.district(key)
        rates = dict(self.db.execute("SELECT * FROM parameter"))
        horses = district["horses"]
        share = self.db.execute("SELECT sum(share_pct) FROM horse_grade WHERE name IN "
                                "('神骏','上等战马','普通战马')").fetchone()[0]
        return dict(horse_candidates=district["horse_output"]*share//100,
                    replacement=horses*rates["战马损耗百分比"]//100,
                    forage_kg=horses*rates["草料克"]*365//1000,
                    feed_kg=horses*rates["精料克"]*365//1000,
                    local_forage_kg=district["forage_t"]*1000)

    def needs(self):
        """常备军和平年预算口径。编制估算不直接扣财政。"""
        db = self.db
        rates = dict(db.execute("SELECT * FROM parameter"))
        regular = db.execute("SELECT sum(strength) FROM battalion").fetchone()[0]
        horses = db.execute("SELECT sum(heads) FROM horse_stock").fetchone()[0]
        scale = db.execute("""SELECT sum(per_command),sum(per_command*annual_wen),
            sum(per_command*rice_shi) FROM payroll_basis""").fetchone()
        return dict(regular=regular, mounts=horses,
                    ration_kg=regular*rates["口粮克"]*365//1000,
                    horse_feed_kg=horses*rates["精料克"]*365//1000,
                    fodder_kg=horses*rates["草料克"]*365//1000,
                    officers=regular//2000*scale[0],
                    officer_base_wen=regular//2000*scale[1],
                    officer_rice_shi=regular//2000*scale[2],
                    budget_wan_guan=db.execute("SELECT sum(wan_guan) FROM budget").fetchone()[0])

    def _court(self, actor):
        return self.gov.can(actor, "批准调兵", "全国")

    def authorize(self, issuer, actor, key, destination, until):
        """一次性敕令，绑定人物、番号、目的郡和失效日。"""
        if not self._court(issuer):
            raise PermissionError("须朝廷批准")
        if type(until) is not int or until <= self.gov.day:
            raise ValueError("期限无效")
        name, _ = self.target(key)
        if not self.gov.db.execute("SELECT 1 FROM person WHERE id=?", (actor,)).fetchone():
            raise KeyError(actor)
        with self.db:
            return self.db.execute("""INSERT INTO decree(issuer,actor,target,destination,until_day)
                VALUES(?,?,?,?,?)""",(issuer,actor,name,self.area(destination),until)).lastrowid

    def _role(self, actor, row, destination, edict):
        g = self.gov
        source = row["province"]
        local = source == destination.split("/")[0]
        region = row["area"]
        branch = row["branch"]
        if self._court(actor):
            return "批准调兵"
        liang = source == g.mandate["territory"] and branch in ("边军","郡兵")
        if liang:
            right = "统领西凉铁骑" if row["pay_class"]=="西凉铁骑" else "指挥州军"
            if g.db.execute("SELECT 1 FROM restraint WHERE area=? AND action=?",
                            (source,right)).fetchone():
                raise PermissionError("凉州节制令生效")
        if edict and g.can(actor, "奉诏调兵", "全国"):
            return "奉诏调兵"
        if not local and not edict:
            raise PermissionError("跨州须奉诏")
        if liang and g.can(actor,right,region):
            return right
        if row["pay_class"] == "西凉铁骑":
            raise PermissionError("西凉铁骑由王府直辖")
        if branch == "郡兵":
            if g.can(actor,"统辖郡兵",region) and (region==destination or edict):
                return "统辖郡兵"
        elif branch == "禁军":
            if row["pay_class"]=="殿前六直":
                if g.can(actor,"调配御前宿卫","全国") and (destination=="直隶/1" or edict):
                    return "调配御前宿卫"
            elif edict and g.can(actor,"统领"+row["banner"],"全国"):
                return "奉诏统领本卫"
        elif branch == "边军" and g.can(actor,"统领驻军",source) and edict:
            return "奉诏统领驻军"
        if edict and branch in ("边军","中央军","水师") and g.can(actor,"指挥全军",row["unit"]):
            return "奉诏指挥本军"
        if edict and g.can(actor,"指挥战区",row["unit"]):
            return "奉诏指挥战区"
        raise PermissionError("缺少所部指挥权限或对应敕令")

    def _plan(self, actor, key, destination, decree, remaining):
        """只读审查。先判权再报告占用冲突。"""
        name, units = self.target(key)
        dest = self.area(destination)
        if decree is not None:
            valid = self.db.execute("""SELECT * FROM decree WHERE id=? AND actor=? AND target=?
                AND destination=? AND until_day>? AND used=0""",
                (decree, actor, name, dest, self.gov.day)).fetchone()
            if not valid or not self._court(valid["issuer"]):
                raise PermissionError("敕令无效、已用或不匹配")
        free = [r for r in units if r["order_id"] is None]
        check = free if remaining and free else units
        reasons = {self._role(actor,r,dest,decree is not None) for r in check}
        if not free or (not remaining and len(free)!=len(units)):
            raise ValueError("兵员已占用")
        return name, dest, free, sorted(reasons)

    def preview(self, actor, key, destination, *, decree=None, remaining=False):
        """供玩家菜单和 AI 读取，不消耗敕令，不发布命令。"""
        try:
            name,dest,free,reasons = self._plan(actor,key,destination,decree,remaining)
        except (PermissionError, ValueError, KeyError) as exc:
            return {"allowed":False, "reason":str(exc)}
        return dict(allowed=True, target=name, destination=dest, authority=reasons,
                    strength=sum(r["strength"] for r in free))

    def dispatch(self, actor, key, destination, *, decree=None, remaining=False):
        """签发军令并占用在籍营。没有行军模拟，不改驻地。"""
        name,dest,free,reasons = self._plan(actor,key,destination,decree,remaining)
        with self.db:
            order = self.db.execute("""INSERT INTO orders(actor,target,destination,day,authority,decree)
                VALUES(?,?,?,?,?,?)""", (actor,name,dest,self.gov.day,"、".join(sorted(reasons)),decree)).lastrowid
            self.db.executemany("INSERT INTO assigned VALUES(?,?)", [(r["id"],order) for r in free])
            if decree is not None:
                self.db.execute("UPDATE decree SET used=1 WHERE id=?", (decree,))
        return order

    def close_order(self, actor, order):
        r = self.db.execute("SELECT * FROM orders WHERE id=? AND closed_day IS NULL", (order,)).fetchone()
        if not r:
            raise ValueError("没有该在执行军令")
        if not self._court(actor):
            if r["actor"] != actor:
                raise PermissionError("非签发人")
            for row in self.db.execute("SELECT * FROM roster WHERE order_id=?", (order,)):
                self._role(actor,row,r["destination"],r["decree"] is not None)
        with self.db:
            self.db.execute("UPDATE orders SET closed_day=? WHERE id=?", (self.gov.day,order))

    def _can_muster(self, actor, code):
        if self._court(actor):
            return
        if not self.gov.can(actor, "指挥州军", code):
            raise PermissionError("无本地动员权")

    def mobilize(self, actor, area, people, *, ready):
        """ready 为上游提供的本郡总可保障名额，已在役人数也占用名额。"""
        code = self.area(area)
        self._can_muster(actor, code)
        if type(people) is not int or people<=0 or type(ready) is not int:
            raise ValueError("须提供正整数兵额和整数保障上限")
        r = self.district(code)
        if people > min(r["reserve_left"],ready-r["called"],r["non_serving"]):
            raise ValueError("府兵名额或保障不足")
        with self.db:
            return self.db.execute("INSERT INTO callup(actor,area,people,day) VALUES(?,?,?,?)",
                                   (actor,code,people,self.gov.day)).lastrowid

    def demobilize(self, actor, callup):
        row = self.db.execute("SELECT * FROM callup WHERE id=? AND released_day IS NULL",
                              (callup,)).fetchone()
        if not row:
            raise ValueError("无在役征召")
        self._can_muster(actor,row["area"])
        with self.db:
            self.db.execute("UPDATE callup SET released_day=? WHERE id=?", (self.gov.day,callup))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--unit", help="军、卫、水师、郡兵或特殊番号")
    group.add_argument("--area", help="郡名或编号")
    group.add_argument("--province", help="州名或全国")
    group.add_argument("--needs", action="store_true")
    args = p.parse_args()
    m = Military()
    try:
        if args.unit:
            result = m.summary(args.unit)
        elif args.area:
            result = m.district(args.area)
            result["mounts"] = m.provision(args.area)
        elif args.province:
            result = [dict(r) for r in m.db.execute("SELECT * FROM province_summary")
                      if args.province in ("全国",r["province"])]
            if not result:
                raise KeyError(args.province)
        else:
            result = m.needs()
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except KeyError as error:
        p.error(f"未知番号或辖区 {error}")
    finally:
        m.db.close()
        m.gov.db.close()


if __name__ == "__main__":
    main()
