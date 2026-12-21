"""按日结算。数量以整石为单位，授权来自具体差遣。"""
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Appointment:
    holder: str
    title: str
    sources: frozenset[str]


@dataclass(frozen=True)
class Shipment:
    actor: str
    source: str
    destination: str
    amount: int
    arrival: int


@dataclass
class World:
    stock: dict[str, int]
    routes: dict[tuple[str, str], int]
    appointments: list[Appointment]
    day: int = field(default=0, init=False)
    transit: list[Shipment] = field(default_factory=list, init=False)
    journal: list[tuple[int, str, Shipment]] = field(default_factory=list, init=False)

    def __post_init__(self):
        if any(type(n) is not int or n < 0 for n in self.stock.values()):
            raise ValueError("库存须为非负整数")
        for (src, dst), days in self.routes.items():
            if src == dst or src not in self.stock or dst not in self.stock:
                raise ValueError("路线端点无效")
            if type(days) is not int or days <= 0:
                raise ValueError("运期须为正整数")

    def dispatch(self, actor: str, src: str, dst: str, amount: int) -> Shipment:
        if not any(a.holder == actor and src in a.sources for a in self.appointments):
            raise PermissionError("缺少该仓调粮授权")
        if (src, dst) not in self.routes:
            raise ValueError("无可用路线")
        if type(amount) is not int or amount <= 0:
            raise ValueError("调粮数量须为正整数")
        if amount > self.stock[src]:
            raise ValueError("库存不足")
        order = Shipment(actor, src, dst, amount, self.day + self.routes[src, dst])
        self.stock[src] -= amount
        self.transit.append(order)
        self.journal.append((self.day, "发运", order))
        return order

    def advance(self):
        self.day += 1
        pending = []
        for order in self.transit:
            if order.arrival <= self.day:
                self.stock[order.destination] += order.amount
                self.journal.append((self.day, "入仓", order))
            else:
                pending.append(order)
        self.transit = pending

    @property
    def in_transit(self):
        return sum(order.amount for order in self.transit)
