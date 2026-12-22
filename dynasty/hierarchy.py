"""只读人物档案投影：亲缘、行政辖区、直接统属与任命权限不混用。"""
from collections import defaultdict

from .authority import CROWN, KING, contains

# 这里描述已经接入的入口，不授予任何新权力；实际命令仍走业务层。
PLAYER_WORK = {
    "任免百官": ("官职任免", "调整文武差遣；君位和世袭王爵除外。"),
    "裁定国政": ("御前奏折", "批复待办奏折；税制与钱粮从各自页面办理。"),
    "下达节制令": ("节制", "逐项暂停或恢复西凉王敕授权项。"),
}
ENGINE_WORK = {
    "任免地方官": "官制接口可按辖区任免；Alpha 没有扮演西凉王的入口。",
    "批准调兵": "军籍接口可签发调兵敕令；Alpha 只展示军籍、意向和试算。",
    "奉诏调兵": "军籍接口按兵符、去向和现有敕令校验；Alpha 未开放执行。",
    "指挥州军": "军籍接口判定州军调动与府兵动员；Alpha 未开放执行。",
    "统领西凉铁骑": "军籍接口判定直辖铁骑的权限；是否可出动仍取决于军令和目标。",
    "指挥全军": "军籍接口按番号、敕令及目的地判权；Alpha 未开放执行。",
    "指挥战区": "军籍接口对有敕令的部队判权；Alpha 未开放执行。",
    "调粮": "财政及运输接口可按辖区调粮；此人物档案不能代本人出令。",
}
DUTIES = {
    "治理州政": ("办理州内日常治理", "任内能力已用于州级月结；档案不代州牧下令。"),
    "转运征解": ("核解赋税与调运", "已有人物履职和月度结算；独立签发转运文书未开放。"),
    "巡防守备": ("守备巡防", "记入履职和任务评估；不等同已经接入行军。"),
    "查办贪腐": ("核查属地政务", "有考评和御前调查流程；没有NPC自由发起的执法按钮。"),
    "考察百官": ("查阅、任免百官", "由天子通过任免与调查入口办理。"),
    "财政改革": ("审阅财政、参与预算", "有财政月报及人物履职评估，不等于可替该官签令。"),
}
REPORT_ROLES = {
    "上官": ("reports", "属官"), "下属": ("superiors", "上司"),
    "主将": ("reports", "部将"), "部将": ("superiors", "主将"),
}


def family_hierarchy(game, actor, viewer, relatives, marriages):
    """以本人为轴只纳入已知的上一代、本人/配偶及下一代，不以姓名猜血缘。"""
    nodes = {actor: 0}
    for m in marriages:
        if m["stop"] is None and m["legal_status"] != "丧偶":
            spouse = m["spouse_a"] if m["spouse_b"] == actor else m["spouse_b"]
            nodes[spouse] = 0
    for r in relatives:
        if r["stop"] is None:
            person = r["parent"] if r["child"] == actor else r["child"]
            nodes.setdefault(person, -1 if r["child"] == actor else 1)
    known = set(nodes)
    slots = ",".join("?" for _ in nodes)
    params = (*sorted(nodes), *sorted(nodes), game.g.day, game.g.day, viewer)
    # 显示图内已经有凭据的边（例如同时入图的配偶也是孩子生父/母）。
    edges = []
    for table, a, b, kind in (
        ("parentage", "parent", "child", "kind"),
        ("marriage", "spouse_a", "spouse_b", "'婚姻'"),
    ):
        alive_marriage = " AND legal_status!='丧偶'" if table == "marriage" else ""
        sql = (
            f"SELECT {a},{b},{kind},source FROM {table} WHERE "
            f"{a} IN ({slots}) AND {b} IN ({slots}) "
            f"AND start<=? AND (stop IS NULL OR stop>?) AND (public=1 OR ? IN ({a},{b}))"
            + alive_marriage + " ORDER BY start,id"
        )
        for src, dest, nature, source in game.genealogy.db.execute(sql, params):
            if src in known and dest in known:
                edges.append(dict(start=src, end=dest, kind=nature, source=source))
    return dict(nodes=[dict(id=p, generation=n) for p,n in nodes.items()], edges=edges)


