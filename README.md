# 庙堂与江湖 · Ancient Dynasty

以个人为视角、家族为延续的古代文字模拟游戏。世界设定为架空的中华帝国，定都直隶长安，天子姓周。十三州共一亿五千万人，西凉王领八千铁骑守边。重点是让官员、商人和军队争用同一批有限资源，让玩家能查明每个结果的来由。

**[中华帝国开局设定](docs/empire.md)** · **[整体架构设计](docs/architecture.md)** · [工程与数据规范](docs/engineering.md) · [调粮原型](docs/prototype.md) · [开发路线与验收](docs/roadmap.md) · [开发日志](CHANGELOG.md)

**[模拟层级](docs/architecture.md#scale)** · **[结算频率](docs/architecture.md#cadence)**　以郡为最基层的完整模拟单位。县乡保留行政建制和官职，实行简化模拟。

## [中华帝国经济与财政制度大纲](docs/economy.md)

[经济与财政数据库](data/economy.db) · [接口与运行示例](docs/economy-api.md) · [钱粮分账试算](docs/economy.md#budget) · [西凉财政](docs/economy.md#liang)

143 个郡市、81 种商品。按郡查人口与地力，征税、拨粮、发饷、撮合订单、组织商运。西凉王府的公帑与王爵私俸分账。

~~~sh
python -m dynasty.economy
python -m dynasty.economy --area 武威郡
python -m dynasty.economy --price 颍川郡 麦
~~~

## [中华帝国军制大纲](docs/military.md)

已批准的设计涵盖 90 万常备军、150 万府兵、[十三州驻军](docs/military.md#map)、[军饷与军费](docs/military.md#pay)和[军事权限](docs/military.md#command)。军籍、兵权、动员与军费试算已可调用。

[军制数据库](data/military.db) · [配置](data/military.json) · [接口、数据字典和示例](docs/military-api.md)

~~~sh
python -m dynasty.military --province 全国
python -m dynasty.military --area 武威郡
python -m dynasty.military --unit 西凉铁骑
python -m dynasty.military --needs
~~~

## 官制与实际权力

[官制表](docs/offices.md) · [判权、俸禄与调用示例](docs/government.md) · [SQLite 数据库](data/offices.db) · [职权配置](data/offices.csv)

玩家与 AI 按相同的任职规则取得权力。西凉王世袭罔替，掌凉州兵权并自主任免地方官，仍受朝廷节制。

~~~sh
python -m dynasty.offices --find 枢密院
python -m dynasty.offices --action 调粮
python -m dynasty.offices --route 清贵
~~~

## 设计导航

| 玩法 | 设计章节 |
| --- | --- |
| 人物、家族、文武官、升迁与爵位 | [人物与家族](docs/architecture.md#people) · [官僚制度](docs/architecture.md#office) |
| 产业、经商、财政与技术扩散 | [经济与财政](docs/architecture.md#economy) · [科技](docs/architecture.md#tech) |
| 后勤、兵权、党争与皇位争夺 | [战争](docs/architecture.md#war) · [政治与继承](docs/architecture.md#court) |
| 信息差、NPC、操作方式与验收 | [自主决策](docs/architecture.md#ai) · [文字界面](docs/architecture.md#ui) · [旱灾推演](docs/architecture.md#scenario) |

## [十三州 · 143 郡完整地理与产出表](docs/gazetteer.md)

[郡级数据 CSV](data/commanderies.csv) · [数据口径与调用说明](docs/atlas.md)

~~~sh
python -m dynasty.atlas --area 京兆郡
python -m dynasty.atlas --product 马 --province 凉州
~~~

## 查看十三州开局

运行 `python -m dynasty.scenario` 查看首都、人口、各州物产与西凉军政安排。[剧本数据](data/zhonghua.json)为下方调粮示例提供有效辖区。

## 从一笔调粮开始

在项目根目录使用 Python 3.11 运行。原型只依赖标准库。

~~~sh
python -m dynasty
python -m unittest discover -s tests -v
~~~

第 0 日，州仓有粮 1000 石，边仓有粮 100 石。持有州仓调粮授权的官员发运 300 石。第 1 日这批粮仍在途中，第 2 日才可供边仓使用。试着在 `dynasty/__main__.py` 中改变调粮数或授权范围，观察拒绝原因。

当前版本为 0.0.6，提供经济与财政数据库、军籍、军令和府兵动员、官制数据库、运行时授权、待遇试算、开局数据和调粮示例。数据均为演示值，尚无交互界面、存档或完整朝代剧本。

## 开发约定

- 领域规则放在 `dynasty/`，入口只编排场景和输出。新增行为同时补成功、拒绝和边界测试。
- 变更史实规则时记录适用年代、史源与简化之处。修改数值时记录单位和验证场景。
- 在开发日志顶部记录实际交付、验证方法、已知限制和下一步。规划中的功能单列在路线图中。
