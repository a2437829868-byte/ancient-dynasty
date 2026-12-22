# 军籍数据库与兵权接口 · 0.0.5

[大纲](military.md) · [军籍模板](../../data/military.db) · [配置](../../data/military.json) · [建表与视图](../../data/military.sql) · [生成器](../../dynasty/muster.py) · [调用代码](../../dynasty/military.py) · [测试](../../tests/test_military.py)

## 从一个问题开始

西凉王调走八千铁骑后，河西军还有多少人能接令？军籍仍是两万人，可用一万六千人。镇羌军也剩一万六千。玄甲营和玄甲铁骑指同一组人。再次整军调发会失败，显式指定只调余部才会放行。

在仓库根目录使用 Python 3.11。命令行每次打开一个全新开局，输出 JSON。

~~~sh
python -m dynasty.military --province 全国
python -m dynasty.military --province 凉州
python -m dynasty.military --area 武威郡
python -m dynasty.military --area 凉州/1
python -m dynasty.military --unit 西凉铁骑
python -m dynasty.military --unit 天策军
python -m dynasty.military --needs
~~~

连续操作须复用同一个 Military。已有游戏政府时传 Military(government)，同一政府只允许绑定一套军籍。gov.day 是敕令、任免和军令的共同时钟。数据库模板只读复制到内存，关闭后不保存运行时状态。

~~~python
from dynasty.military import Military

m = Military()
g = m.gov
king = "初代西凉王"
assert m.district("武威郡")["units"] == {"武威郡兵": 4000, "河西军": 5000}
assert m.preview(king, "西凉铁骑", "武威郡")["strength"] == 8000
order = m.dispatch(king, "西凉铁骑", "武威郡")
assert m.summary("河西军")["free"] == 16000
assert not m.preview(king, "河西军", "金城郡")["allowed"]
assert m.preview(king, "河西军", "金城郡", remaining=True)["strength"] == 16000
m.close_order(king, order)

g.register("统帅甲", grade=5)
g.appoint("天子", "统帅甲", "军都指挥使", "军/天策军")
assert not m.preview("统帅甲", "天策军", "京兆郡")["allowed"]
token = m.authorize("天子", "统帅甲", "天策军", "京兆郡", until=10)
order = m.dispatch("统帅甲", "天策军", "京兆郡", decree=token)
m.close_order("天子", order)

call = m.mobilize(king, "武威郡", 300, ready=400)
assert m.district("武威郡")["reserve_left"] == 8500
m.demobilize(king, call)
assert m.salary("河西军", "具装重骑", special="玄甲营") == 67200
m.db.close()
g.db.close()
~~~

## 开局账本

| 查询对象 | 数据来源和口径 |
| --- | --- |
| area、resource | 由州郡志导入 143 郡、429 项年产，原编号和单位不变 |
| unit | 12 卫、10 中央军、10 边军、143 支郡兵、4 水师，共 179 支母部队 |
| battalion | 1800 个五百人统计营，含军官与辅助岗位。只有本表是编制人数的加总来源 |
| detachment | 殿前六直、西凉四营、其余 11 个荣誉番号。特殊番号通过营引用，不另加人 |
| roster | 连接军籍、地理、兵种、日常主官和当值主官。order_id 为空表示未被军令占用 |
| garrison、province_summary | 驻军、未占用数、府兵名额、已动员、未服役人口。户籍总人口不因调兵而改变 |
| supply | 各郡粮豆、马、草、铁矿、木材年产与驻军口粮需求。未列产出按零汇总 |
| arm、equipment、vessel | 16 种兵种、14 项装备基价和寿命、5 类舰船共 1720 艘 |
| horse_grade、horse_stock、parameter | 马匹品级、全国 15 万匹军马存量、口粮精料和草料标准 |
| echelon、post、officer_scale、payroll_basis | 伍至方面军的层级、官制快照和每指挥 130 个中基层军官岗位的折算 |
| pay、premium、budget | 年饷、津贴与 7231 万贯预算分项。官俸与兵饷分开 |
| command_rule | 大纲中的职责矩阵供查阅，执行时仍须查当日有效任命、敕令和节制令 |
| decree、orders、assigned、active_assignment | 一次性授权、发令记录、逐营占用历史和当前占用 |
| callup | 逐郡征召和复员流水 |
| service、allegiance、history | 实员、战备、八维效忠和军史字段。未设值保持空值，示例分数不写入开局 |

