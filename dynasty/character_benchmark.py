"""在独立世界推演三十年，不读取或写入玩家存档。"""

import argparse
from contextlib import closing
from time import perf_counter

from .reign import Reign


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--gifts", action="store_true", help="每月尝试向同一位在职官员赏赐十贯")
    args = parser.parse_args()
    start = perf_counter()
    with closing(Reign(617)) as game:
        for year in range(1, 31):
            if args.gifts:
                for _ in range(12):
                    if game.characters.ended:
                        break
                    if game.emperor not in game.g.unavailable:
                        a = next(
                            p["id"]
                            for p in game.people.values()
                            if p["alive"] and p["post"] and p["grade"] and p["kind"] in ("文", "武")
                        )
                        game.act({"kind": "social", "actor": a, "op": "赏赐财物", "amount": 10})
                    game.act({"kind": "advance", "step": "月"})
            else:
                game.advance("年")
            assert game.social.sql("pragma foreign_key_check").fetchone() is None
            occupied = {a for a, p in game.people.items() if p["post"]}
            assert len(game.people) == 260
            assert len(occupied) == len(game.g._active())
            assert all(game.people[a]["alive"] for a in occupied)
            for actor, person in game.people.items():
                if person["status"] in ("已故", "失能"):
                    assert actor in game.g.unavailable
            assert all(
                0 <= s["base"] <= 100
                for r in game.characters.rows.values()
                for s in r["skills"].values()
            )
            if year % 5 == 0 or game.characters.ended:
                deaths = sum(p["status"] == "已故" for p in game.people.values())
                print(
                    f"第{game.g.day}日，死亡{deaths}人，在任{len(occupied)}人，耗时{perf_counter() - start:.2f}秒"
                )
            if game.characters.ended:
                break


if __name__ == "__main__":
    main()
