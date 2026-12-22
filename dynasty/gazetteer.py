"""在仓库根目录运行 python -m dynasty.gazetteer 更新州郡志。"""
from pathlib import Path

from .atlas import GRAINS, UNITS, areas
from .scenario import load


def render(data):
    rows = list(areas(data))
    provinces = [r for r in rows if r["level"] == "州"]
    def grain(r):
        return sum(r["annual"].get(g, 0) for g in GRAINS)
    def goods(r):
        return "、".join(f"{k} {v:,}{UNITS[k]}" for k, v in r["annual"].items())
    lines = [
        "# 中华帝国州郡志", "",
        "[世界设定](empire.md) · [郡级原表](../../data/commanderies.csv) · [查询说明](atlas.md)", "",
        "开局基线。人口单位为人，粮豆合计为吨/年。每州产出由辖郡汇总，州郡不可重复相加。", "",
        "| 州 | 地理 | 郡数 | 人口 | 粮豆合计 |",
        "| --- | --- | ---: | ---: | ---: |",
    ]
    for r in provinces:
        name = r["name"]
        count = sum(x["level"] == "郡" and x["province"] == name for x in rows)
        lines.append(f"| [{name}](#{name}) | {r['geography']} | {count} | "
                     f"{r['population']:,} | {grain(r):,} |")
    lines.append(f"| 全国 | | {len(rows)-len(provinces)} | "
                 f"{sum(p['population'] for p in provinces):,} | "
                 f"{sum(map(grain, provinces)):,} |")
    for r in rows:
        if r["level"] == "州":
            lines.extend(["", f"## {r['name']}", "",
                          f"{r['geography']}，人口 {r['population']:,} 人。", "",
                          "常年产出（含所辖各郡）：" + goods(r) + "。", "",
                          "| 编号 | 郡名 | 人口 | 地理特性 | 主要年产出 |",
                          "| --- | --- | ---: | --- | --- |"])
        else:
            note = f"（帝都{data['capital']}）" if r["id"] == data["capital_commandery"] else ""
            lines.append(f"| {r['id']} | {r['name']}{note} | {r['population']:,} | "
                         f"{r['geography']} | {goods(r)} |")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    Path("docs/world/gazetteer.md").write_text(render(load()), encoding="utf-8", newline="\n")