### 本版补充的开局假设

- 河西军和镇羌军各按四郡均驻，每郡 5000 人。六直及羽林孤儿从左右两卫各取一半。四支水师暂均分各类船只。
- 兵种按集团定额和精锐定位分配到营。军种配比见配置 mix，顺序为重步、普通及轻步、弓弩、骑兵、专职水兵、辅助，单位为营。郡兵每十五个指挥轮换四个重步营，守备任务和兵种分别记录。具体配比后续可调整。
- 各郡府兵登记占该郡人口 1%。暂无跨郡兵源档，人口试算先将现役编制计入驻地。non_serving = 总人口 − 常备编制 − 已动员府兵，含非劳动年龄人口，不能当作可用劳力。府兵平时在民，复员后恢复名额。同一征召只允许复员一次。
- 分郡物资查询只计算年度潜力。武威郡 9000 名驻军年需口粮 3942 吨，311520 吨小麦是全郡毛产，需先分摊民食、种子、损耗和税收。provision 按驻地骑兵人数估算骑乘马需求，暂不分摊全国备用马和驮马。候选马取年出栏的 35% 向下取整，尚未训练或采购。

## 军令与权限

玩家和 AI 一律先调用 preview，再由 dispatch 当场重查。界面不得自行修改 SQL、代填签发人或提供虚假保障名额。command_posts 只查日常任命。gov.appoint、dismiss、inherit 和 restrain 使用[官制系统](government.md)的实时数据。王府可任免凉州两支边军的行伍军官，不可任免天策军主将。

| 发令人 | 当前执行边界 |
| --- | --- |
| 天子 | 可直接下令、批准一次性敕令和结令 |
| 枢密使或知枢密院事 | 有奉诏调兵权时须持对应敕令 |
| 军都指挥使 | 按军/番号任职，出动本军须奉诏。兵部尚书、驻地州牧或太守不自动取得该权 |
| 州都督、行营兵马都总管 | 边军依州辖地、行营依授权范围，持诏才可调发 |
| 殿前都指挥使、禁军上将军 | 六直限殿前司在京兆调配，出京另需诏命。各卫上将军奉诏指挥本卫，六直受专门指挥 |
| 郡都尉 | 本郡郡兵可在本郡调动，出郡须奉诏 |
| 西凉王 | 可在凉州调本地边军和郡兵，铁骑有独立权项。跨州须奉诏。朝廷节制令与承袭立即影响新命令 |

敕令绑定人物、番号、目的郡与失效日，签发当日起有效，至失效日之前。调发成功才核销。整军命令默认不接受缺营，remaining=True 只取尚未占用的营。军令登记只表示占用，未模拟消息传递、行军、军马损耗或战斗。close_order 由朝廷或经当前权限复核的原发令人结令。离任不自动清除已发命令。

府兵动员当前接受天子或有本地州军指挥权的西凉王发令。ready 表示上游已核定的本郡可同时保障总人数。已征人数占用该额度。[经济库](economy-api.md)提供发粮前的口粮保障上限 Economy.readiness，调用方还需合并军械、训练和运输约束。

## 实物、待遇与重建

salary 返回士卒、伍长、什长的年度应得文数，须指定实际在编的母军、兵种和特殊番号组合。铁骑、六直按 48 贯专档，不重复领取精锐津贴。重骑加 40%，替代普通骑兵的 20%。入品军官调用 gov.compensation。needs 按常备编制给出和平年粮草需求和中基层军官折算，不产生实际领饷或出库交易。

~~~sql
SELECT * FROM province_summary ORDER BY regular DESC;
SELECT name, grain_t, ration_t_year, horse_output FROM supply WHERE province='凉州';
SELECT banner, area_name, special, arm, sum(strength) AS troops
FROM roster WHERE pay_class='西凉铁骑' GROUP BY banner,area_name,special,arm;
~~~

修改[配置](../../data/military.json)、[州郡表](../../data/commanderies.csv)或[官制数据库](../../data/offices.db)后，在根目录执行以下命令。重建通过后才替换模板。自动测试还会比较从源文件重建的全部表与已提交模板。

~~~sh
python -m dynasty.muster
python -m unittest discover -s tests -v
~~~
