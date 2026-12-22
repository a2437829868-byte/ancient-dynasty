"""官署查询与官制表生成。"""
import argparse
from pathlib import Path

from .bureaucracy import connect


def handbook(db):
    lines = ["# 中华帝国官制表", "",
             "[调用与判权规则](government.md) · [原始职官表](../../data/offices.csv)", "",
             "名额按机构和辖区计算，* 表示按需。品阶栏为建议职品，个人俸禄按官资计算。"
             "同名职位须附机构名。无固定品阶包括未入流、加衔及差遣。", "",
             "## 文武散阶与本俸", "",
             "| 序号 | 品阶 | 文散官 | 武散官 | 月俸（贯） | 年米（石） |",
             "|---:|---|---|---|---:|---:|"]
    for r in db.execute("SELECT * FROM grade ORDER BY no"):
        lines.append("| " + " | ".join(map(str,r)) + " |")
    lines += ["", "## 爵禄与勋秩", ""]
    for table in ("peerage", "merit"):
        for num, name, amount in db.execute(f"SELECT * FROM {table}"):
            label = f"{num}（{name}）" if table == "peerage" else f"{num}转 {name}"
            lines.append(f"- {label}，年给 {amount} 贯")
        lines.append("")
    lines += ["## 典型履历", ""]
    for route, in db.execute("SELECT DISTINCT route FROM track"):
        steps = db.execute("SELECT office FROM track WHERE route=? ORDER BY step", (route,))
        lines.append(f"- **{route}**　" + " → ".join(s[0] for s in steps))
    previous = None
    for r in db.execute("SELECT * FROM directory ORDER BY org,grade_no IS NULL,grade_no,id"):
        if previous != r["org"]:
            previous = r["org"]
            lines += ["", f"## {previous}", "",
                      "| 职名 | 类型 | 职品 | 名额 | 职贴 | 法定权项 | 说明或兵额 |",
                      "|---|---|---|---|---:|---|---|"]
        lines.append(f"| {r['name']} | {r['kind']} | {r['grade'] or '—'} | "
                     f"{r['slots']} | {r['allowance_pct']}% | {r['actions'] or '无行政权'} | "
                     f"{r['note']} |")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--find")
    group.add_argument("--action")
    group.add_argument("--route")
    group.add_argument("--handbook", action="store_true")
    args = parser.parse_args()
    db = connect()
    if args.handbook:
        Path("docs/systems/offices.md").write_text(handbook(db), encoding="utf8", newline="\n")
        return
    if args.route:
        rows = db.execute("SELECT step,office FROM track WHERE route=? ORDER BY step", (args.route,))
    else:
        condition = ("id IN (SELECT office FROM power WHERE action=?)" if args.action
                     else "instr(id,?)>0")
        rows = db.execute("SELECT id,kind,grade,scope,allowance_pct,slots,actions,note "
                          "FROM directory WHERE " + condition + " ORDER BY id",
                          (args.action or args.find,))
    print(" | ".join(d[0] for d in rows.description))
    for row in rows:
        print(" | ".join("—" if v is None else str(v) for v in row))


if __name__ == "__main__":
    main()
