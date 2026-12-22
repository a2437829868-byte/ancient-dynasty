PRAGMA foreign_keys=ON;
CREATE TABLE district(id TEXT PRIMARY KEY,name TEXT UNIQUE,province TEXT,terrain TEXT,
 population INTEGER,regular INTEGER,reserve INTEGER,horses INTEGER,grain_t INTEGER,
 grain_mu INTEGER,cash_mu INTEGER,idle_mu INTEGER,liable INTEGER,ration_g INTEGER);
CREATE TABLE goods(name TEXT PRIMARY KEY,unit TEXT,lot INTEGER CHECK(lot>0),price INTEGER CHECK(price>0),kind TEXT);
CREATE TABLE resource(area TEXT REFERENCES district,product TEXT REFERENCES goods,annual INTEGER,
 unit TEXT,quantity INTEGER,PRIMARY KEY(area,product));
CREATE TABLE cohort(area TEXT REFERENCES district,kind TEXT,people INTEGER,PRIMARY KEY(area,kind));
CREATE TABLE land(area TEXT REFERENCES district,owner TEXT,mu INTEGER,PRIMARY KEY(area,owner));
CREATE TABLE fertility(grade TEXT PRIMARY KEY,kg_mu INTEGER,wen_mu INTEGER);
CREATE TABLE wage(job TEXT PRIMARY KEY,low_guan INTEGER,high_guan INTEGER);
CREATE TABLE living(level INTEGER PRIMARY KEY,label TEXT);
CREATE TABLE currency(name TEXT PRIMARY KEY,unit TEXT,amount INTEGER,wen INTEGER);
CREATE TABLE tax(name TEXT PRIMARY KEY,rate_bp INTEGER,base TEXT,central INTEGER,province INTEGER,
 prefecture INTEGER,local INTEGER,CHECK(central+province+prefecture+local=100));
CREATE TABLE exception(province TEXT,tax TEXT REFERENCES tax,royal_pct INTEGER,PRIMARY KEY(province,tax));
CREATE TABLE budget(side TEXT,item TEXT,wen INTEGER,grain_g INTEGER,PRIMARY KEY(side,item));
CREATE TABLE military_cost(item TEXT PRIMARY KEY,wan_guan INTEGER,notes TEXT);
CREATE TABLE assessment(area TEXT REFERENCES district,tax TEXT REFERENCES tax,wen INTEGER,grain_g INTEGER,
 PRIMARY KEY(area,tax));
CREATE TABLE market(area TEXT REFERENCES district,product TEXT REFERENCES goods,price INTEGER CHECK(price>0),
 last_day INTEGER,reference INTEGER,PRIMARY KEY(area,product));
CREATE TABLE hub(area TEXT PRIMARY KEY REFERENCES district,focus TEXT);
CREATE TABLE transport(mode TEXT PRIMARY KEY,rate INTEGER,speed INTEGER,capacity INTEGER,loss_bp INTEGER);
CREATE TABLE route(name TEXT PRIMARY KEY,origin TEXT REFERENCES district,dest TEXT REFERENCES district,
 mode TEXT REFERENCES transport,li INTEGER);
CREATE TABLE credit(kind TEXT PRIMARY KEY,min_bp INTEGER,max_bp INTEGER);
CREATE TABLE industry(name TEXT PRIMARY KEY,output TEXT REFERENCES goods,amount INTEGER,cost_wen INTEGER,tech TEXT);
CREATE TABLE ingredient(industry TEXT REFERENCES industry,product TEXT REFERENCES goods,amount INTEGER,
 PRIMARY KEY(industry,product));
CREATE TABLE firm(name TEXT PRIMARY KEY,area TEXT REFERENCES district,industry TEXT REFERENCES industry,
 capacity INTEGER,workers INTEGER,plant_wen INTEGER,equipment_wen INTEGER,debt_wen INTEGER);
CREATE TABLE statement(firm TEXT REFERENCES firm,item TEXT,wen INTEGER,PRIMARY KEY(firm,item));
CREATE TABLE opening(account TEXT,asset TEXT REFERENCES goods,qty INTEGER CHECK(qty>=0),PRIMARY KEY(account,asset));
CREATE TABLE balance(account TEXT,asset TEXT REFERENCES goods,qty INTEGER CHECK(qty>=0),PRIMARY KEY(account,asset));
CREATE TABLE journal(id TEXT PRIMARY KEY,day INTEGER,actor TEXT,kind TEXT,details TEXT);
CREATE TABLE movement(id INTEGER PRIMARY KEY,cmd TEXT REFERENCES journal,source TEXT,dest TEXT,
 asset TEXT REFERENCES goods,qty INTEGER CHECK(qty>0),CHECK(source<>dest));
