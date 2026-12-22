# 工程架构与数据规范

[文档索引](../README.md) · [整体架构](architecture.md) · [原型边界](../play/prototype.md) · [验收路线](../development/roadmap.md)

本页描述目标接口。当前提供中华帝国剧本加载、[SQLite 官制模板、运行时权限和待遇接口](../systems/government.md)、官职授权调粮、[军籍、兵权与动员](../systems/military-api.md)和对应测试。按实际需求拆包，不提前引入空服务。

## 经济、军籍与官制

[经济数据库](../systems/economy-api.md)的静态输入来自军籍模板，运行时按郡号、营号、人物和政府日期衔接。任职状态、兵权与动员读取同一组运行时对象。命令号全库唯一，事务同时更新余额、凭证和业务状态。货币以文、重量以克、面积以亩记账。预算只作比较，不直接生成分录。改动军籍模板后运行 python -m dynasty.endowment 重建经济库。

## 军籍与官制的连接边界

每个 Government 只绑定一个 Military。两份 SQLite 模板分别复制到内存，政府时钟和有效任命供军令实时读取。静态兵种、待遇与州郡资源来自构建时快照。变更官制先重建 offices.db，再运行 python -m dynasty.muster。开局强度以 battalion 为唯一来源，军令占用由 assigned 与尚未结令的 orders 联查，数据库触发器拒绝一营多占。调发、营关联、敕令核销在同一军籍事务提交。

## 一、技术路线与目录

核心使用 Python 3.11，先用单进程、标准库、整数账本和确定性事件队列。复杂查询及存档拟使用 SQLite。数据量增长后用性能分析决定是否采用 NumPy、Numba 或局部 Rust。前端候选为本地 FastAPI、Vue 3、TypeScript 和 ECharts。界面关闭后仍可通过命令行运行同一场景。可选文本服务通过 LiteLLM 适配，不参与运算。

~~~text
dynasty/
  endowment.py      从军籍与经济参数生成经济模板
  economy.py        钱粮、分税、军需、生产、交易、运输和经营贷
  muster.py         从州郡、官制、军制配置构建军籍模板
  military.py       查询、薪饷、兵权预检、敕令、军令占用和府兵动员
  bureaucracy.py    生成 SQLite 静态官制模板
  authority.py      运行时任免、节制、继承、判权与待遇
  offices.py        查询官署、权项、履历与生成官制表
  __main__.py       命令行入口
  world.py          当前原型，拆分后保留世界编排
  engine/           时钟、排程、随机流、事务、历史
  entities/         人物、家族、人口、地区、机构、资产
  systems/
    bureaucracy/    任命、官资、权限与考课
    economy/        账本、税制、市场撮合
    production/     配方、设备、成本
    trade/          合同、运输、信贷
    technology/     研究、工艺与传播
    military/       军籍、补给、战斗
    politics/       政策、集团、监察
    succession/     储位、诏令、政权承认
    diplomacy/      条约、边界、互市
    intelligence/   消息、证据、认知
    society/        家庭、人口、迁徙
  ai/               目标、效用、规划、记忆
  storage/          快照、迁移、只读投影
  api/              查询与命令适配
data/
  zhonghua.json     已实现的开局配置
  dynasties/zhonghua/   分期制度与史源
  scenarios/        开局和复现场景
  goods/ recipes/ technologies/  商品、配方、技术
frontend/           可选文字界面
tests/              单元、集成、复现
simulations/        批量无人运行与基准
tools/              剧本校验、数据编辑、审计
saves/              本地存档，不提交
~~~

输入使用 JSON 或 CSV，只有需要人工配置时再考虑 YAML。制度包记录版本、地区、起止和来源。载入时拒绝重复 ID、失效引用、缺失单位、循环前置科技、负库存及无效路线。

## 二、实体、所有权与约束

| 记录 | 主键与外部引用 | 写入者与约束 |
| --- | --- | --- |
| Person / Household | person_id、household_id、location_id | 社会系统维护生死与归属，姓名可重复 |
| Relation / Obligation | from_id、to_id、kind、evidence_id | 关系有方向，义务必须显式清偿或免除 |
| OfficeRule / Appointment | rule_id、holder_id、institution_id、valid_from、valid_to | 任命系统校验有效期与员额，区间左闭右开 |
| Grant | appointment_id、action、scope_id、limit、purpose | 发令时校验范围、剩余额度和会签 |
| Region / Route | src_id、dst_id、days、capacity、controller_id | 地理系统维护有向连通与季节限制 |
| Population / Plot | region_id、group_id、plot_id、owner_id、tenant_id | 人口转移成对登记，租赁与所有权分离 |
| Facility / Process | owner_id、recipe_id、workers、equipment | 生产系统按批次核销原料与产物 |
| StockLot / Reservation | lot_id、warehouse_id、good_id、owner_id、quantity、reserved | 库存服务独占写入，预留不超过实存 |
| Order / Contract | buyer_id、seller_id、price、quantity、due_at | 市场和合同服务提交收付请求 |
| Shipment | shipment_id、command_id、route_id、cargo、arrival、status | 发运扣仓，交割只允许一次 |
| Account / Posting | transaction_id、account_id、unit、delta、evidence_id | 同单位分录合计为零，生产消耗显式过账 |
| Technology / Adoption | tech_id、holder_id、facility_id、stage | 已知、试制、可用、投产分别记录 |
| Unit / CommandChain | unit_id、roster_id、issuer_id、commander_id、paymaster_id | 军事系统管理服从与补给，钱粮仍走统一账本 |
| Claim / Recognition | regime_id、claimant_id、institution_id、effective_at | 按机构记录承认对象，保留历史 |
| Fact / Report / Belief | fact_id、sender_id、receiver_id、observed_at、received_at | 只有报告到达才更新接收方认知 |

