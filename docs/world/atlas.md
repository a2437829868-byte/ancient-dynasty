# 州郡数据调用说明 · 0.0.3

[州郡志](gazetteer.md) · [郡级 CSV](../../data/commanderies.csv) · [州级配置](../../data/zhonghua.json) · [Python 接口](../../dynasty/atlas.py)

## 口径

- 本版冻结十三州和 143 郡的编号、名称、开局人口、地貌和常年主要产出。州名为州键，郡编号沿用“州名/序号”。直隶/1 为京兆郡，长安位于该郡。既有封国、县乡编号保持不变。地名后续改动须保留键或迁移存档。
- [《汉书·地理志》](https://zh.wikisource.org/wiki/漢書/卷028下)提供关中、陇右、河西诸郡等地名和地貌线索，[《史记·货殖列传》](https://zh.wikisource.org/wiki/史記/卷129)提供区域物产方向。汉代郡名、县名及山川名经过改编，辖属、地理分区、人口和产量均为架空游戏配置。
- 保持各州人口不变。都城、平原、灌区和交通节点赋予较高的人口权重，边塞、高山和荒漠较低，州内归一到万人后固定。县乡仍按郡人口均分。直隶的 1200 万人包含京兆郡的 260 万人，京兆人口不能当作长安城内人口。
- 每郡三项主要产出。第一项是主要口粮，基线按地貌与耕地条件设置人均年毛产 92–454 公斤，再乘人口折成吨。其余两项按资源条件单独设定，可能含第二种粮食。数值用于供需试算，尚未经过长期平衡测试。未列商品在当前模型中计零，不代表当地无法生产。
- 粮豆统计合并麦、粟、稻、大豆的原粮重量，不折算热量。全国年产 53,642,170 吨，人均约 357.6 公斤。种粮、加工损失、饲料、税收、消费和外运尚未扣除。产量是年度流量，不能在开局记入库存，也不能在生产系统结算后再次入库。
- 马按匹、牛按头、羊按只计年出栏，其他商品按吨计。马需另经筛选和训练才能补入骑兵。铁矿、铜矿为原矿，漆为生漆，木材按质量记录。州级 resources 是原有资源方向标签，数值查询统一使用 annual，桑蚕对应实物蚕茧。
- 经济系统应将基线作为校准目标，实际产出再由劳力、地力、灾害、技术与投入决定。游戏内计价或征税换算石、斤时需另设单位表。

## 文件与查询

CSV 采用 UTF-8。id 为唯一郡编号，name 为全称，population 为人数，geography 为地貌描述。product1 至 product3 分别与 annual1 至 annual3 配对。州级年产不另抄一份，由郡逐品汇总。查询返回的数据只供读取。

~~~sh
python -m dynasty.atlas --area 京兆郡
python -m dynasty.atlas --area 直隶/1
python -m dynasty.atlas --area 凉州
python -m dynasty.atlas --product 马 --province 凉州
python -m dynasty.atlas --product 铁矿 --level 州
python -X utf8 -m dynasty.atlas --all
~~~

命令返回 JSON，包含 units 单位表与 areas 地区数组。全量导出有 156 条记录，全国统计只选一个级别。按产出查询默认按年产降序，同量按编号。无出产返回空数组，未知商品或辖区报错。

~~~python
from dynasty.scenario import load
from dynasty.atlas import areas, lookup, producers, UNITS

world = load()
capital = lookup(world, world["capital_commandery"])
assert capital["name"] == "京兆郡"
assert lookup(world, "凉州")["annual"]["马"] == 22600
assert UNITS["马"] == "匹"
leaders = producers(world, "铁矿", level="州")
liang = [r for r in areas(world) if r["level"] == "郡" and r["province"] == "凉州"]
~~~

改动基线后在项目根目录运行 `python -m dynasty.gazetteer` 重新生成州郡志，再运行 `python -m unittest discover -s tests -v`。同时检查封国人口、产量示例和版本说明。
