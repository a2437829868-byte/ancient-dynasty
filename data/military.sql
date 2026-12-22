PRAGMA foreign_keys=ON;
CREATE TABLE area(id TEXT PRIMARY KEY,name TEXT UNIQUE,province TEXT,population INTEGER NOT NULL,
 reserve INTEGER NOT NULL CHECK(reserve>=0),terrain TEXT);
CREATE TABLE resource(area TEXT REFERENCES area,product TEXT,annual INTEGER,unit TEXT,PRIMARY KEY(area,product));
CREATE TABLE post(id TEXT PRIMARY KEY,grade TEXT,annual_wen INTEGER,rice_shi INTEGER,allowance_pct INTEGER);
CREATE TABLE echelon(name TEXT PRIMARY KEY,strength TEXT,subunits TEXT,commander TEXT,grade TEXT);
CREATE TABLE command_rule(action TEXT,role TEXT,rule TEXT,PRIMARY KEY(action,role));
CREATE TABLE pay(category TEXT PRIMARY KEY,annual_wen INTEGER);
CREATE TABLE premium(name TEXT PRIMARY KEY,pct INTEGER);
CREATE TABLE budget(item TEXT PRIMARY KEY,wan_guan INTEGER,notes TEXT);
CREATE TABLE equipment(name TEXT PRIMARY KEY,price_wen INTEGER,years INTEGER);
CREATE TABLE arm(name TEXT PRIMARY KEY,category TEXT,kit TEXT,purpose TEXT,cost_index REAL);
CREATE TABLE horse_grade(name TEXT PRIMARY KEY,share_pct INTEGER,price_guan TEXT,purpose TEXT);
CREATE TABLE horse_stock(kind TEXT PRIMARY KEY,heads INTEGER);
CREATE TABLE parameter(name TEXT PRIMARY KEY,value INTEGER);
CREATE TABLE unit(id TEXT PRIMARY KEY,name TEXT UNIQUE,branch TEXT,establishment INTEGER,
 registry TEXT,commander TEXT REFERENCES post,mission TEXT,base TEXT);
CREATE TABLE detachment(name TEXT PRIMARY KEY,alias TEXT UNIQUE,kind TEXT,mission TEXT);
CREATE TABLE battalion(id TEXT PRIMARY KEY,unit TEXT NOT NULL REFERENCES unit,area TEXT NOT NULL REFERENCES area,
 strength INTEGER NOT NULL CHECK(strength=500),arm TEXT NOT NULL REFERENCES arm,
 special TEXT REFERENCES detachment,pay_class TEXT REFERENCES pay,duty TEXT);
CREATE INDEX by_unit ON battalion(unit);
CREATE INDEX by_area ON battalion(area);
CREATE INDEX by_special ON battalion(special);
CREATE TABLE vessel(unit TEXT REFERENCES unit,kind TEXT,ships INTEGER,PRIMARY KEY(unit,kind));
CREATE TABLE officer_scale(post TEXT PRIMARY KEY REFERENCES post,per_command INTEGER);
CREATE TABLE service(unit TEXT PRIMARY KEY REFERENCES unit,tradition INTEGER,morale INTEGER,training INTEGER,
 experience INTEGER,discipline INTEGER,organization INTEGER,fatigue INTEGER,missed_pay_months INTEGER,
 enrolled INTEGER,present INTEGER,fit INTEGER,food_days INTEGER,ready_mounts INTEGER);
CREATE TABLE allegiance(unit TEXT REFERENCES unit,dimension TEXT,value INTEGER CHECK(value BETWEEN 0 AND 100),
 PRIMARY KEY(unit,dimension));
CREATE TABLE history(id INTEGER PRIMARY KEY,unit TEXT REFERENCES unit,day INTEGER,event TEXT,details TEXT);
CREATE TABLE decree(id INTEGER PRIMARY KEY,issuer TEXT,actor TEXT,target TEXT,destination TEXT REFERENCES area,
 until_day INTEGER,used INTEGER DEFAULT 0);
