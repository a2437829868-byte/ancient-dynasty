import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from dynasty.alpha import PORTRAITS, ROOT, STATIC, Session, portrait_url
from dynasty.reign import Reign


class PortraitTests(unittest.TestCase):
    def test_casting_assets_and_public_state_match(self):
        with tempfile.TemporaryDirectory() as folder:
            session = Session(Path(folder))
            with closing(session.game):
                public = session.state()["people"]
                self.assertEqual(len(PORTRAITS), 27)
                self.assertEqual(sum(bool(person["portrait"]) for person in public.values()), 27)
                for key, spec in PORTRAITS.items():
                    person = public[key]
                    self.assertEqual((person["name"], person["sex"]), (spec.get("revised_name", spec["name"]), spec["sex"]))
                    filename, mime = STATIC[person["portrait"]]
                    asset = (ROOT / filename).read_bytes()
                    self.assertEqual((asset[:4], asset[8:12], mime), (b"RIFF", b"WEBP", "image/webp"))

    def test_regenerated_or_mismatching_people_get_fallback(self):
        with closing(Reign(618)) as other:
            for actor, person in other.people.items():
                if PORTRAITS.get(actor, {}).get("default_seed_only"):
                    self.assertIsNone(portrait_url(actor, person, 618))
                self.assertIsNone(portrait_url(actor, dict(person, name="他人"), 617))