def clans(game, actor, viewer, memberships):
    result = []
    for clan_id, name in sorted({(r["clan_id"], r["clan"]) for r in memberships if r["stop"] is None}):
        groups = {}
        for branch, title, member in game.genealogy.db.execute(
            """SELECT m.branch_id,b.name,m.person FROM clan_membership m
               LEFT JOIN clan_branch b ON m.branch_id=b.id
               WHERE m.clan_id=? AND m.start<=? AND (m.stop IS NULL OR m.stop>?)
               AND (m.public=1 OR m.person=?) ORDER BY m.branch_id,m.person""",
            (clan_id,game.g.day,game.g.day,viewer),
        ):
            group = groups.setdefault(branch, dict(branch=branch,name=title or "房支未载",members=[]))
            if member not in group["members"]:
                group["members"].append(member)
        result.append(dict(id=clan_id,name=name,groups=list(groups.values())))
    return result


def government_hierarchy(game, actor, roles):
    result = dict(empire=dict(name="中华帝国",ruler=game.emperor),
                  note="本剧本没有已登记的独立属国；以下是行政辖区、王府封域与现任统属。",
                  territories=[],central=[],superiors=[],reports=[])
    game_g = game.g
    offices = defaultdict(list)
    for key,post in game.posts.items():
        offices[post["area"]].append(dict(id=key,title=post["label"],person=post["actor"],
                                         force=post["force"]))
    for row in offices["全国"]:
        if row["person"] != game.emperor:
            result["central"].append(row)
    counties = defaultdict(list)
    for key,name,area in game.e.db.execute("SELECT id,name,province FROM district ORDER BY rowid"):
        if game_g.levels.get(key) == "郡":
            counties[area].append(dict(id=key,name=name,offices=offices[key]))
    mandate = game_g.mandate
    for area,p in game.provinces.items():
        chief = game.posts[p["seat"]]["actor"]
        territory = dict(id=area,name=area,head=chief,counties=counties[area],
                         offices=[s for s in offices[area] if s["id"] != p["seat"]],
                         kind="朝廷节制下的王府封域" if area==mandate["territory"] else "帝国直辖州")
        if area == mandate["territory"]:
            territory["mandate"] = dict(peer=mandate["peer"], hereditary=bool(mandate["hereditary"]),
                                        ruler=chief, subordinate=mandate["subordinate_to"]==CROWN)
        result["territories"].append(territory)
    role_keys = set()
    for person,role,source,start,stop in roles:
        # 不用同僚、同乡、同州或任命签发人推断上下级。
        if (role not in REPORT_ROLES or not source.startswith(("差遣/","军籍/")) or
            start>game_g.day or (stop is not None and stop<=game_g.day) or
            not game.people[person]["alive"] or not game.people[actor]["alive"]):
            continue
        group, title = REPORT_ROLES[role]
        key = (group,title,person)
        if key in role_keys:
            continue
        role_keys.add(key)
        sid=source.split("/",1)[1]
        basis=game.posts.get(sid,{}).get("label",sid)
        result[group].append(dict(person=person,role=title,basis=basis,source=source))
    return result


