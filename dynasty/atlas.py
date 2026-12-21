"""开局地理与常年产出。只读取基线，不写入世界库存。"""
import argparse
import csv
import json
from collections import Counter
from pathlib import Path

UNITS = {k: "吨" for k in "麦 粟 大豆 稻 麻 蚕茧 铁矿 铜矿 木材 漆 玉石 鱼 牧草 海盐 池盐 井盐".split()}
UNITS.update({"马": "匹", "牛": "头", "羊": "只"})
GRAINS = ("麦", "粟", "稻", "大豆")


def read_rows(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        records = {}
        for r in csv.DictReader(stream):
            key = r["id"]
            if key in records:
                raise ValueError(f"郡编号重复 {key}")
            records[key] = dict(name=r["name"], geography=r["geography"],
                                population=int(r["population"]),
                                annual={r[f"product{i}"]: int(r[f"annual{i}"])
                                        for i in range(1, 4)})
    return records


def validate_rows(data):
    records = data["commandery_data"]
    expected = {f"{p['name']}/{i}" for p in data["provinces"]
                for i in range(1, p["commanderies"] + 1)}
    if set(records) != expected:
        raise ValueError("郡编号与州辖郡数不符")
    capital = data["capital_commandery"]
    if capital not in records or capital.split("/")[0] != data["capital_province"]:
        raise ValueError("都城所在郡无效")
    names = set()
    for key, r in records.items():
        if not r["name"].endswith("郡") or r["name"] in names or not r["geography"].strip():
            raise ValueError(f"郡名或地理特性错误 {key}")
        names.add(r["name"])
        if type(r["population"]) is not int or r["population"] <= 0:
            raise ValueError(f"郡人口无效 {key}")
        if len(r["annual"]) != 3 or any(
            k not in UNITS or type(v) is not int or v <= 0 for k, v in r["annual"].items()
        ):
            raise ValueError(f"产出无效 {key}")
    for p in data["provinces"]:
        if sum(r["population"] for k, r in records.items()
               if k.split("/")[0] == p["name"]) != p["population"]:
            raise ValueError(f"{p['name']}郡人口合计不符")


def areas(data):
    """每州后接所属郡。仅汇总同种商品，按编号排列。"""
    records = data["commandery_data"]
    for p in data["provinces"]:
        province = p["name"]
        children = []
        totals = Counter()
        for i in range(1, p["commanderies"] + 1):
            key = f"{province}/{i}"
            r = records[key]
            totals.update(r["annual"])
            children.append(dict(id=key, level="郡", province=province, **r))
        yield dict(id=province, name=province, level="州", province=province,
                   population=p["population"], geography=p["region"], annual=dict(totals))
        yield from children


def lookup(data, key):
    for r in areas(data):
        if key in (r["id"], r["name"]):
            return r
    raise KeyError(key)


def producers(data, product, province=None, level="郡"):
    if product not in UNITS:
        raise KeyError(product)
    if level not in ("州", "郡"):
        raise ValueError(level)
    if province is not None and province not in {p["name"] for p in data["provinces"]}:
        raise KeyError(province)
    return sorted((r for r in areas(data) if r["level"] == level and
                   (province is None or r["province"] == province) and product in r["annual"]),
                  key=lambda r: (-r["annual"][product], r["id"]))


def main():
    from .scenario import load
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--area", help="州名、郡名或郡编号")
    group.add_argument("--product", choices=sorted(UNITS))
    group.add_argument("--all", action="store_true")
    parser.add_argument("--province", help="限定产出所在州")
    parser.add_argument("--level", choices=["州", "郡"], default="郡")
    args = parser.parse_args()
    data = load()
    try:
        if args.province and not args.product:
            parser.error("--province 仅用于产出查询")
        if args.area:
            result = [lookup(data, args.area)]
        elif args.product:
            result = producers(data, args.product, args.province, args.level)
        else:
            result = list(areas(data))
    except KeyError as exc:
        parser.error(f"未知地区 {exc}")
    print(json.dumps({"units": UNITS, "areas": result}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