CREATE TABLE orders(id INTEGER PRIMARY KEY,actor TEXT,target TEXT,destination TEXT REFERENCES area,
 day INTEGER,authority TEXT,decree INTEGER UNIQUE REFERENCES decree,closed_day INTEGER);
CREATE TABLE assigned(battalion TEXT REFERENCES battalion,order_id INTEGER REFERENCES orders,
 PRIMARY KEY(order_id,battalion));
CREATE TABLE callup(id INTEGER PRIMARY KEY,actor TEXT,area TEXT REFERENCES area,people INTEGER CHECK(people>0),
 day INTEGER,released_day INTEGER);
CREATE VIEW active_assignment AS SELECT a.* FROM assigned a JOIN orders o ON a.order_id=o.id WHERE o.closed_day IS NULL;
CREATE TRIGGER one_active_order BEFORE INSERT ON assigned
 WHEN EXISTS (SELECT 1 FROM active_assignment WHERE battalion=NEW.battalion)
 BEGIN SELECT RAISE(ABORT,'营已有未结军令'); END;
CREATE VIEW roster AS
 SELECT b.*,u.name AS banner,u.branch,u.registry,u.commander,r.name AS area_name,r.province,
 a.category,x.order_id,
 CASE WHEN b.pay_class='西凉铁骑' THEN '封王/西凉王'
      WHEN b.pay_class='殿前六直' THEN '殿前司/殿前都指挥使'
      ELSE u.commander END AS duty_commander FROM battalion b JOIN unit u ON u.id=b.unit
 JOIN area r ON r.id=b.area JOIN arm a ON a.name=b.arm LEFT JOIN active_assignment x ON b.id=x.battalion;
CREATE VIEW garrison AS
 SELECT a.*,s.regular,s.horses,s.free,s.regular*(SELECT value FROM parameter WHERE name='口粮克') AS ration_g_day,
 coalesce(c.called,0) AS called,a.reserve-coalesce(c.called,0) AS reserve_left,
 a.population-s.regular-coalesce(c.called,0) AS non_serving
 FROM area a JOIN (SELECT area,sum(strength) regular,sum(CASE WHEN category='骑兵' THEN strength ELSE 0 END) horses,
 sum(CASE WHEN order_id IS NULL THEN strength ELSE 0 END) free FROM roster GROUP BY area) s ON s.area=a.id
 LEFT JOIN (SELECT area,sum(people) called FROM callup WHERE released_day IS NULL GROUP BY area) c ON c.area=a.id;
CREATE VIEW province_summary AS
 SELECT province,sum(population) population,sum(regular) regular,sum(reserve) reserve,sum(free) free,
 sum(called) called,sum(reserve_left) reserve_left,sum(non_serving) non_serving FROM garrison GROUP BY province;
CREATE VIEW supply AS
 SELECT g.id,g.name,g.province,g.regular,g.horses,
 sum(CASE WHEN r.product IN ('稻','麦','粟','大豆') THEN r.annual ELSE 0 END) grain_t,
 sum(CASE WHEN r.product='马' THEN r.annual ELSE 0 END) horse_output,
 sum(CASE WHEN r.product='牧草' THEN r.annual ELSE 0 END) forage_t,
 sum(CASE WHEN r.product='铁矿' THEN r.annual ELSE 0 END) ore_t,
 sum(CASE WHEN r.product='木材' THEN r.annual ELSE 0 END) timber_t,
 g.ration_g_day*365/1000000.0 AS ration_t_year
 FROM garrison g JOIN resource r ON g.id=r.area GROUP BY g.id;
CREATE VIEW payroll_basis AS
 SELECT s.post,s.per_command,p.grade,p.annual_wen,p.rice_shi,p.allowance_pct
 FROM officer_scale s JOIN post p ON p.id=s.post;
