"""Evidence-based household partition and estate proceedings.

Legal claims and asset transfers remain separate from royal tenure. Existing
debts are frozen on death; the original contracts are never rewritten.
"""
import json

from .family import ADULT
from .family_assets import CLAN, FamilyAssets


class Estates:
    def __init__(self, game):
        self.game = game
        self.assets = game.assets
        self.db = self.assets.db
        self.db.executescript("""
            CREATE TABLE estate_case(
                actor TEXT PRIMARY KEY, settled INTEGER NOT NULL,
                source TEXT NOT NULL UNIQUE, verdict TEXT NOT NULL
            );
            CREATE TABLE estate_debt(
                debt TEXT PRIMARY KEY REFERENCES family_debt,
                deceased TEXT NOT NULL, paid INTEGER NOT NULL,
                closed INTEGER NOT NULL, source TEXT NOT NULL UNIQUE
            );
            CREATE TABLE estate_partition(
                source TEXT PRIMARY KEY, actor TEXT NOT NULL,
                other TEXT NOT NULL, property_id TEXT NOT NULL UNIQUE,
                day INTEGER NOT NULL
            );
            CREATE TABLE estate_title(
                predecessor TEXT PRIMARY KEY, heir TEXT NOT NULL,
                day INTEGER NOT NULL, source TEXT NOT NULL UNIQUE
            );
        """)

    @property
    def day(self):
        return self.game.g.day

    def _person(self, actor, *, living):
        if not isinstance(actor, str):
            raise ValueError("未知人物")
        p = self.game.people.get(actor)
        if not p or p["alive"] != living or not self.game.family.royal(actor):
            raise ValueError("须为已登记宗室，且生存状态与案卷相符")
        return p

    def _children(self, actor):
        items = self.game.genealogy.db.execute("""
            SELECT DISTINCT child FROM parentage
            WHERE parent=? AND public=1 AND legal_status='在册'
              AND start<=? AND (stop IS NULL OR stop>?) ORDER BY child
        """, (actor, self.day, self.day))
        return [a for (a,) in items if self.game.people[a]["alive"] and self.game.family.royal(a)]

    def _can_receive(self, actor):
        p = self.game.people[actor]
        if p["age"] >= ADULT:
            return True
        guard = self.game.family._guardian(actor)
        if guard and guard["expires"] > self.day and self.game.people[guard["guardian"]]["alive"]:
            return True
        # Existing family rules treat a living registered parent as the
        # natural caretaker; a child does not become that person's property.
        return any(
            self.game.people[parent]["alive"] and self.game.people[parent]["age"] >= ADULT
            for (parent,) in self.game.genealogy.db.execute("""
                SELECT parent FROM parentage WHERE child=? AND public=1 AND legal_status='在册'
                  AND start<=? AND (stop IS NULL OR stop>?)
            """, (actor, self.day, self.day))
        )

    def _accounts(self, actor):
        return (self.assets._account(actor), "私产/" + actor)

    def _balance(self, actor, commodity="文"):
        return sum(self.game.e.balance(account, commodity) for account in self._accounts(actor))

    def _move(self, key, actor, payee, amount, proof):
        left = amount
        target = self.assets._account(payee)
        for n, account in enumerate(self._accounts(actor)):
            cash = min(left, self.game.e.balance(account, "文"))
            if cash:
                self.assets._fiscal(f"{key}/{n}", "遗产清算", account, target, cash, proof, actor)
                left -= cash
        if left:
            raise ValueError("现有凭证余额不足")

    def _contracts(self, actor):
        return self.assets._rows("""
            SELECT d.*, e.paid AS estate_paid, e.closed AS estate_closed
            FROM family_debt d LEFT JOIN estate_debt e ON d.id=e.debt
            WHERE ? IN (d.creditor,d.debtor) AND d.status='冻结'
            ORDER BY d.due,d.id
        """, (actor,))

    def _properties(self, actor):
        return self.assets._rows("""
            SELECT * FROM family_property WHERE owner=? AND closed IS NULL ORDER BY id
        """, (actor,))

    def _transfer(self, row, actor, key, proof):
        self.db.execute("UPDATE family_property SET closed=?,closure=? WHERE id=?",
                        (self.day, proof, row["id"]))
        self.db.execute("""
            INSERT INTO family_property(id,owner,category,description,quantity,unit,
                    business,shares_bp,filed,source)
            VALUES(?,?,?,?,?,?,?,?,?,?)
        """, (key,actor,row["category"],row["description"],row["quantity"],row["unit"],
              row["business"],row["shares_bp"],self.day,key + " · " + proof))

    def _partition(self, actor, other, ref, key, proof):
        self._person(actor, living=True)
        self._person(other, living=True)
        if other not in self._children(actor) or any(
            self.game.people[p]["age"] < ADULT for p in (actor,other)
        ):
            raise ValueError("本期分家限在册、成年的直系子女经同意受领")
        # Do not permit reducing the record's attached estate while a family
        # claim is active; never divide clan property or fabricate items.
        if self.db.execute("""
            SELECT 1 FROM family_debt d LEFT JOIN family_guarantee g ON g.debt=d.id
            LEFT JOIN estate_debt e ON e.debt=d.id
            WHERE (d.debtor=? AND e.debt IS NULL AND d.status IN ('有效','逾期','冻结'))
                OR (g.guarantor=? AND g.status='有效')
        """, (actor,actor)).fetchone():
            raise ValueError("仍有未清偿借据或有效担保，不能分出财产")
        row = next((p for p in self._properties(actor) if p["id"] == ref), None)
        if not row or row["category"] == "族产":
            raise ValueError("须选择本人的在册私产或商号份额")
        self._transfer(row, other, key + "/财物", proof)
        self.db.execute("INSERT INTO estate_partition VALUES(?,?,?,?,?)",
                        (proof, actor, other, ref, self.day))

    def _settle(self, actor, designation, key, proof):
        self._person(actor, living=False)
        if actor == self.game.emperor:
            raise ValueError("天子继位及遗案不在本阶段")
        if self.db.execute("SELECT 1 FROM estate_case WHERE actor=?", (actor,)).fetchone():
            raise ValueError("遗产案已结清")
        heirs = self._children(actor)
        if not heirs:
            raise ValueError("无在册可承接子女；遗产保全，不自动充公")
        if any(not self._can_receive(a) for a in heirs):
            raise ValueError("有未成年承接人尚无在册监护，暂缓分配")
        goods = self._properties(actor)
        if any(g["category"] == "族产" for g in goods):
            raise ValueError("个人账发现族产，须核正归属")
        if goods and len(heirs) > 1 and designation not in heirs:
            raise ValueError("多人承接且有不可自动拆分财物，须提交已核验的分配对象")
        rows = self._contracts(actor)
        # No transfer of uncollected contracts into a minor's name. Estates
        # with an unpaid receivable remain open until the living debtor pays.
        blockers = [d for d in rows if d["estate_paid"] is None and d["creditor"] == actor]
        if blockers:
            raise ValueError("仍有未收回债权；须先结清借据")
        if any(d["estate_paid"] is None for d in rows):
            raise ValueError("仍有未清偿债务；须先清算借据")
        cash = self._balance(actor)
        each, extra = divmod(cash, len(heirs))
        for i, heir in enumerate(heirs):
            self._move(f"{key}/继受/{heir}", actor, heir, each + (i < extra), proof)
        grain = self._balance(actor, "仓粮")
        share, residue = divmod(grain, len(heirs))
        for i, heir in enumerate(heirs):
            remainder = share + (i < residue)
            for n, source in enumerate(self._accounts(actor)):
                amount = min(remainder,self.game.e.balance(source,"仓粮"))
                if not amount:
                    continue
                move = f"{key}/俸粮/{heir}/{n}"
                self.db.execute("INSERT INTO journal VALUES(?,?,?,?,?)",
                                (move,self.day,self.game.emperor,"宗正/继受俸粮",
                                 json.dumps(dict(evidence=proof,owner=actor),ensure_ascii=False)))
                self.game.e._move(move,source,"私产/"+heir,"仓粮",amount)
                remainder -= amount
        for i, row in enumerate(goods):
            self._transfer(row, heirs[0] if len(heirs) == 1 else designation, f"{key}/财物/{i}", proof)
        verdict = dict(heirs=heirs, cash=cash, grain=grain, properties=len(goods), designation=designation if goods else None)
        self.db.execute("INSERT INTO estate_case VALUES(?,?,?,?)",
                        (actor, self.day, proof, json.dumps(verdict, ensure_ascii=False)))

    def _debt(self, actor, ref, key, proof):
        self._person(actor, living=False)
        row = next((d for d in self._contracts(actor) if d["id"] == ref), None)
        if not row or row["estate_paid"] is not None:
            raise ValueError("无待清算借据或已清算")
        end = row["creditor"] if row["debtor"] == actor else row["debtor"]
        if end != CLAN and not self.game.people[end]["alive"]:
            raise ValueError("双方均已身故，须先人工裁定清算顺序")
        if actor == row["creditor"]:
            payer, payee = row["debtor"], actor
            total = self.assets._cash(payer) if payer == CLAN else self._balance(payer)
        else:
            payer, payee = actor, row["creditor"]
            total = self._balance(payer)
            unpaid = sum(d["principal"] for d in self._contracts(actor)
                         if d["debtor"] == actor and d["estate_paid"] is None)
            if total < unpaid:
                raise ValueError("遗产现钱不足全额清偿同顺位借据；不自动偏偿，保全待裁定")
        if total < row["principal"]:
            raise ValueError("余额不足；不豁免债务、不转嫁给继承人，遗产继续保全")
        amount = row["principal"]
        if payer == CLAN:
            self.assets._fiscal(key, "遗产清算", self.assets._account(CLAN),
                                self.assets._account(payee), amount, proof, actor)
        else:
            self._move(key, payer, payee, amount, proof)
        self.db.execute("INSERT INTO estate_debt VALUES(?,?,?,?,?)",
                        (ref, actor, amount, self.day, proof))

    def command(self, req):
        self.game.family._right()
        actor = req.get("actor")
        op, other, ref = req.get("op"), req.get("other"), req.get("ref")
        if req.get("attested") is not True:
            raise ValueError("须核验分家同意、遗产或承袭凭据")
        proof = FamilyAssets._text(req.get("evidence"), "案卷凭据", 3, 80)
        if op not in ("分家", "清偿遗债", "分配遗产", "承袭西凉王"):
            raise ValueError("未知宗正清算事项")
        if any(self.db.execute(f"SELECT 1 FROM {table} WHERE source=?", (proof,)).fetchone()
               for table in ("estate_case", "estate_debt", "estate_partition", "estate_title")):
            raise ValueError("案卷凭据已使用")
        key = f"E{len(self.game.actions)+1:08d}"
        if op == "承袭西凉王":
            self._person(actor, living=False)
            heir = self._person(other, living=True)
            if other not in self._children(actor) or heir["age"] < ADULT:
                raise ValueError("仅限有在册承袭凭据的成年子女，未成年不授权")
            self.game.succeed_king(actor, other)
            with self.db:
                self.db.execute("INSERT INTO estate_title VALUES(?,?,?,?)", (actor,other,self.day,proof))
        else:
            with self.db:
                if op == "分家":
                    self._partition(actor, other, ref, key, proof)
                elif op == "清偿遗债":
                    self._debt(actor, ref, key, proof)
                else:
                    self._settle(actor, other, key, proof)
        self.game.log(f"宗正 · {op} · {key}。")

    def visible(self, actor):
        if not self.game.family.royal(actor) or actor == self.game.emperor:
            return None
        living = self.game.people[actor]["alive"]
        children = self._children(actor)
        case = self.db.execute("SELECT * FROM estate_case WHERE actor=?", (actor,)).fetchone()
        title = self.db.execute("SELECT * FROM estate_title WHERE predecessor=?", (actor,)).fetchone()
        return dict(
            living=living, children=children, cash=self._balance(actor),
            grain=self._balance(actor,"仓粮"),
            properties=self._properties(actor), debts=self._contracts(actor),
            case=dict(case) if case else None, title=dict(title) if title else None,
            may_succeed=not living and self.game.royal_predecessor() == actor,
            partitions=self.assets._rows("""
                SELECT * FROM estate_partition WHERE ? IN (actor,other) ORDER BY day,source
            """,(actor,)),
        )
