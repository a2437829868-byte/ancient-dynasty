"""周氏已申报资产及债务。只读知情范围；正式出入账复用 Economy。"""
from pathlib import Path
import json
import sqlite3

SCHEMA = Path(__file__).resolve().parents[1] / "data" / "family-assets.sql"
CLAN = "ZHOU"
OPERATIONS = ("登记财产", "核销财产", "划入赏款", "缴入族产", "订立借据", "办理还款")


class FamilyAssets:
    def __init__(self, game):
        self.game = game
        self.e = game.e
        self.db = self.e.db
        self.db.executescript(SCHEMA.read_text(encoding="utf8"))
        self.next_due = None

    @property
    def day(self):
        return self.game.g.day

    def _account(self, holder):
        if holder == CLAN:
            return "宗正族账/" + CLAN
        if not isinstance(holder, str) or holder not in self.game.people:
            raise ValueError("只允许在册的个人私账和周氏族账，公帑不得参与")
        return "宗正私账/" + holder

    def _eligible(self, holder):
        """只接受存世、成年的已登记宗室或已登记的宗族本身。"""
        self._account(holder)
        if holder == CLAN:
            if self.game.genealogy.db.execute("SELECT id FROM clan WHERE id=?", (CLAN,)).fetchone():
                return
            raise ValueError("无在册宗族")
        p = self.game.people[holder]
        if not p["alive"] or p["age"] < 18 or not self.game.family.royal(holder):
            raise ValueError("须为在世成年宗室，或已登记的周氏族账")

    @staticmethod
    def _text(raw, label, minimum=2, maximum=96):
        if not isinstance(raw, str):
            raise ValueError(f"{label}无效")
        text = raw.strip()
        if not minimum <= len(text) <= maximum or not text.isprintable():
            raise ValueError(f"{label}须为 {minimum} 至 {maximum} 字")
        return text

    @staticmethod
    def _number(value, label, maximum=1_000_000_000):
        if type(value) is not int or not 1 <= value <= maximum:
            raise ValueError(f"{label}超出范围，须为正整数")
        return value

    def _rows(self, sql, params=()):
        return [dict(r) for r in self.db.execute(sql, params)]

    def _cash(self, holder):
        return self.e.balance(self._account(holder), "文")

    def _fiscal(self, key, kind, source, target, amount, evidence, owner):
        """同一 SQLite 检查、借据、双向流水一起提交；此函数不接受界面传来的通用账户。"""
        self.db.execute(
            "INSERT INTO journal VALUES(?,?,?,?,?)",
            (key,self.day,self.game.emperor,"宗正/"+kind,
             json.dumps(dict(evidence=evidence,owner=owner),ensure_ascii=False)),
        )
        self.e._move(key,source,target,"文",amount)

    def awards(self, actor):
        if (actor not in self.game.people or actor == self.game.emperor or
            not self.game.family.royal(actor)):
            return []
        # 只有本天子实际给付、当事人已经收到的赏款。未送达/已退库/尚未兑现承诺不算。
        s=self.game.social.db
        rows=s.execute(
            """SELECT DISTINCT e.id,e.day,e.value,d.arrival FROM social_event e
               JOIN report r ON r.event=e.id JOIN dispatch d ON d.report=r.id
               JOIN knowledge k ON k.report=r.id AND k.owner=d.recipient
               WHERE e.actor=? AND e.target=? AND e.kind='赏赐财物' AND e.value>0
               AND d.recipient=e.target AND d.delivered=1 ORDER BY d.arrival DESC,e.id""",
            (self.game.emperor,actor),
        )
        posted=dict(self.db.execute(
            "SELECT award,movement FROM family_award_receipt WHERE holder=?", (actor,)
        ))
        return [dict(id=i,issued=day,amount=value*1000,received=arrival,
                     posted_to_old_book=posted.get(i)) for i,day,value,arrival in rows]

    def receipts(self, actor):
        """旧版回放可用的赏款凭据；新玩法不再手动划账。"""
        return [r for r in self.awards(actor) if not r["posted_to_old_book"]]

    def _award(self, key, actor, receipt, proof):
        row=next((r for r in self.receipts(actor) if r["id"]==receipt),None)
        if not row:
            raise ValueError("不是已送达且尚未划入的本宗室个人赏款")
        coins=row["amount"]//1000
        wallet=self.game.social.wallet
        if wallet.get(actor,0)<coins:
            raise ValueError("原赏款已动用，往来账户不足以全额划入")
        movement=key+"/赏款"
        self._fiscal(movement,"赏款划入","转换/已到账个人赏款/"+actor,self._account(actor),
                     row["amount"],proof,actor)
        self.db.execute("INSERT INTO family_award_receipt VALUES(?,?,?,?,?,?)",
                        (receipt,actor,row["amount"],self.day,proof,movement))
        # 待 SQLite 成功提交后，扣同一回放步中的原往来余额，原公帑不再次扣款。
        return coins

    def _property(self, key, context, req, proof):
        category = req.get("category")
        owner = req.get("owner", context)
        own_ok = (category=="私产" and owner==context or category=="族产" and owner==CLAN or
                  category=="商号份额" and owner in (context,CLAN))
        if not own_ok:
            raise ValueError("登记须明确为本人的私产、族产或双方已确认的商号份额")
        name=self._text(req.get("description"),"财物或商号名")
        qty,unit,firm,parts=None,None,None,None
        if category=="商号份额":
            firm=self._text(req.get("business"),"商号登记号",2,40)
            parts=self._number(req.get("shares_bp"),"份额（万分比）",10000)
            filed=self.db.execute(
                "SELECT COALESCE(sum(shares_bp),0) FROM family_property WHERE business=? AND closed IS NULL",
                (firm,),
            ).fetchone()[0]
            if filed+parts>10000:
                raise ValueError("该商号已登记有效份额合计会超过百分之百")
        elif req.get("quantity") is not None or req.get("unit"):
            qty=self._number(req.get("quantity"),"数量")
            unit=self._text(req.get("unit"),"记量单位",1,12)
        self.db.execute(
            "INSERT INTO family_property VALUES(?,?,?,?,?,?,?,?,?,?,NULL,NULL)",
            (key,owner,category,name,qty,unit,firm,parts,self.day,proof),
        )

    def _loan(self, key, context, req, proof):
        creditor,debtor,guarantor=[req.get(k) for k in ("creditor","debtor","guarantor")]
        self._eligible(creditor)
        self._eligible(debtor)
        if creditor==debtor or context not in (creditor,debtor) and CLAN not in (creditor,debtor):
            raise ValueError("借据两方须不同，且须与本案个人或族账相关")
        amount=self._number(req.get("amount"),"借款本金")
        days=self._number(req.get("days"),"期限（日）",365)
        due=self.day+days
        if self._cash(creditor)<amount:
            raise ValueError("出借方已入私账余额不足")
        guarantee_proof=None
        if guarantor not in (None,""):
            self._eligible(guarantor)
            if guarantor in (creditor,debtor) or req.get("guarantee_attested") is not True:
                raise ValueError("须为独立担保方并明确核验代偿同意")
            guarantee_proof=self._text(req.get("guarantee_evidence"),"担保凭据",3)
        movement=key+"/放款"
        self._fiscal(movement,"借据放款",self._account(creditor),self._account(debtor),
                     amount,proof,context)
        self.db.execute(
            """INSERT INTO family_debt(id,creditor,debtor,principal,opened,due,source,status,issued)
               VALUES(?,?,?,?,?,?,?,'有效',?)""",
            (key,creditor,debtor,amount,self.day,due,proof,movement),
        )
        if guarantee_proof:
            self.db.execute("INSERT INTO family_guarantee VALUES(?,?,?,?,?,?,?,'有效',NULL,NULL)",
                            ("G"+key[1:],key,guarantor,amount,self.day,due,guarantee_proof))
        self.next_due=due if self.next_due is None else min(self.next_due,due)

    def _settle(self, loan, *, automatic, proof):
        people=self.game.people
        creditor,debtor=loan["creditor"],loan["debtor"]
        if any(a!=CLAN and not people[a]["alive"] for a in (creditor,debtor)):
            if automatic:
                self.db.execute("UPDATE family_debt SET status='冻结',reason='当事人身故，待清算' WHERE id=?",
                                (loan["id"],))
                self.db.execute("UPDATE family_guarantee SET status='冻结',end_day=? WHERE debt=? AND status='有效'",
                                (self.day,loan["id"]))
                return
            raise ValueError("当事人身故，须待身故清算；本轮不可处分遗产")
        g=self.db.execute("SELECT * FROM family_guarantee WHERE debt=?", (loan["id"],)).fetchone()
        amount=loan["principal"]
        payer=debtor if self._cash(debtor)>=amount else None
        if (payer is None and self.day>=loan["due"] and g and g["status"]=="有效"
            and (g["guarantor"]==CLAN or people[g["guarantor"]]["alive"])
            and self._cash(g["guarantor"])>=amount):
            payer=g["guarantor"]
        if payer is None:
            if automatic:
                self.db.execute("UPDATE family_debt SET status='逾期',reason='无足额私账可清偿' WHERE id=?",
                                (loan["id"],))
                return
            raise ValueError("无足额私账余额；未到期不得触发担保代偿")
        movement=loan["id"]+"/结清"
        paid=payer!=debtor
        self._fiscal(movement,"担保代偿" if paid else "借据归还",self._account(payer),
                     self._account(creditor),amount,proof,payer)
        self.db.execute(
            "UPDATE family_debt SET status=?,settled=?,end_day=?,payer=?,reason='' WHERE id=?",
            ("已代偿" if paid else "已归还",movement,self.day,payer,loan["id"]),
        )
        if g and g["status"]=="有效":
            self.db.execute("UPDATE family_guarantee SET status=?,movement=?,end_day=? WHERE id=?",
                            ("已代偿" if paid else "已解除",movement if paid else None,self.day,g["id"]))

    def command(self, req):
        self.game.family._right()
        op,actor=req.get("op"),req.get("actor")
        self._eligible(actor)
        if actor==CLAN:
            raise ValueError("须从在册宗室人物的案卷发起")
        if op not in OPERATIONS or req.get("attested") is not True:
            raise ValueError("须核验完整凭据，并明确当事人同意和代表权限")
        proof=self._text(req.get("evidence"),"案卷凭据",3)
        key=f"A{len(self.game.actions)+1:08d}"
        debit=0
        try:
            with self.db:
                if op=="登记财产":
                    self._property(key,actor,req,proof)
                elif op=="核销财产":
                    count=self.db.execute(
                        """UPDATE family_property SET closed=?,closure=?
                           WHERE id=? AND owner IN (?,?) AND closed IS NULL""",
                        (self.day,proof,req.get("ref"),actor,CLAN),
                    ).rowcount
                    if not count:
                        raise ValueError("无可核销的已申报财产，或已经核销")
                elif op=="划入赏款":
                    debit=self._award(key,actor,req.get("receipt"),proof)
                elif op=="缴入族产":
                    amount=self._number(req.get("amount"),"缴入金额")
                    if self._cash(actor)<amount:
                        raise ValueError("当事人已入私账余额不足")
                    self._fiscal(key+"/捐入","缴入族产",self._account(actor),self._account(CLAN),
                                 amount,proof,actor)
                elif op=="订立借据":
                    self._loan(key,actor,req,proof)
                else:
                    loan=self.db.execute(
                        "SELECT * FROM family_debt WHERE id=? AND status IN ('有效','逾期')",
                        (req.get("ref"),),
                    ).fetchone()
                    if not loan or actor not in (loan["creditor"],loan["debtor"]) and CLAN not in (
                        loan["creditor"],loan["debtor"]
                    ):
                        raise ValueError("无与本案有关的有效借据，或已经结清")
                    self._settle(loan,automatic=False,proof=proof)
        except sqlite3.IntegrityError as exc:
            raise ValueError("凭据已使用或账册约束不允许") from exc
        if debit:
            self.game.social.wallet[actor]-=debit
        self.game.log(f"宗正私账 · {op} · {key}。")

    def tick(self):
        if self.next_due is None or self.day<self.next_due:
            return
        due=self.db.execute(
            "SELECT * FROM family_debt WHERE status='有效' AND due<=? ORDER BY due,id",(self.day,)
        ).fetchall()
        with self.db:
            for row in due:
                self._settle(row,automatic=True,proof="依借据到期："+row["source"])
        self.next_due=self.db.execute(
            "SELECT min(due) FROM family_debt WHERE status='有效'"
        ).fetchone()[0]

    def death(self, actor):
        with self.db:
            self.db.execute(
                """UPDATE family_guarantee SET status='冻结',end_day=? WHERE status='有效'
                   AND (guarantor=? OR debt IN (SELECT id FROM family_debt WHERE ? IN (creditor,debtor)
                   AND status IN ('有效','逾期')))""",
                (self.day,actor,actor),
            )
            self.db.execute(
                """UPDATE family_debt SET status='冻结',reason='当事人身故，待清算'
                   WHERE status IN ('有效','逾期') AND ? IN (creditor,debtor)""",
                (actor,),
            )

    def _book(self, owner):
        account=self._account(owner)
        exists=self.db.execute("SELECT 1 FROM balance WHERE account=? AND asset='文'",(account,)).fetchone()
        props=self._rows(
            """SELECT *,CASE WHEN closed IS NULL THEN '有效' ELSE '已核销' END AS status
               FROM family_property WHERE owner=? ORDER BY filed DESC,id DESC""",(owner,)
        )
        loans=self._rows(
            """SELECT d.*,g.id guarantee_id,g.guarantor,g.status guarantee_status,
               g.source guarantee_source,g.amount guarantee_amount,g.opened guarantee_opened,
               g.due guarantee_due,g.end_day guarantee_end,g.movement guarantee_movement
               FROM family_debt d LEFT JOIN family_guarantee g ON g.debt=d.id
               WHERE ? IN (d.creditor,d.debtor,g.guarantor) ORDER BY d.opened DESC,d.id DESC""",
            (owner,),
        )
        moves=self._rows(
            """SELECT j.id,j.day,j.kind,j.details,m.source,m.dest,m.qty amount,m.asset
               FROM movement m JOIN journal j ON j.id=m.cmd
               WHERE ? IN (m.source,m.dest) AND j.kind LIKE '宗正/%' ORDER BY j.day DESC,m.id DESC LIMIT 36""",
            (account,),
        )
        for row in moves:
            row["evidence"]=json.loads(row.pop("details"))["evidence"]
            row["direction"]="收入" if row["dest"]==account else "支出"
        return dict(owner=owner,cash=self._cash(owner) if exists else None,
                    properties=props,loans=loans,movements=moves)

    def _paid_cash(self, actor):
        """财政库里真正发到个人账户的资金；不读取年俸估算或私人关系往来总额。"""
        account="私产/"+actor
        cash=self.db.execute(
            "SELECT qty FROM balance WHERE account=? AND asset='文'", (account,)
        ).fetchone()
        moves=self._rows(
            """SELECT j.id,j.day,j.kind,m.qty amount,m.asset FROM movement m
               JOIN journal j ON m.cmd=j.id WHERE m.dest=? AND m.asset='文'
               AND j.kind='stipend' ORDER BY j.day DESC,m.id DESC LIMIT 20""",
            (account,),
        )
        return dict(cash=cash[0] if cash else None,movements=moves)

    def visible(self, actor):
        if not self.game.family.royal(actor):
            return dict(available=False,read_only=True)
        return dict(available=True,read_only=True,personal=self._book(actor),
                    clan=self._book(CLAN),paid_cash=self._paid_cash(actor),
                    awards=self.awards(actor))
