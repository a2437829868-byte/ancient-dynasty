"""中华帝国经济、财政与实物收支。"""

import argparse
import json
import sqlite3
from contextlib import closing
from functools import wraps
from inspect import signature

from .endowment import GRAIN, SHI, TEMPLATE, allocate
from .military import Military


def positive(n):
    if type(n) is not int or n <= 0:
        raise ValueError("数量必须为正整数")
    return n


def command(fn):
    """成功命令按原参数幂等。命令、占用和分录一并回滚。"""
    sig = signature(fn)

    @wraps(fn)
    def run(self, cmd, actor, *args, **kwargs):
        if not isinstance(cmd, str) or not cmd.strip() or not isinstance(actor, str) or not actor:
            raise ValueError("须提供命令号与执行人")
        bound = sig.bind(self, cmd, actor, *args, **kwargs)
        bound.apply_defaults()
        params = {k: v for k, v in bound.arguments.items() if k not in ("self", "cmd", "actor")}
        details = json.dumps(params, ensure_ascii=False, sort_keys=True)
        with self.db:
            row = self.db.execute(
                "SELECT actor,kind,details FROM journal WHERE id=?", (cmd,)
            ).fetchone()
            if row:
                if tuple(row) != (actor, fn.__name__, details):
                    raise ValueError("命令号冲突")
                return cmd
            self.db.execute(
                "INSERT INTO journal VALUES(?,?,?,?,?)",
                (cmd, self.gov.day, actor, fn.__name__, details),
            )
            fn(self, cmd, actor, *args, **kwargs)
        return cmd

    return run


