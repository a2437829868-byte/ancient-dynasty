PRAGMA foreign_keys=ON;
CREATE TABLE aptitude_definition(name TEXT PRIMARY KEY, effect TEXT NOT NULL);
CREATE TABLE skill_category(name TEXT PRIMARY KEY);
CREATE TABLE skill_definition(name TEXT PRIMARY KEY, category TEXT REFERENCES skill_category, curve TEXT);
CREATE TABLE skill_dependency(skill TEXT REFERENCES skill_definition, aptitude TEXT REFERENCES aptitude_definition, PRIMARY KEY(skill,aptitude));
CREATE TABLE personality_definition(name TEXT PRIMARY KEY, preference TEXT NOT NULL);
CREATE TABLE task_definition(name TEXT PRIMARY KEY, difficulty INTEGER CHECK(difficulty BETWEEN 0 AND 100));
CREATE TABLE task_skill_weight(task TEXT REFERENCES task_definition, skill TEXT REFERENCES skill_definition, weight INTEGER CHECK(weight>0), PRIMARY KEY(task,skill));
CREATE TABLE growth_rule(minimum INTEGER PRIMARY KEY, xp INTEGER CHECK(xp>0));
CREATE TABLE age_curve(minimum INTEGER PRIMARY KEY, stage TEXT, mental INTEGER, physical INTEGER, learning INTEGER, risk_per_million INTEGER);
CREATE TABLE trait_definition(name TEXT PRIMARY KEY, source TEXT, rule TEXT, conflict TEXT);
CREATE TABLE trait_effect(trait TEXT PRIMARY KEY REFERENCES trait_definition, target TEXT, delta INTEGER);
CREATE TABLE condition_definition(name TEXT PRIMARY KEY, kind TEXT, part TEXT, duration INTEGER, burden INTEGER);
CREATE TABLE character(id TEXT PRIMARY KEY,name TEXT,sex TEXT,birth_day INTEGER,home TEXT,kind TEXT,alive INTEGER,status TEXT,location TEXT);
CREATE TABLE character_aptitude(actor TEXT REFERENCES character, name TEXT REFERENCES aptitude_definition,value INTEGER CHECK(value BETWEEN 0 AND 100),PRIMARY KEY(actor,name));
CREATE TABLE character_personality(actor TEXT REFERENCES character,name TEXT REFERENCES personality_definition,value INTEGER CHECK(value BETWEEN 0 AND 100),PRIMARY KEY(actor,name));
CREATE TABLE character_skill(actor TEXT REFERENCES character,name TEXT REFERENCES skill_definition,
 base REAL CHECK(base BETWEEN 0 AND 100),potential REAL CHECK(potential BETWEEN 0 AND 100),
 proficiency REAL CHECK(proficiency BETWEEN 0 AND 100),effective REAL CHECK(effective BETWEEN 0 AND 100),
 experience REAL,recent REAL,last_used INTEGER,PRIMARY KEY(actor,name));
CREATE TABLE character_trait(actor TEXT REFERENCES character,name TEXT REFERENCES trait_definition,start INTEGER,expires INTEGER,source TEXT,PRIMARY KEY(actor,name));
CREATE TABLE physical_state(actor TEXT PRIMARY KEY REFERENCES character,health REAL,energy REAL,fatigue REAL,nutrition REAL);
CREATE TABLE mental_state(actor TEXT PRIMARY KEY REFERENCES character,stress REAL);
CREATE TABLE character_condition(actor TEXT REFERENCES character,name TEXT REFERENCES condition_definition,start INTEGER,remaining INTEGER,PRIMARY KEY(actor,name));
CREATE TABLE daily_schedule(actor TEXT PRIMARY KEY REFERENCES character,sleep INTEGER,work INTEGER,study INTEGER,training INTEGER,private INTEGER,subject TEXT REFERENCES skill_definition,drill TEXT REFERENCES skill_definition,
 CHECK(sleep+work+study+training+private=24 AND min(sleep,work,study,training,private)>=0));
CREATE TABLE character_history(actor TEXT REFERENCES character,ordinal INTEGER,note TEXT,PRIMARY KEY(actor,ordinal));
CREATE TABLE life_event(actor TEXT REFERENCES character,day INTEGER,note TEXT);
CREATE TABLE activity_log(actor TEXT REFERENCES character,day INTEGER,days INTEGER,work INTEGER,study INTEGER,training INTEGER,rest INTEGER);
CREATE TABLE experience_log(actor TEXT REFERENCES character,day INTEGER,skill TEXT REFERENCES skill_definition,source TEXT,hours REAL,xp REAL,change REAL);
CREATE INDEX by_person ON experience_log(actor,day);
CREATE VIEW ability AS SELECT c.id,c.name,d.category,s.name AS skill,s.base,s.effective,s.potential,s.proficiency,s.experience
 FROM character c JOIN character_skill s ON c.id=s.actor JOIN skill_definition d ON s.name=d.name;
