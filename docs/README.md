# 《庙堂与江湖》文档索引

[项目首页](../README.md) · [开发日志](../CHANGELOG.md)

先按问题选入口，不用从头通读所有文档：

| 我想了解 | 从这里开始 |
| --- | --- |
| 先玩一局 | [景和朝 · 皇帝视角 Alpha](play/alpha.md) 或 [十三州春荒 Demo](../demo/index.html) |
| 了解游戏怎么运转 | [整体架构](architecture/architecture.md) → [开局设定](world/empire.md) → 下表对应系统 |
| 接手开发 | [工程与数据规范](architecture/engineering.md) → [当前路线与验收](development/roadmap.md) → 对应系统接口 |
| 查已交付内容、测试与限制 | [开发日志](../CHANGELOG.md)，再读相关实现说明；不要把总体架构中的目标当作已上线功能 |

## 一、总体架构与技术规范

- [整体架构](architecture/architecture.md)：世界、人物、官制、经济、科技、军事、朝局与 NPC 的目标设计；含[模拟层级](architecture/architecture.md#scale)、[结算频率](architecture/architecture.md#cadence)及[旱灾联动验收](architecture/architecture.md#scenario)。
- [工程架构与数据规范](architecture/engineering.md)：代码与数据库边界、命令与事件、时间推进、复现与性能约定。

## 二、各系统：设计、资料与实现

| 系统 | 设计与资料 | 已实现的用法与数据 |
| --- | --- | --- |
| 人物与家族 | [人物与家族总体设计](architecture/architecture.md#people) · [七阶段路线](development/roadmap.md#人物系统七阶段与-dot-交接) | [第一阶段：属性与生命周期](systems/characters.md) · [第二阶段：人际关系与事件记忆](systems/society.md) · [第三阶段：宗谱与家事登记](systems/genealogy.md) · [宗正资产簿](systems/family-assets.md) |
| 官制与权力 | [官僚制度设计](architecture/architecture.md#office) · [中华帝国官制表](systems/offices.md) | [官制接口：判权、俸禄、差遣和数据字典](systems/government.md) |
| 经济与财政 | [中华帝国经济与财政制度大纲](systems/economy.md) | [财政接口：征税、拨粮、商运与结算](systems/economy-api.md) |
| 军制与兵权 | [中华帝国军制大纲](systems/military.md) | [军籍与兵权接口：军令、授权和动员](systems/military-api.md) |
| 科技、朝局与 NPC | [科技扩散](architecture/architecture.md#tech) · [政治与继承](architecture/architecture.md#court) · [信息差与自主决策](architecture/architecture.md#ai) | 实施顺序与进度见[路线图](development/roadmap.md)与[开发日志](../CHANGELOG.md) |

## 三、世界设定与地理资料

- [中华帝国开局设定](world/empire.md)：十三州、长安与凉州特例。
- [中华帝国州郡志](world/gazetteer.md)：各州所辖郡、物产和地理资料，适合查表。
- [州郡数据调用说明](world/atlas.md)：人口与产出口径、数据文件和查询命令，适合调数据。

## 四、可玩版本与早期原型

- [皇帝视角 Alpha 手册](play/alpha.md)：启动、接入的玩法、存档与边界；[两版对照](architecture/architecture.md#playable)可查看 Alpha 与春荒 Demo 的区别。
- [十三州春荒 Demo](../demo/index.html)：离线试玩入口。
- [调粮原型与早期设计](play/prototype.md)：最小调粮示例和当时的设计边界，保留作为早期记录。

## 五、开发路线与验收记录

- [开发路线与验收](development/roadmap.md)：**人物系统七阶段**与**全游戏版本**是两套独立编号；这里查下一阶段与验收条件。
- [开发日志](../CHANGELOG.md)：按日期记录已实现事项、验证结果与限制；以日志区分规划与交付。

新增文档时，在这里给它一个入口。系统大纲说明“要做什么”，运行接口说明“现在怎么用”，路线图说明“下一步做什么”，验收结果记入开发日志。