def authority_profile(game, actor):
    g = game.g
    person = game.people[actor]
    rows = g.db.execute(
        """SELECT t.*,o.name,o.note,m.effective FROM tenure t JOIN office o ON o.id=t.office
           JOIN mode m ON m.name=t.mode
           WHERE t.actor=? AND t.start<=? AND (t.stop IS NULL OR t.stop>?) ORDER BY t.id""",
        (actor,g.day,g.day),
    ).fetchall()
    restraints = list(g.db.execute("SELECT area,action,issuer FROM restraint ORDER BY area,action"))
    app,commands = [],[]
    for t in rows:
        area=t["area"]
        available=g.powers(actor,area)
        actions=[r[0] for r in g.db.execute("SELECT action FROM power WHERE office=? ORDER BY action",(t["office"],))]
        if t["mode"]=="督" and "督察履职" not in actions:
            actions.append("督察履职")
        rights=[]
        for k in actions:
            source=next((r for r in restraints if r["action"]==k and contains(r["area"],area)),None)
            if t["id"] in available.get(k,[]):
                state,reason="生效","权力以此任命和目标辖区为准。"
            elif not person["alive"] or actor in g.unavailable:
                state,reason="暂停履职","已故或失能，不能以此任命行动。"
            elif not t["effective"] or t["mode"]=="督" and k!="督察履职":
                state,reason="未获授权","任职方式不授予这项实权。"
            elif t["name"].endswith("太守") and contains(g.mandate["territory"],area):
                state,reason="敕授排除","凉州太守保留职名与待遇，本职实权由西凉敕授规则排除。"
            elif source:
                state,reason="被节制",f"朝廷已暂停「{source['area']}」内的此项权力。"
            else:
                state,reason="未获授权","现行判权未返回本任命的权限。"
            if actor == game.emperor and k in PLAYER_WORK:
                route,work=PLAYER_WORK[k]
                workflow="已接 Alpha"
                ready=state=="生效" and not game.characters.ended
                block="" if ready else reason if state!="生效" else "本局已结束。"
                if ready and game.state()["hours"] < 1:
                    ready,block=False,"天子当日公务时间不足。"
                commands.append(dict(action=k,route=route,description=work,ready=ready,reason=block))
            elif k in ENGINE_WORK:
                workflow,work="规则已接 · 不可代办",ENGINE_WORK[k]
            elif k in DUTIES and game.characters.rows[actor]["duty"]==k:
                workflow,work="已接日常履职",DUTIES[k][1]
            else:
                workflow,work="未接入","有制度记录，不表示 Alpha 有可执行政务。"
            rights.append(dict(action=k,state=state,reason=reason,workflow=workflow,description=work))
        app.append(dict(id=t["id"],office=t["office"],title=t["name"],scope=area,
                        mode=t["mode"],start=t["start"],stop=t["stop"],issuer=t["issuer"],
                        description=t["note"],rights=rights))
    duty=game.characters.rows[actor]["duty"]
    assignment=game.posts.get(person["post"])
    mandate=None
    if any(t["office"]==KING for t in rows):
        mandate=dict(g.mandate)
        mandate["troop_active"]=g.can(actor,"统领西凉铁骑",g.mandate["territory"])
        mandate["staff_active"]=g.can(actor,"任免地方官",g.mandate["territory"])
    example=dict(title="给事中", office="门下省/给事中",
                 rights=[dict(action=r[0],workflow="未接入") for r in g.db.execute(
                     "SELECT action FROM power WHERE office='门下省/给事中' ORDER BY action"
                 )], explanation="制度示例：可依法审查任命和封驳诏令，Alpha 未实现诏令流转；不代表此人有此差遣。")
    return dict(appointments=app,commands=commands,mandate=mandate,
                duty=dict(name=duty,label=assignment["label"] if assignment else None,
                          description=DUTIES.get(duty,("", "现有人物系统提供此任务评估；不增加政务按钮。"))[1] if duty else ""),
                examples=[example])


def dossier_hierarchy(game, actor, viewer, genealogy, roles):
    return dict(family=family_hierarchy(game,actor,viewer,genealogy["relatives"],genealogy["marriages"]),
                clans=clans(game,actor,viewer,genealogy["memberships"]),
                government=government_hierarchy(game,actor,roles),
                authority=authority_profile(game,actor))
