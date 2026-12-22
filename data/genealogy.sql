CREATE TABLE clan(id TEXT PRIMARY KEY NOT NULL, name TEXT NOT NULL, source TEXT NOT NULL);
CREATE TABLE clan_branch(
    id TEXT PRIMARY KEY NOT NULL, clan_id TEXT NOT NULL REFERENCES clan,
    name TEXT NOT NULL, source TEXT NOT NULL, UNIQUE(id,clan_id)
);
CREATE TABLE clan_membership(
    id TEXT PRIMARY KEY NOT NULL, person TEXT NOT NULL REFERENCES character(id),
    clan_id TEXT NOT NULL REFERENCES clan, branch_id TEXT,
    start INTEGER NOT NULL, stop INTEGER CHECK(stop > start),
    descent TEXT NOT NULL CHECK(descent IN ('嫡','庶','未载')),
    legal_status TEXT NOT NULL, source TEXT NOT NULL,
    public INTEGER NOT NULL CHECK(public IN (0,1)),
    FOREIGN KEY(branch_id,clan_id) REFERENCES clan_branch(id,clan_id)
);
CREATE TABLE parentage(
    id TEXT PRIMARY KEY NOT NULL, parent TEXT NOT NULL REFERENCES character(id),
    child TEXT NOT NULL REFERENCES character(id) CHECK(parent<>child),
    kind TEXT NOT NULL CHECK(kind IN ('血缘','收养')),
    start INTEGER NOT NULL, stop INTEGER CHECK(stop > start),
    descent TEXT NOT NULL CHECK(descent IN ('嫡','庶','未载')),
    legal_status TEXT NOT NULL, source TEXT NOT NULL,
    public INTEGER NOT NULL CHECK(public IN (0,1)),
    UNIQUE(parent,child,kind,start)
);
CREATE TABLE marriage(
    id TEXT PRIMARY KEY NOT NULL, spouse_a TEXT NOT NULL REFERENCES character(id),
    spouse_b TEXT NOT NULL REFERENCES character(id) CHECK(spouse_a<spouse_b),
    start INTEGER NOT NULL, stop INTEGER CHECK(stop > start),
    legal_status TEXT NOT NULL, source TEXT NOT NULL,
    public INTEGER NOT NULL CHECK(public IN (0,1)),
    UNIQUE(spouse_a,spouse_b,start)
);
CREATE INDEX clan_membership_person ON clan_membership(person,start);
CREATE INDEX parentage_child ON parentage(child,start);
CREATE INDEX parentage_parent ON parentage(parent,start);
CREATE INDEX marriage_spouse_b ON marriage(spouse_b,start);
