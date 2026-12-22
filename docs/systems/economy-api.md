# 经济与财政数据库 · 0.0.6

[制度大纲](economy.md) · [SQLite 模板](../../data/economy.db) · [表与视图](../../data/economy.sql) · [生成器](../../dynasty/endowment.py) · [Python 接口](../../dynasty/economy.py) · [测试](../../tests/test_economy.py)

## 查询开局

在仓库根目录用 Python 3.11 执行。每次命令打开独立的内存副本，输出 JSON。

~~~sh
python -m dynasty.economy
python -m dynasty.economy --province 凉州
python -m dynasty.economy --area 武威郡
python -m dynasty.economy --area 冀州/8
python -m dynasty.economy --price 敦煌郡 麦
~~~

连续操作复用同一个 Economy。已有军籍时用 Economy(military)，已有政府时用 Economy(Military(government))。一个政府只绑定一套军籍和经济库，天数来自 gov.day。以下 Python 示例依次运行。

~~~python
from dynasty.economy import Economy
from dynasty.military import Military

e = Economy(Military())
g = e.gov
king = "初代西凉王"
assert e.report()["after_feed_kg"] == 6626036000
assert e.stress()["wen"] == -8277095980
assert e.stress(army_pct=120)["equivalent_wen"] == -10438586600
assert e.household()["net_g"] == 96000
assert e.district("武威郡")["regular"] == 9000
assert e.quote("敦煌郡", "麦")["price"] == 2400
~~~

钱用整数文。重量库存用克，1 石粮为 60000 克，1 斤为 600 克。商品价格按一手计，手的大小见 goods.lot。牲畜和制品按头、匹、只、件等计。税率和利率用基点，100 基点等于 1%。下文所有写命令的头两个参数均为命令号、执行人。成功返回命令号，查 journal 和 movement 可追踪经手人及收支。原命令重试不会重复入账，改参数复用编号会报错。一次命令中途失败时，分录、占用、发放标记和命令全部回滚。

## 从武威夏税到军需

~~~python
assert e.split("武威郡", "田赋", 100) == {"国库": 20, "王府": 80}
e.collect("武威夏赋", king, "武威郡", "田赋", "夏")
e.allocate("王仓拨入", king, "武威郡", shi=100, source="王府")
e.release("武威军需", king, "武威郡", 5640, "军粮")
ready = e.readiness("武威郡", days=30)
assert ready == 400
call = e.m.mobilize(king, "武威郡", 300, ready=ready)
assert e.district("凉州/1")["called"] == 300
e.m.demobilize(king, call)
e.payroll("铁骑月饷", king, "西凉铁骑")
e.supply("铁骑口粮", king, "西凉铁骑")
e.fund_army("国库拨军需", "天子", 100000)
e.stipend("王俸", "天子", king)
assert e.audit() == []
~~~

| 动作 | 读取的实权与约束 |
| --- | --- |
| collect | 督征郡税、治理州政、治理首都或主持财政预算。只核销开局年田赋、丁役和盐课，夏秋各半，尾差归秋。按郡、年度、税种和季去重。季别由调用方传入 |
| allocate、fund_army | 主办财政支出或主持财政预算可拨国库。中央给凉州的现金入王府，其他入郡库。王府只能向凉州拨付，需治理州政，动粮还要调粮权 |
| release | 调粮可拨军粮或赈济，常平赈济只可赈济。官仓直接减存。readiness 只计算尚未按营发放前的军粮保障人数，含已动员府兵。供粮后须重新核定，尚未计装备、运输和训练 |
| stipend | 主持国库出纳或主办财政支出。读取有效任职者当日 compensation 年额，按月折发，领俸账户与公帑分开。国库须先有税粮，钱粮任何一项不足全部驳回 |
| payroll | 铁骑从王府支饷，需统领西凉铁骑与治理州政，其他营由主办财政支出从军需专款发放。逐营按实际兵种与番号套用士卒档，每四营扣除军籍军官名额。具名官俸另走 stipend |
| supply | 铁骑须统领西凉铁骑，凉州其他边军、郡兵须指挥州军，其余须主办官仓储备。按驻地先用已拨军粮，不足再核调粮或主办官仓储备权，按营发 30 日口粮 |

天子凭裁定国政可执行上述公共财政动作。官员与玩家、AI 共用 Government.powers。凉州太守无实权，节制令、任期和王爵承袭影响下一条命令。王府余额随机构保留。王府对凉州田赋和商税留八成，其他税走一般表。现阶段其他驻军现金暂由中央负担，朝廷补贴用显式拨款。未实现王府独立马场经营或自铸货币。

按 365 天划分十二个发放期。同一人当期只领一次官俸，同一营每期分别只能领一次军饷和一次口粮。荣誉番号和母军共用营号，重复申领会整笔驳回。军官按每指挥编制估算，尚未逐人匹配军籍、伍什长和战时津贴。30 日口粮包与全年 365 日需求分别核算，余下天数未自动补发。军令本身不会自动扣经济库库存。

## 冶铁、撮合、商运和借贷

