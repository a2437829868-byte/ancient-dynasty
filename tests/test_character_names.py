import json
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from dynasty.alpha import PORTRAITS, Session, fingerprint, portrait_url
from dynasty.reign import Reign


class NameTests(unittest.TestCase):
    def test_legacy_men_stats_and_sex_unchanged_and_new_roster_unique(self):
        for seed in (617, 618, 30709):
            with closing(Reign(seed)) as new, closing(Reign(seed)) as again, closing(Reign(seed, names_version=1)) as legacy:
                self.assertEqual(new.people, again.people)
                self.assertEqual(len({p["name"] for p in new.people.values()}), len(new.people))
                self.assertEqual(new.people.keys(), legacy.people.keys())
                for actor,p in new.people.items():
                    original=legacy.people[actor]
                    self.assertEqual({**p,"name":original["name"]},original)
                    if p["sex"]=="男":
                        self.assertEqual(p["name"],original["name"])
                    else:
                        self.assertNotEqual(p["name"],original["name"])

    def test_existing_family_save_keeps_old_names_even_after_new_save(self):
        with tempfile.TemporaryDirectory() as tmp, closing(Reign(names_version=1)) as legacy:
            folder=Path(tmp)
            original=folder/"1.json"
            original.write_text(json.dumps(dict(version=fingerprint(previous_family=True),day=0,
                seed=617,actions=[],migration=0,social_start=0)))
            before=original.read_bytes()
            session=Session(folder)
            session.game.close()
            session.game=session.read("1")
            with closing(session.game):
                self.assertEqual(session.game.people,legacy.people)
                session.save("2")
                with closing(session.read("2")) as resumed:
                    self.assertEqual(resumed.people,legacy.people)
                self.assertEqual(original.read_bytes(),before)

    def test_all_portraits_match_both_supported_name_versions(self):
        for version in (1,2):
            with closing(Reign(names_version=version)) as g:
                self.assertEqual(len(PORTRAITS),27)
                for actor,p in g.people.items():
                    url=portrait_url(actor,p,g.seed)
                    self.assertEqual(bool(url),actor in PORTRAITS)
                    self.assertIsNone(portrait_url(actor,{**p,"name":"冒名者"},g.seed))
                    self.assertIsNone(portrait_url(actor,{**p,"sex":"男" if p["sex"]=="女" else "女"},g.seed))

    def test_birth_names_version_does_not_change_child_identity_or_sex(self):
        results={}
        for seed in range(617,625):
            same=[]
            for version in (1,2):
                with closing(Reign(seed,names_version=version)) as g:
                    a=g.emperor
                    b=next(i for i,p in g.people.items() if p["sex"]=="女" and p["kind"]!="宗室" and 18<=p["age"]<=40)
                    g.act(dict(kind="family",op="婚姻",actor=a,other=b,evidence="宗正案001",attested=True))
                    g.act(dict(kind="advance",step="日"))
                    g.act(dict(kind="family",op="出生",actor=a,evidence="宗正案002",attested=True))
                    g.act(dict(kind="advance",step="年"))
                    baby=next(p for p in g.people.values() if p["id"].startswith("N"))
                    same.append(baby.copy())
            a,b=same
            results[a["sex"]]=True
            self.assertEqual(a,{**b,"name":a["name"]})
            self.assertEqual(a["name"]==b["name"],a["sex"]=="男")
            if len(results)==2:
                break
        self.assertEqual(set(results), {"女","男"})
