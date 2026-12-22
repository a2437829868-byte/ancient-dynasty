# 庙堂与江湖 · Ancient Dynasty

> 以个人为视角，以家族为延续，在真实运转的古代帝国中经营一生。

**[立即试玩](#快速开始)** ｜ **[整体架构](docs/architecture/architecture.md)** ｜ **[开发路线](docs/development/roadmap.md)** ｜ **[完整文档](docs/README.md)** ｜ **[更新日志](CHANGELOG.md)**

《庙堂与江湖》是一款开发中的架空古代文字模拟游戏。目标是让玩家成为帝国中的一个真实人物，走上治国、仕途、从军、经商或家族经营之路。玩家与 NPC 共享同一套资源、信息与权限规则；官位不是万能权限，兵马需要钱粮，每个决策都应能追溯结果。

![皇帝视角 Alpha](alpha/preview.png)

## 世界设定

- **中华帝国**：定都直隶长安，天子姓周，十三州共一亿五千万人。
- **模拟尺度**：以 143 个郡市为完整模拟单位，县乡保留行政建制与官职，采用简化结算。
- **权力结构**：西凉王领八千铁骑守边，拥有地方任免与统兵权，仍受朝廷节制。

详见[帝国开局](docs/world/empire.md)与[十三州州郡志](docs/world/gazetteer.md)。人口、财赋和军籍等数值均为架空演示设定。

## 快速开始

### 皇帝视角 Alpha（推荐）

1. [下载家族事件试玩 ZIP](https://github.com/a2437829868-byte/ancient-dynasty/archive/refs/heads/phase3-family-wealth-readonly.zip) 并解压。
2. 安装 Python 3.11。
3. Windows 双击 [start-alpha.cmd](start-alpha.cmd)，或在项目根目录运行：

```sh
python -m dynasty.alpha
```

浏览器访问 <http://127.0.0.1:8767/>。可以批阅奏折、任免文武官员、调整税制、查看月报及人物档案。人物档案可查三代家族树、政权与直属树及现行权责；宗室的「宗谱」页仍可[登记和查阅宗正案卷](docs/systems/genealogy.md)。支持按日、旬、月与自动推进，使用本机独立存档。

[玩法手册](docs/play/alpha.md) · [人物档案](alpha/characters.png) · [御前交互](alpha/society.png)

### 十三州春荒（独立小游戏）

下载后在浏览器打开 [demo/index.html](demo/index.html)，无需 Python。九旬内通过官仓、跨州调粮和民间买粮救济三州，浏览器独立保存本局进度。

[试玩截图](demo/preview.png) · [调粮原型说明](docs/play/prototype.md)

## 当前开发进度

本试玩版本为皇帝视角 Alpha 与底层制度原型，开局数据版本仍为 0.0.6。下列区分已实现内容和规划，避免把设计目标误认为已有玩法。

| 系统 | 已实现或可调用 | 后续方向 |
| --- | --- | --- |
| [人物](docs/systems/characters.md) | 260 人、90 项属性、日程、成长与生命周期 | 家族、仕途和自主行动 |
| [家族与宗族](docs/systems/genealogy.md) | 有凭据的宗谱、婚育和监护，以及[只读家产、到账资金与旧债凭据](docs/systems/family-assets.md) | 分家、身故清算与继承 |
| [社会关系](docs/systems/society.md) | 有方向的关系、事件记忆、承诺、消息与调查 | 派系形成与自主决策 |
| [官制](docs/systems/government.md) | 官职、差遣、爵位、实际授权与待遇 | 科举、人才竞争、地方治理 |
| [经济](docs/systems/economy.md) | 143 个郡市、81 种商品、钱粮账本、财政与商运试算 | 季节生产、民间经营、技术扩散 |
| [军事](docs/systems/military.md) | 军籍、兵权、动员、军饷和军费试算 | 行军、补给、战损与战争 |
| [世界](docs/world/gazetteer.md) | 十三州行政区划、人口、地力与物产资料 | 多政权与外交 |

人物系统按七阶段推进：属性与生命周期 → 关系与事件记忆 → 家族与宗族 → 人才与仕途 → 自主人物 → 派系与朝局 → 夺嫡与跨代。正式进度见[路线与验收](docs/development/roadmap.md)，实际交付以[更新日志](CHANGELOG.md)为准。长期跨代模拟尚未完成。

## 项目结构

| 目录 | 用途 |
| --- | --- |
| `dynasty/` | 模拟规则、数据与运行入口 |
| `data/` | 开局设定、配置与各系统数据库 |
| `alpha/` | 皇帝视角试玩界面及截图 |
| `demo/` | 独立的十三州春荒小游戏 |
| `tests/` | 自动化测试 |
| `docs/` | [完整设计与开发文档](docs/README.md) |

### 文档导航

| 分类 | 入口 |
| --- | --- |
| 总体架构与开发规范 | [整体架构](docs/architecture/architecture.md) · [工程规范](docs/architecture/engineering.md) |
| 人物与制度 | [人物](docs/systems/characters.md) · [社会关系](docs/systems/society.md) · [官制表](docs/systems/offices.md) |
| 财政与军事 | [经济设计](docs/systems/economy.md) · [经济接口](docs/systems/economy-api.md) · [军制](docs/systems/military.md) · [军事接口](docs/systems/military-api.md) |
| 世界资料 | [帝国设定](docs/world/empire.md) · [地图与数据](docs/world/atlas.md) · [州郡志](docs/world/gazetteer.md) |
| 试玩与开发 | [Alpha](docs/play/alpha.md) · [原型](docs/play/prototype.md) · [开发路线](docs/development/roadmap.md) |

## 开发与验收

项目原型仅依赖 Python 标准库。在项目根目录运行：

```sh
python -m dynasty
python -m dynasty.scenario
python -m unittest discover -s tests -v
```

<details>
<summary>各系统命令行示例</summary>

```sh
python -m dynasty.economy --area 武威郡
python -m dynasty.economy --price 颍川郡 麦
python -m dynasty.military --unit 西凉铁骑
python -m dynasty.military --needs
python -m dynasty.offices --find 枢密院
python -m dynasty.offices --action 调粮
python -m dynasty.atlas --product 马 --province 凉州
python -m dynasty.demo
```

</details>

领域规则放在 `dynasty/`，入口只负责场景与输出。新增行为同时覆盖成功、拒绝与边界测试；史实规则记录适用年代与简化依据，数值记录单位和验收场景。不得提交玩家本机存档。

[详细工程规范](docs/architecture/engineering.md) · [开发日志](CHANGELOG.md)