~~~python
owner, firm, trader = "恒昌东家", "恒昌冶铁坊", "通远掌柜"
e.trade("买矿", trader, "赵郡", "铁矿", 200)
e.order("卖矿", trader, "赵郡", "铁矿", "卖", 200, 9)
e.order("收矿", owner, "赵郡", "铁矿", "买", 200, 10, firm=firm)
e.trade("购炭", owner, "赵郡", "木炭", 50, firm=firm)
e.produce("开炉", owner, firm, 1)
assert e.balance(firm, "生铁") == 60000
e.trade("出售", owner, "赵郡", "生铁", 100, firm=firm, sell=True)
e.borrow("短贷", trader, "颍川郡", 100000, 1800, 30)
e.trade("收麦", trader, "颍川郡", "麦", 100)
e.ship("漕运", trader, "江淮漕运", "麦", 100)
g.advance_to(7)
e.deliver("卸货", trader, "漕运")
assert e.balance("商号/徐州/1", "麦") == 5982000
e.trade("售麦", trader, "彭城郡", "麦", 99, sell=True)
e.repay("还贷", trader, "短贷")
assert e.audit() == []
e.db.close()
e.m.db.close()
g.db.close()
~~~

- permit 指定经营权，示例通远掌柜可经营各郡商号，恒昌东家只管赵郡工坊。公权不授予私人买卖权。
- trade 与当地民户按 reference 固定报价交易。order 买方冻结限价全款，卖方冻结货物。先价格后时间，按在先订单价成交，退价差，允许部分成交，禁止账户自成交。cancel 按原单号撤回余款或余货。price 为最近成交价，last_day 为空表示开局参考价。卖方逐笔缴商税，尚无进项抵扣。
- produce 校验工艺、雇工、日批次、原料和现金。十二套配方，开局可操作样厂一座。赵郡另设上年结转木炭 30 吨。statement 和 net_profit 是大纲月报算例，实际经营流水查 entries。
- freight 只试算运费、时长和损耗。ship 实扣运费、占用双向共享运力并转在途，reverse=True 可反向发运。deliver 到期按损耗后实重入库，零头继续留存。十条示例线路限粮豆，里程、运力与损耗均为游戏参数。
- borrow 从当地钱庄实付经营贷款，按本金 × 年利率 × 天数 ÷ 365 向下取整计息，repay 一次清偿，提前还清仍收合同利息。outstanding 列未清债，按 due 与 gov.day 比较判断逾期。其他五类利率仅供查询。

## 郡级结算边界

区域接口接受郡名或郡号。县乡保留行政编号与官职，不能用县乡编号直接向上调用郡级经济命令。一般分税中的“县乡/郡号”是该郡辖下县乡的合并留用账户。县乡人口属于郡内明细。详见[整体架构](../architecture/architecture.md#scale)。

## 数据口径和重建

| 表或视图 | 来源和用途 |
| --- | --- |
| district、resource、grain_balance、provincial | 军籍快照的 143 郡、429 项产出及驻军。全年粮豆扣两成，再扣常备军与民食。运行时 district 和 report 另计动员，军马精料只在全国扣一次 |
| cohort、land、fertility、family_case、rent | 现役先归军人家庭，家属按人口分配。粮田按毛产比例，其他耕地按人口，产权按全国比例分配。各郡地籍为推算值。household 按地等、人口和分成租试算，不改库存 |
| wage、living、currency、opening | 工资区间、生活水平下限、金银铜折价、期初余额。全国 4.5 亿贯按文统一结算。地方现金和 6000 万石仓粮按人口配给，凉州地方现金归王府。扣各库和工坊资本后，其余按人口分郡，民户、钱庄、商号约占八、一、一成 |
| goods、market、hub、route、transport | 81 种可报价商品，另有文和仓粮两类记账项。民户开局按常年产出已收获一次处理，粮豆可用八成。尚未自动再生产 |
| tax、exception、assessment、budget、military_cost、fiscal | 田赋、丁役和盐课从郡级汇总。其他收入为预算目标。军费来自军籍，2600 万石实物支出暂分为军费 1200、文官 600、赈济 800 万石。预算不会自动记入实收 |
| journal、movement、entries、balance、issued | 同资产一出一入。折粮和加工按原料耗用、成品转换分开记录。折粮、耗料和损耗为不可支用去向。audit 比较期初加流水与余额，空列表表示无差额 |

~~~sql
SELECT * FROM provincial ORDER BY net_kg;
SELECT * FROM fiscal;
SELECT * FROM assessment WHERE area='凉州/1';
SELECT * FROM entries WHERE cmd='武威夏赋';
SELECT * FROM available_orders ORDER BY seq;
~~~

按官制、军籍、经济的顺序重建。日常只改经济参数时从第三行开始。模板不保存游戏进度。

~~~sh
python -m dynasty.bureaucracy
python -m dynasty.muster
python -m dynasty.endowment
python -m unittest discover -s tests -v
~~~

本期覆盖开局与显式命令。未实现跨年续征、气候与收获循环、自动消费和迁徙、全产业科技树、坏账处置、国债发行、三十年推演或跨库读档。矿课、房产、关津等保留税则，未定分成的税种拒绝分账。