## 三、命令与事件

~~~json
{
  "schema": 1,
  "command_id": "cmd-00017",
  "issued_day": 0,
  "actor_id": "person-7",
  "appointment_id": "office-12",
  "kind": "dispatch_grain",
  "payload": {
    "source": "store-a",
    "destination": "store-b",
    "amount": 300,
    "unit": "shi",
    "purpose": "frontier_supply"
  }
}
~~~

1. 入口核对操作者、字段类型、计量单位、存档版本和命令编号。同一编号同内容返回原回执，编号相同内容不同则拒绝。
2. 处理器读取有效任命、用途、路线、额度与可用库存。依照剧本判断需要会签、立即执行或驳回。
3. 执行时在同一事务中写入库存变化、在途资产、运单、到期事件和审计记录。例外时整体回滚。拒绝允许写独立审计记录，业务余额和运单保持原状。
4. 入仓事件以运单号防重。交割后写入目的仓，生成收据并安排传递。发令者离任不撤销已发出的货物。
5. 展示层只收到可见回执。账实不符时可能先收到受理，待仓吏回报才获知缺粮。

候选接口为 GET /view、GET /reports、POST /commands、POST /advance、POST /saves。查询绑定当前身份，禁止客户端自选任意人物取得其秘密。历史按 command_id、event_id、cause_id 关联，支持从报表反查分录。

<a id="cadence"></a>
## 四、时间与可复现性

周期以[整体架构的结算频率表](architecture.md#cadence)为准。共用政府日期。实现调度时，按月划分上、中、下旬，下旬承接月末余日。每三个月一季，每六个月一轮收获与征收。沿用经济库每年 365 日、十二个发放期的边界。到期事件与即时命令按时点执行，定期任务只处理到期对象。

同日先处理到期交割和当日业务，再执行各周期到期的业务任务，最后按从短到长的周期汇总报表。收获和征税等影响当期报表的分录须在月报定稿前入账。按任务、实体和业务期防重，重复推进到同一时刻不产生新流水。验收时比较逐日推进与直接快进跨越年末后的余额和事件序列。

事件顺序由日期、日内时刻、阶段、优先级、稳定序号确定。运单到达后才允许当日领用。预约金转实付时释放同额预留。月末年末重叠时同一业务期只关账一次。暂停和快进采用相同队列，不跳过中间结算。

按气候、疾病、战斗、AI 分离随机流。存档保存模式版本、剧本校验值、模拟时刻、各流状态、下个编号、队列、已处理命令、事实与认知。快照在事务结束后写入；升级前保留旧档，未知新版本拒绝覆盖。重放比较按 ID 排序后的库存、账本、人物、认知和队列，报告首个差异。

## 五、规模、性能和验收

| 项目 | 小型原型目标 | 长期压力测试目标 |
| --- | ---: | ---: |
| 完整模拟的郡级节点 | 20 | 143 郡起测，扩展至 1000–2000 |
| 简化行政节点 | 按场景生成 | 开局 1430 县、14300 乡，另测事件唤醒成本 |
| 独立人物 | 500 | 3万–10万 |
| 聚合人口 | 100万 | 1亿以上 |
| 商品 / 生产方式 | 20 / 40 | 100–200 / 300–600 |
| 官身及职务定义 / 科技 | 80 / 30 | 1000以上 / 500以上 |
| 产业实体 | 200 | 2万以上 |
| 无人模拟 | 30年 | 300年以上 |

这些是预算目标，尚未压测。按事件调度活跃实体，对远区批处理，避免逐日遍历全部人口。用相同种子比较精细和批处理模式的收支与人口差异。记录每模拟年耗时、峰值内存、队列长度和存档体积。

| 检查 | 判定 |
| --- | --- |
| 守恒 | 无来源增发、负库存、重复耗用、重复死亡均使测试失败 |
| 权限 | 过期差遣、错辖区、缺会签不得通过正常命令 |
| 信息 | 报告到达前的查询不能因隐藏事实而泄露新信息 |
| 计量 | 整数文与商品最小单位分别核对，舍入余数有去向 |
| 重放 | 同版、同剧本、同随机状态和命令得到相同结果 |
| 平衡 | 监测物价失控、人口灭绝、财富集中、官缺长期不补、战争破产与无风险套利，保存异常种子 |
| 回归 | 每修复一项错误，增加最小复现场景和预期分录 |

建议按经济 25%、官制政治 25%、人物与 AI 20%、军事 12%、科技 8%、数值测试 7%、视觉 3% 分配初期设计精力。比例用于讨论，测试贯穿各版本。