class Economy:
    def __init__(self, military=None):
        self.m = military or Military()
        self.gov = self.m.gov
        if hasattr(self.gov, "_economy"):
            raise ValueError("同一政府不能重复初始化经济库")
        self.db = sqlite3.connect(":memory:")
        with closing(sqlite3.connect(TEMPLATE.as_uri() + "?mode=ro", uri=True)) as src:
            src.backup(self.db)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        self.gov._economy = self.db

    def _one(self, sql, *args):
        row = self.db.execute(sql, args).fetchone()
        if row is None:
            raise KeyError(args)
        return row

    def _require(self, actor, area, *actions):
        if self.gov.can(actor, "裁定国政", "全国"):
            return
        if not set(actions).intersection(self.gov.powers(actor, area)):
            raise PermissionError(f"{actor} 无权在 {area} 执行此命令")

    def balance(self, account, asset="文"):
        row = self.db.execute(
            "SELECT qty FROM balance WHERE account=? AND asset=?", (account, asset)
        ).fetchone()
        return row[0] if row else 0

    def _move(self, cmd, src, dest, asset, qty):
        positive(qty)
        if not src.startswith("转换/"):
            result = self.db.execute(
                """UPDATE balance SET qty=qty-?
                WHERE account=? AND asset=? AND qty>=?""",
                (qty, src, asset, qty),
            )
            if not result.rowcount:
                raise ValueError(f"{src} 的 {asset} 不足")
        self.db.execute(
            """INSERT INTO balance VALUES(?,?,?) ON CONFLICT(account,asset)
                        DO UPDATE SET qty=qty+excluded.qty""",
            (dest, asset, qty),
        )
        self.db.execute(
            "INSERT INTO movement(cmd,source,dest,asset,qty) VALUES(?,?,?,?,?)",
            (cmd, src, dest, asset, qty),
        )

    def district(self, key):
        code = self.m.area(key)
        result = self.m.district(code)
        result.update(self._one("SELECT * FROM district WHERE id=?", code))
        for table, col, amount in [("land", "owner", "mu"), ("cohort", "kind", "people")]:
            result[table] = dict(
                self.db.execute(f"SELECT {col},{amount} FROM {table} WHERE area=?", (code,))
            )
        result["assessment"] = [
            dict(r) for r in self.db.execute("SELECT * FROM assessment WHERE area=?", (code,))
        ]
        result["warehouse_g"] = self.balance("官仓/" + code, "仓粮")
        result["civilian_kg"] = result["non_serving"] * 240
        result["army_kg"] = (result["regular"] + result["called"]) * result["ration_g"] * 365 // 1000
        result["net_kg"] = result["grain_t"] * 800 - result["civilian_kg"] - result["army_kg"]
        result["mounts"] = self.m.provision(code)
        return result

    def report(self, province="全国"):
        rows = [
            dict(r)
            for r in self.db.execute("SELECT * FROM provincial")
            if province in ("全国", r["province"])
        ]
        if not rows:
            raise KeyError(province)
        result = {k: sum(r[k] for r in rows) for k in ("population", "regular", "grain_t", "net_kg")}
        called = self.m.db.execute(
            """SELECT sum(called) FROM garrison
            WHERE province=? OR ?='全国'""",
            (province, province),
        ).fetchone()[0]
        result["called"] = called
        ration = self._one("SELECT ration_g FROM district LIMIT 1")[0]
        result["net_kg"] -= called * (ration * 365 // 1000 - 240)
        if province == "全国":
            need = self.m.needs()
            result["after_feed_kg"] = result["net_kg"] - need["horse_feed_kg"]
            result["military"] = need
            fiscal = {r["side"]: dict(r) for r in self.db.execute("SELECT * FROM fiscal")}
            result["budget"] = fiscal
            result["surplus"] = {
                k: fiscal["收入"][k] - fiscal["支出"][k] for k in ("wen", "grain_g", "equivalent_wen")
            }
        return result

    def split(self, key, tax, qty):
        code = self.m.area(key)
        province = code.split("/")[0]
        positive(qty)
        rule = self.db.execute(
            "SELECT royal_pct FROM exception WHERE province=? AND tax=?", (province, tax)
        ).fetchone()
        if rule:
            accounts = ["国库", "王府"]
            weights = [100 - rule[0], rule[0]]
        else:
            accounts = ["国库", "州库/" + province, "郡库/" + code, "县乡/" + code]
            weights = self._one("SELECT central,province,prefecture,local FROM tax WHERE name=?", tax)
            if weights[0] is None:
                raise ValueError("分税比例尚未确定")
        return {a: n for a, n in zip(accounts, allocate(qty, weights)) if n}

    def _tax(self, cmd, code, tax, payer, wen):
        if wen:
            for target, qty in self.split(code, tax, wen).items():
                self._move(cmd, payer, target, "文", qty)

    @command
    def collect(self, cmd, actor, area, tax, season):
        code = self.m.area(area)
        self._require(actor, code, "督征郡税", "治理州政", "治理首都", "主持财政预算")
        if season not in ("夏", "秋"):
            raise ValueError("仅夏、秋两征")
        year = self.gov.day // 365
        if year:
            raise ValueError("仅已装载开局年度税基")
        row = self._one("SELECT * FROM assessment WHERE area=? AND tax=?", code, tax)
        try:
            self.db.execute("INSERT INTO collected VALUES(?,?,?,?,?)", (year, code, tax, season, cmd))
        except sqlite3.IntegrityError as exc:
            raise ValueError("本季已经征收") from exc

        def part(n):
            return n // 2 if season == "夏" else n - n // 2

        payer = "民户/" + code
        self._tax(cmd, code, tax, payer, part(row["wen"]))
        grain = part(row["grain_g"])
        if grain:
            crops = [(p, self.balance(payer, p)) for p in GRAIN]
            if sum(q for _, q in crops) < grain:
                raise ValueError("税粮不足")
            for (crop, _), qty in zip(crops, allocate(grain, [q for _, q in crops])):
                if qty:
                    self._move(cmd, payer, "折粮/" + code, crop, qty)
            for owner, qty in self.split(code, tax, grain).items():
                self._move(cmd, "转换/折粮", owner, "仓粮", qty)

    @command
    def release(self, cmd, actor, area, shi, purpose="赈济"):
        code = self.m.area(area)
        if purpose == "赈济":
            self._require(actor, code, "调粮", "常平赈济")
        elif purpose == "军粮":
            self._require(actor, code, "调粮")
        else:
            raise ValueError("不明支出")
        self._move(cmd, "官仓/" + code, purpose + "/" + code, "仓粮", positive(shi) * SHI)

    @command
    def allocate(self, cmd, actor, area, wen=0, shi=0, source="国库"):
        code = self.m.area(area)
        if source == "王府" and code.startswith("凉州/"):
            if shi:
                self._require(actor, code, "调粮")
            self._require(actor, code, "治理州政")
        elif source == "国库":
            self._require(actor, "全国", "主办财政支出", "主持财政预算")
        else:
            raise PermissionError("不得跨区动用王府公帑")
        if any(type(v) is not int or v < 0 for v in (wen, shi)) or not (wen or shi):
            raise ValueError("拨款数额无效")
        if wen:
            dest = "王府" if source == "国库" and code.startswith("凉州/") else "郡库/" + code
            self._move(cmd, source, dest, "文", wen)
        if shi:
            self._move(cmd, source, "官仓/" + code, "仓粮", shi * SHI)

    def _issued(self, cmd, subject):
        period = self.gov.day // 365 * 12 + self.gov.day % 365 * 12 // 365
        try:
            self.db.execute("INSERT INTO issued VALUES(?,?,?)", (period, subject, cmd))
        except sqlite3.IntegrityError as exc:
            raise ValueError("本月已有发放记录") from exc
        return period % 12

    @command
    def stipend(self, cmd, actor, person):
        self._require(actor, "全国", "主持国库出纳", "主办财政支出")
        pay = self.gov.compensation(person)
        if not self.gov._active(actor=person):
            raise ValueError("无有效任职")
        month = self._issued(cmd, "官俸/" + person)
        for asset, total in [("文", pay["total_wen"]), ("仓粮", pay["rice_shi"] * SHI)]:
            qty = total * (month + 1) // 12 - total * month // 12
            if qty:
                self._move(cmd, "国库", "私产/" + person, asset, qty)

    @command
    def supply(self, cmd, actor, unit):
        """按实营发三十日口粮，优先使用已拨军粮。"""
        _, rows = self.m.target(unit)
        for r in rows:
            area = r["area"]
            if r["pay_class"] == "西凉铁骑":
                self._require(actor, area, "统领西凉铁骑")
            elif r["province"] == "凉州" and r["branch"] in ("边军", "郡兵"):
                self._require(actor, area, "指挥州军")
            else:
                self._require(actor, "全国", "主办官仓储备")
            self._issued(cmd, "军粮/" + r["id"])
            qty = r["strength"] * self._one("SELECT ration_g FROM district WHERE id=?", area)[0] * 30
            target = "营/" + r["id"]
            used = min(qty, self.balance("军粮/" + area, "仓粮"))
            if used:
                self._move(cmd, "军粮/" + area, target, "仓粮", used)
            if used < qty:
                self._require(actor, area, "调粮", "主办官仓储备")
                self._move(cmd, "官仓/" + area, target, "仓粮", qty - used)

    @command
    def payroll(self, cmd, actor, unit):
        """按军籍士卒档发当月饷，军官名额按每指挥比例扣除。"""
        _, rows = self.m.target(unit)
        posts = self.m.db.execute("SELECT sum(per_command) FROM payroll_basis").fetchone()[0]
        for r in rows:
            royal = r["pay_class"] == "西凉铁骑"
            if royal:
                self._require(actor, r["area"], "统领西凉铁骑")
                self._require(actor, r["area"], "治理州政")
            else:
                self._require(actor, "全国", "主办财政支出")
            month = self._issued(cmd, "军饷/" + r["id"])
            # 每四营为一指挥，按营号在母军中的顺序分摊入品军官。
            position = (
                self.m.db.execute(
                    "SELECT count(*) FROM battalion WHERE unit=? AND id<?", (r["unit"], r["id"])
                ).fetchone()[0]
                % 4
            )
            officers = posts * (position + 1) // 4 - posts * position // 4
            annual = self.m.salary(r["banner"], r["arm"], special=r["special"]) * (
                r["strength"] - officers
            )
            qty = annual * (month + 1) // 12 - annual * month // 12
            self._move(cmd, "王府" if royal else "军需", "营/" + r["id"], "文", qty)

    def quote(self, area, product):
        return dict(
            self._one(
                """SELECT m.*,g.unit,g.lot,g.kind FROM market m
            JOIN goods g ON g.name=m.product WHERE m.area=? AND m.product=?""",
                self.m.area(area),
                product,
            )
        )

    def _agent(self, actor, area, firm):
        if firm is None:
            account = "商号/" + area
        else:
            account = self._one("SELECT name FROM firm WHERE area=? AND name=?", area, firm)[0]
        if not self.db.execute(
            "SELECT 1 FROM permit WHERE actor=? AND account=?", (actor, account)
        ).fetchone():
            raise PermissionError("无经营权")
        return account

    @command
    def trade(self, cmd, actor, area, product, lots, *, firm=None, sell=False):
        """与本地民户按挂牌价现货交割，税由卖方负担。"""
        q = self.quote(area, product)
        code = q["area"]
        trader = self._agent(actor, code, firm)
        buyer, seller = trader, "民户/" + code
        if sell:
            buyer, seller = seller, buyer
        if type(sell) is not bool:
            raise ValueError("买卖方向错误")
        value = positive(lots) * q["reference"]
        rate = self._one("SELECT rate_bp FROM tax WHERE name='商税'")[0]
        tax = value * rate // 10000
        self._move(cmd, seller, buyer, product, lots * q["lot"])
        self._move(cmd, buyer, seller, "文", value)
        self._tax(cmd, code, "商税", seller, tax)
        self.db.execute(
            "INSERT INTO fulfillment(area,product,lots,price,tax,cmd) VALUES(?,?,?,?,?,?)",
            (code, product, lots, q["reference"], tax, cmd),
        )
        self.db.execute(
            "UPDATE market SET price=reference,last_day=? WHERE area=? AND product=?",
            (self.gov.day, code, product),
        )

    @command
    def produce(self, cmd, actor, firm, batches):
        r = self._one(
            "SELECT f.*,i.* FROM firm f JOIN industry i ON i.name=f.industry WHERE f.name=?", firm
        )
        self._agent(actor, r["area"], firm)
        self._one("SELECT tech FROM technology WHERE firm=? AND tech=?", firm, r["tech"])
        used = self._one(
            "SELECT coalesce(sum(batches),0) FROM output WHERE day=? AND firm=?", self.gov.day, firm
        )[0]
        if positive(batches) + used > r["capacity"] or r["workers"] <= 0:
            raise ValueError("当日产能不足")
        for product, amount in self.db.execute(
            "SELECT product,amount FROM ingredient WHERE industry=?", (r["industry"],)
        ):
            self._move(cmd, firm, "耗料/" + firm, product, amount * batches)
        self._move(cmd, firm, "民户/" + r["area"], "文", r["cost_wen"] * batches)
        self._move(cmd, "转换/" + firm, firm, r["output"], r["amount"] * batches)
        self.db.execute("INSERT INTO output VALUES(?,?,?,?)", (self.gov.day, firm, batches, cmd))

    def freight(self, route, shi):
        r = self._one("SELECT * FROM route JOIN transport USING(mode) WHERE name=?", route)
        return {
            "cost_wen": (positive(shi) * r["li"] * r["rate"] + 99) // 100,
            "days": (r["li"] + r["speed"] - 1) // r["speed"],
            "loss_g": shi * SHI * r["loss_bp"] // 10000,
            "capacity": r["capacity"],
            "origin": r["origin"],
            "dest": r["dest"],
        }

    @command
    def ship(self, cmd, actor, route, product, shi, *, reverse=False):
        if product not in GRAIN:
            raise ValueError("本期商运限粮豆")
        f = self.freight(route, shi)
        src, dst = f["origin"], f["dest"]
        if type(reverse) is not bool:
            raise ValueError("商路方向错误")
        if reverse:
            src, dst = dst, src
        trader = self._agent(actor, src, None)
        self._agent(actor, dst, None)
        used = self._one(
            "SELECT coalesce(sum(lots),0) FROM shipment WHERE route=? AND delivered IS NULL", route
        )[0]
        if used + shi > f["capacity"]:
            raise ValueError("运力不足")
        self._move(cmd, trader, "在途/" + cmd, product, shi * SHI)
        self._move(cmd, trader, "车马行/" + route, "文", f["cost_wen"])
        self.db.execute(
            "INSERT INTO shipment VALUES(?,?,?,?,?,?,?,?,NULL)",
            (cmd, route, src, dst, product, shi, f["loss_g"], self.gov.day + f["days"]),
        )

    @command
    def deliver(self, cmd, actor, shipment):
        r = self._one("SELECT * FROM shipment WHERE id=?", shipment)
        dest = self._agent(actor, r["dest"], None)
        if self.gov.day < r["due"] or r["delivered"]:
            raise ValueError("尚未抵达或已交付")
        self._move(cmd, "在途/" + shipment, dest, r["product"], r["lots"] * SHI - r["loss_g"])
        if r["loss_g"]:
            self._move(cmd, "在途/" + shipment, "商运损耗", r["product"], r["loss_g"])
        self.db.execute("UPDATE shipment SET delivered=? WHERE id=?", (cmd, shipment))

    @command
    def borrow(self, cmd, actor, area, principal, bp, days):
        area = self.m.area(area)
        account = self._agent(actor, area, None)
        low, high = self._one("SELECT min_bp,max_bp FROM credit WHERE kind='经营'")
        if not low <= positive(bp) <= high:
            raise ValueError("超出经营贷利率范围")
        interest = positive(principal) * bp * positive(days) // 3650000
        self._move(cmd, "钱庄/" + area, account, "文", principal)
        self.db.execute(
            "INSERT INTO loan VALUES(?,?,?,?,?,?,?,NULL)",
            (cmd, area, "经营", principal, bp, self.gov.day + days, interest),
        )

    @command
    def repay(self, cmd, actor, loan):
        r = self._one("SELECT * FROM loan WHERE id=?", loan)
        account = self._agent(actor, r["area"], None)
        if r["repaid"]:
            raise ValueError("已还款")
        self._move(cmd, account, "钱庄/" + r["area"], "文", r["principal"] + r["interest"])
        self.db.execute("UPDATE loan SET repaid=? WHERE id=?", (cmd, loan))

    def household(self, mu=25, grade="中中", people=5, rent_pct=0):
        """按全额登记试算；分成租以总收成为基数，田赋由耕作者负担。"""
        rule = self._one("SELECT * FROM family_case WHERE id='五口之家'")
        low, high = self._one("SELECT min_pct,max_pct FROM rent WHERE kind='分成'")
        if type(rent_pct) is not int or (rent_pct and not low <= rent_pct <= high):
            raise ValueError("分成率超出约定")
        kg = self._one("SELECT kg_mu FROM fertility WHERE grade=?", grade)[0]
        gross = positive(mu) * kg * 1000
        rate = self._one("SELECT rate_bp FROM tax WHERE name='田赋'")[0]
        costs = {k + "_g": gross * rule[k + "_bp"] // 10000 for k in ("seed", "loss", "feed")}
        costs.update(
            food_g=positive(people) * rule["food_kg"] * 1000,
            tax_g=gross * rate // 10000,
            rent_g=gross * rent_pct // 100,
        )
        return dict(gross_g=gross, net_g=gross - sum(costs.values()), **costs)

    @command
    def fund_army(self, cmd, actor, wen):
        self._require(actor, "全国", "主办财政支出", "主持财政预算")
        self._move(cmd, "国库", "军需", "文", positive(wen))

    @command
    def order(self, cmd, actor, area, product, side, lots, price, *, firm=None):
        q = self.quote(area, product)
        code = q["area"]
        account = self._agent(actor, code, firm)
        if side not in ("买", "卖"):
            raise ValueError("仅允许买或卖")
        positive(lots)
        positive(price)
        if side == "买":
            self._move(cmd, account, "预留/" + cmd, "文", price * lots)
            opposite, rule = "卖", "price<=? ORDER BY price,seq"
        else:
            self._move(cmd, account, "预留/" + cmd, product, lots * q["lot"])
            opposite, rule = "买", "price>=? ORDER BY price DESC,seq"
        self.db.execute(
            """INSERT INTO book(cmd,account,area,product,side,price,lots,remaining)
                           VALUES(?,?,?,?,?,?,?,?)""",
            (cmd, account, code, product, side, price, lots, lots),
        )
        others = self.db.execute(
            """SELECT * FROM available_orders WHERE area=? AND product=?
            AND side=? AND account<>? AND """
            + rule,
            (code, product, opposite, account, price),
        ).fetchall()
        current = self._one("SELECT * FROM book WHERE cmd=?", cmd)
        for old in others:
            if not lots:
                break
            n = min(lots, old["remaining"])
            bid, ask = (current, old) if side == "买" else (old, current)
            self._fill(cmd, bid, ask, n, old["price"], q["lot"])
            lots -= n

    def _fill(self, cmd, bid, ask, n, price, lot):
        source = "预留/" + bid["cmd"]
        code, product = bid["area"], bid["product"]
        self._move(cmd, "预留/" + ask["cmd"], bid["account"], product, n * lot)
        self._move(cmd, source, ask["account"], "文", price * n)
        if bid["price"] > price:
            self._move(cmd, source, bid["account"], "文", (bid["price"] - price) * n)
        rate = self._one("SELECT rate_bp FROM tax WHERE name='商税'")[0]
        tax = price * n * rate // 10000
        self._tax(cmd, code, "商税", ask["account"], tax)
        self.db.execute(
            "UPDATE book SET remaining=remaining-? WHERE cmd IN (?,?)", (n, bid["cmd"], ask["cmd"])
        )
        self.db.execute(
            "INSERT INTO fill(bid,ask,lots,price,tax,day) VALUES(?,?,?,?,?,?)",
            (bid["cmd"], ask["cmd"], n, price, tax, self.gov.day),
        )
        self.db.execute(
            "UPDATE market SET price=?,last_day=? WHERE area=? AND product=?",
            (price, self.gov.day, code, product),
        )

    @command
    def cancel(self, cmd, actor, order):
        r = self._one("SELECT * FROM available_orders WHERE cmd=?", order)
        if not self.db.execute(
            "SELECT 1 FROM permit WHERE actor=? AND account=?", (actor, r["account"])
        ).fetchone():
            raise PermissionError("无撤单权限")
        asset, qty = (
            ("文", r["price"])
            if r["side"] == "买"
            else (r["product"], self.quote(r["area"], r["product"])["lot"])
        )
        self._move(cmd, "预留/" + order, r["account"], asset, qty * r["remaining"])
        self.db.execute("UPDATE book SET cancelled=? WHERE cmd=?", (cmd, order))

    def stress(self, *, harvest_pct=100, commerce_pct=100, salt_pct=100, army_pct=100, war_wen=0):
        """各项按基准百分比变化，追加战争支出按现金计。"""
        changes = {"田赋": harvest_pct, "商税": commerce_pct, "盐课": salt_pct, "军费": army_pct}
        if any(type(v) is not int or v < 0 for v in (*changes.values(), war_wen)):
            raise ValueError("情景参数应为非负整数")
        cash, grain = -war_wen, 0
        for side, item, wen, grams in self.db.execute("SELECT * FROM budget"):
            pct = changes.get(item, 100)
            sign = 1 if side == "收入" else -1
            cash += sign * (wen * pct // 100)
            grain += sign * (grams * pct // 100)
        return {"wen": cash, "grain_g": grain, "equivalent_wen": cash + grain // 60}

    def readiness(self, area, days=30):
        """只按已拨军粮测算。先留足常备军，再计算可同时保障的府兵人数。"""
        r = self.district(area)
        available = self.balance("军粮/" + r["id"], "仓粮")
        places = available // (positive(days) * r["ration_g"])
        return min(r["reserve"], max(0, places - r["regular"]))

    def audit(self):
        """余额与期初、全部凭证核对。转换来源仅记录产出，不构成可用库存。"""
        return [
            dict(r)
            for r in self.db.execute("""SELECT account,asset,sum(n) difference FROM (
            SELECT account,asset,qty n FROM opening UNION ALL
            SELECT account,asset,delta FROM entries WHERE account NOT LIKE '转换/%' UNION ALL
            SELECT account,asset,-qty FROM balance)
            GROUP BY account,asset HAVING sum(n)<>0""")
        ]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group()
    group.add_argument("--area")
    group.add_argument("--province", default="全国")
    group.add_argument("--price", nargs=2, metavar=("郡", "商品"))
    args = p.parse_args()
    e = Economy()
    try:
        result = (
            e.district(args.area)
            if args.area
            else e.quote(*args.price)
            if args.price
            else e.report(args.province)
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except KeyError as exc:
        p.error(f"未知地区或商品 {exc}")
    finally:
        e.db.close()
        e.m.db.close()
        e.gov.db.close()


if __name__ == "__main__":
    main()
