"""从经济库生成仅含十三州的离线试玩数据。"""

import json
import sqlite3
from contextlib import closing

from .endowment import SHI, TEMPLATE
from .scenario import load

TARGET = TEMPLATE.parents[1] / "demo" / "provinces.js"


def snapshot():
    with closing(sqlite3.connect(TEMPLATE.as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        states = {r["province"]: dict(r) for r in db.execute("SELECT * FROM provincial")}
        stock = dict(
            db.execute("""
            SELECT province,sum(qty) FROM district JOIN opening
            ON account='官仓/'||id AND asset='仓粮' GROUP BY province
        """)
        )
        treasury = db.execute("SELECT qty FROM opening WHERE account='国库' AND asset='文'").fetchone()[
            0
        ]
        ordered = []
        for row in load()["provinces"]:
            name = row["name"]
            ordered.append(
                {
                    **states[name],
                    "region": row["region"],
                    "resources": row["resources"],
                    "stock": stock[name] // SHI,
                }
            )
        return {"treasury": treasury // 1000, "states": ordered}


def script():
    return "const opening = " + json.dumps(snapshot(), ensure_ascii=False, indent=2) + ";\n"


if __name__ == "__main__":
    TARGET.write_text(script(), encoding="utf8", newline="\n")
