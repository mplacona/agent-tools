from dataclasses import dataclass


@dataclass
class Order:
    id: str
    customer_email: str
    total_cents: int
    currency: str = "GBP"

    def __post_init__(self):
        if self.total_cents < 0:
            raise ValueError("total_cents can't be negative")
