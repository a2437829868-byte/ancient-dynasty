"""中华帝国开局。运行 python -m dynasty.scenario 查看人口与政区。"""
import json
from dataclasses import dataclass
from pathlib import Path

from .atlas import read_rows, validate_rows

DEFAULT = Path(__file__).resolve().parents[1] / "data" / "zhonghua.json"


@dataclass(frozen=True)
class District:
    key: str
    level: str
    population: int
    house: str | None = None
    name: str | None = None

    @property
    def parent(self):
        return self.key.rpartition("/")[0] or None


def load(path=DEFAULT):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    data["commandery_data"] = read_rows(Path(path).with_name("commanderies.csv"))
    validate(data)
    return data


def children(parent, level, count, houses):
    base, remainder = divmod(parent.population, count)
    for i in range(1, count + 1):
        key = f"{parent.key}/{i}"
        yield District(key, level, base + (i <= remainder), houses.get(key))


def districts(data):
    """各级数字均为辖区汇总，统计总人口只可加总同一层。"""
    houses = {f["id"]: f["house"] for f in data["fiefs"]}
    for p in data["provinces"]:
        province = District(p["name"], "州", p["population"], name=p["name"])
        yield province
        for i in range(1, p["commanderies"] + 1):
            key = f"{province.key}/{i}"
            record = data["commandery_data"][key]
            cmd = District(key, "郡", record["population"], houses.get(key), record["name"])
            yield cmd
            for county in children(cmd, "县", data["counties_per_commandery"], houses):
                yield county
                yield from children(county, "乡", data["townships_per_county"], houses)


def controls_frontier(data, province, office):
    """旧版剧本展示辅助函数，实际命令须经 Government.can 校验。"""
    frontier = data["frontier"]
    if province != frontier["province"]:
        raise NotImplementedError("其他州的治理权尚未配置")
    return office == frontier["governor"]


def validate(data):
    provinces = data["provinces"]
    names = {p["name"] for p in provinces}
    if len(provinces) != 13 or len(names) != 13 or not {
        "直隶", "豫州", "兖州", "雍州", "凉州"
    } <= names:
        raise ValueError("十三州缺失或重复")
    if data["capital_province"] != "直隶" or data["levels"] != ["州", "郡", "县", "乡"]:
        raise ValueError("京畿或政区层级有误")
    counts = [data["counties_per_commandery"], data["townships_per_county"]]
    for p in provinces:
        counts.extend([p["population"], p["commanderies"]])
        if not p["resources"]:
            raise ValueError("州资源缺失")
    if any(type(n) is not int or n <= 0 for n in counts):
        raise ValueError("人口与区划数必须为正整数")
    if sum(p["population"] for p in provinces) != 150_000_000:
        raise ValueError("开局人口应为一亿五千万")
    if data["grades"] != [s + n + "品" for n in "一二三四五六七八九" for s in "正从"]:
        raise ValueError("九品十八阶顺序有误")
    if data["peerages"] != list("公侯伯子男") or data["above_peerages"] != "亲王":
        raise ValueError("爵序有误")
    frontier = data["frontier"]
    if (any(frontier.get(k) is not True for k in
            ("hereditary", "local_appointments", "military_command", "court_supervision"))
            or frontier["province"] != "凉州" or frontier["strength"] != 8000
            or frontier["governor"] == frontier["nominal_office"]
            or frontier["title"] != data["above_peerages"]):
        raise ValueError("凉州军政配置有误")
    validate_rows(data)
    legal = {d.key for d in districts(data) if d.level in ("郡", "县")}
    ids = {f["id"] for f in data["fiefs"]}
    if len(ids) != len(data["fiefs"]) or not ids <= legal:
        raise ValueError("封国重复或越界")
    if any(k.rpartition("/")[0] in ids for k in ids):
        raise ValueError("同一领土不能同时分封郡县")
    if 2 * sum(f["house"] == "军功世家" for f in data["fiefs"]) <= len(ids):
        raise ValueError("军功世家应占封国多数")


if __name__ == "__main__":
    scenario = load()
    print(f"{scenario['name']} · {scenario['capital_province']} · {scenario['capital']} · "
          f"天子姓{scenario['imperial_surname']}")
    for p in scenario["provinces"]:
        print(p["name"], f"{p['population']:,} 人", p["commanderies"], "郡",
              "、".join(p["resources"]))
    print(f"全国 {sum(p['population'] for p in scenario['provinces']):,} 人")
    b = scenario["frontier"]
    print(f"{b['province']}由{b['governor']}治理，{b['nominal_office']}无实权。"
          f"{b['force']}{b['strength']}人防御{b['threat']}。")
