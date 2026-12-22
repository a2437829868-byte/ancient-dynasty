"""景和朝二版女性名录；抽签独立于开局、寿命与新生儿性别随机序列。"""
from random import Random

GIVEN_NAMES = tuple("""
清岚 婉仪 兰芷 静姝 文秀 素问 云容 明瑛 令仪 佩兰 采苓 怀玉
若蘅 韫玉 玉英 兰因 和仪 素心 以宁 采薇 怀瑛 雁书 疏桐 令徽
澄心 婉容 思齐 端仪 素徽 湘君 采蘩 宜安 玉箫 月华 宜静 云英
舜华 淑慎 穆清 青蘅 攸宁 秋容 令媛 蕙心 怀素 宝璋 巧云 宛如
庆宜 瑶华 徽音 妙真 佩玖 兰泽 柔嘉 端容 望舒 敬仪 景徽 小檀
贞宜 静嘉 素月 冬青 香兰 芳洲 春晖 沅芷 仲兰 惠如 如英 玉衡
蘅芳 桂枝 秀英 采桑 宜真 冬荷 蘅素 芳仪 景娴 文瑛 采蘋 令和
和贞 秀容 兰猗 玉蘅 慈安 丹桂 明徽 令嘉 静和 言采 明棠 令姜
""".split())
RESERVE_NAMES = tuple(
    a+b
    for a in "佩瑞毓清文宜惠令淑素静秋春云明端"
    for b in "蘅贞娴婉妍媛琼瑶瑗瑛徽珠棠桂莹茵蘋兰"
)
EXTENDED_NAMES = tuple(dict.fromkeys((*GIVEN_NAMES, *RESERVE_NAMES)))


def woman_name(surname, seed, actor, occupied):
    rng = Random(f"{seed}:{actor}:given-name-v2")
    names = [surname+given for given in GIVEN_NAMES if surname+given not in occupied]
    if not names:
        names = [surname+given for given in EXTENDED_NAMES if surname+given not in occupied]
    if not names:
        names = [surname+"小"+given for given in EXTENDED_NAMES if surname+"小"+given not in occupied]
    if not names:
        raise ValueError("此姓可用女名已尽")
    return rng.choice(names)
