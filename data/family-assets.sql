-- Runtime-only registry. Cash is settled by the existing Economy journal and entries.
CREATE TABLE family_property(
    id TEXT PRIMARY KEY, owner TEXT NOT NULL,
    category TEXT NOT NULL CHECK(category IN ('私产','族产','商号份额')),
    description TEXT NOT NULL, quantity INTEGER CHECK(quantity>0), unit TEXT,
    business TEXT, shares_bp INTEGER CHECK(shares_bp BETWEEN 1 AND 10000),
    filed INTEGER NOT NULL, source TEXT NOT NULL UNIQUE,
    closed INTEGER CHECK(closed>=filed), closure TEXT,
    CHECK((quantity IS NULL)=(unit IS NULL)),
    CHECK((category='商号份额')=(business IS NOT NULL AND shares_bp IS NOT NULL)),
    CHECK((closed IS NULL)=(closure IS NULL))
);
CREATE INDEX family_property_owner ON family_property(owner,filed);
CREATE INDEX family_property_business ON family_property(business,closed);
CREATE TABLE family_award_receipt(
    award TEXT PRIMARY KEY, holder TEXT NOT NULL, amount INTEGER NOT NULL CHECK(amount>0),
    day INTEGER NOT NULL, source TEXT NOT NULL, movement TEXT NOT NULL UNIQUE REFERENCES journal
);
CREATE TABLE family_debt(
    id TEXT PRIMARY KEY,
    creditor TEXT NOT NULL, debtor TEXT NOT NULL CHECK(creditor<>debtor),
    principal INTEGER NOT NULL CHECK(principal>0), opened INTEGER NOT NULL,
    due INTEGER NOT NULL CHECK(due>opened), source TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL CHECK(status IN ('有效','逾期','已归还','已代偿','冻结')),
    issued TEXT NOT NULL UNIQUE REFERENCES journal,
    settled TEXT UNIQUE REFERENCES journal, end_day INTEGER, payer TEXT, reason TEXT NOT NULL DEFAULT ''
);
CREATE INDEX family_debt_due ON family_debt(due,id) WHERE status='有效';
CREATE INDEX family_debt_creditor ON family_debt(creditor,opened);
CREATE INDEX family_debt_debtor ON family_debt(debtor,opened);
CREATE TABLE family_guarantee(
    id TEXT PRIMARY KEY, debt TEXT NOT NULL UNIQUE REFERENCES family_debt,
    guarantor TEXT NOT NULL,
    amount INTEGER NOT NULL CHECK(amount>0), opened INTEGER NOT NULL,
    due INTEGER NOT NULL CHECK(due>opened), source TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL CHECK(status IN ('有效','已解除','已代偿','冻结')),
    movement TEXT REFERENCES journal, end_day INTEGER
);
CREATE INDEX family_guarantee_holder ON family_guarantee(guarantor,opened);
