from .authority import Government
from .world import World


def demo():
    gov = Government()
    gov.register("沈明远", grade=7)
    gov.appoint("天子", "沈明远", "转运使", "雍州")
    world = World(
        {"州仓": 1000, "边仓": 100},
        {("州仓", "边仓"): 2},
        government=gov,
        locations={"州仓": "雍州", "边仓": "凉州"},
    )
    try:
        world.dispatch("沈明远", "州仓", "边仓", 300)
    except (ValueError, PermissionError) as exc:
        print(f"驳回调粮申请：{exc}")
        return
    for day in range(3):
        if day:
            world.advance()
        print(f"第 {world.day} 日 | 州仓 {world.stock['州仓']} 石 | "
              f"在途 {world.in_transit} 石 | 边仓 {world.stock['边仓']} 石")
    for day, event, order in world.journal:
        print(f"第 {day} 日 {event} | {order.actor} | "
              f"{order.source} → {order.destination} | {order.amount} 石")


if __name__ == "__main__":
    demo()