CREATE VIEW entries AS SELECT cmd,source account,asset,-qty delta FROM movement
 UNION ALL SELECT cmd,dest,asset,qty FROM movement;
CREATE TABLE collected(year INTEGER,area TEXT REFERENCES district,tax TEXT REFERENCES tax,season TEXT,
 cmd TEXT REFERENCES journal,PRIMARY KEY(year,area,tax,season));
CREATE TABLE shipment(id TEXT PRIMARY KEY REFERENCES journal,route TEXT REFERENCES route,
 origin TEXT REFERENCES district,dest TEXT REFERENCES district,product TEXT REFERENCES goods,
 lots INTEGER,loss_g INTEGER,due INTEGER,delivered TEXT REFERENCES journal);
CREATE TABLE loan(id TEXT PRIMARY KEY REFERENCES journal,area TEXT REFERENCES district,
 kind TEXT REFERENCES credit,principal INTEGER,bp INTEGER,due INTEGER,interest INTEGER,repaid TEXT REFERENCES journal);
CREATE TABLE output(day INTEGER,firm TEXT REFERENCES firm,batches INTEGER,cmd TEXT REFERENCES journal PRIMARY KEY);
CREATE VIEW grain_balance AS SELECT id,name,province,population,regular,grain_t,
 grain_t*800-(population-regular)*240-regular*ration_g*365/1000 AS net_kg FROM district;
CREATE VIEW provincial AS SELECT province,sum(population) population,sum(regular) regular,
 sum(grain_t) grain_t,sum(net_kg) net_kg FROM grain_balance GROUP BY province;
CREATE VIEW fiscal AS SELECT side,sum(wen) wen,sum(grain_g) grain_g,
 sum(wen)+sum(grain_g)/60 equivalent_wen FROM budget GROUP BY side;
CREATE VIEW outstanding AS SELECT loan.* FROM loan WHERE repaid IS NULL;
CREATE TABLE issued(period INTEGER,subject TEXT,cmd TEXT REFERENCES journal,PRIMARY KEY(period,subject));
CREATE TABLE permit(actor TEXT,account TEXT,PRIMARY KEY(actor,account));
CREATE TABLE technology(firm TEXT REFERENCES firm,tech TEXT,PRIMARY KEY(firm,tech));
CREATE TABLE fulfillment(order_id INTEGER PRIMARY KEY,area TEXT REFERENCES district,product TEXT REFERENCES goods,
 lots INTEGER,price INTEGER,tax INTEGER,cmd TEXT REFERENCES journal);
CREATE VIEW net_profit AS SELECT firm,sum(wen) profit_wen FROM statement GROUP BY firm;
CREATE TABLE book(seq INTEGER PRIMARY KEY,cmd TEXT UNIQUE REFERENCES journal,
 account TEXT,area TEXT REFERENCES district,product TEXT REFERENCES goods,
 side TEXT CHECK(side IN ('买','卖')),price INTEGER CHECK(price>0),
 lots INTEGER CHECK(lots>0),remaining INTEGER CHECK(remaining>=0 AND remaining<=lots),
 cancelled TEXT REFERENCES journal);
CREATE INDEX book_lookup ON book(area,product,side,price,seq);
CREATE VIEW available_orders AS SELECT * FROM book WHERE cancelled IS NULL AND remaining>0;
CREATE TABLE fill(id INTEGER PRIMARY KEY,bid TEXT REFERENCES book(cmd),ask TEXT REFERENCES book(cmd),
 lots INTEGER CHECK(lots>0),price INTEGER,tax INTEGER,day INTEGER);
CREATE VIEW demand AS SELECT area,product,
 sum(CASE WHEN side='买' THEN remaining ELSE 0 END) AS bids,
 sum(CASE WHEN side='卖' THEN remaining ELSE 0 END) AS offers FROM available_orders GROUP BY area,product;
CREATE TABLE rent(kind TEXT PRIMARY KEY,min_pct INTEGER,max_pct INTEGER);
CREATE TABLE family_case(id TEXT PRIMARY KEY,people INTEGER,mu INTEGER,grade TEXT REFERENCES fertility,
 seed_bp INTEGER,loss_bp INTEGER,feed_bp INTEGER,food_kg INTEGER);
