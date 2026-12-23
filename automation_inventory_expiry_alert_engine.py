"""Track stock batches, flag expiry risk and suggest FEFO usage order."""
from dataclasses import dataclass
from datetime import date


@dataclass
class Batch:
    sku: str
    name: str
    quantity: int
    expiry: date
    unit_cost: float
    daily_usage: float = 1.0  # expected units consumed per day

    def days_left(self, today):
        return (self.expiry - today).days

    def value_at_risk(self, today):
        """Units likely to expire unused, valued at cost."""
        usable = max(0.0, self.daily_usage * max(0, self.days_left(today)))
        surplus = max(0.0, self.quantity - usable)
        return round(surplus * self.unit_cost, 2), int(surplus)


class ExpiryAlertEngine:
    def __init__(self, today=None, warn_days=14, critical_days=3):
        self.today = today or date.today()
        self.warn_days = warn_days
        self.critical_days = critical_days

    def status(self, batch):
        days = batch.days_left(self.today)
        if days < 0:
            return "EXPIRED"
        if days <= self.critical_days:
            return "CRITICAL"
        if days <= self.warn_days:
            return "WARNING"
        return "OK"

    def alerts(self, batches):
        """Non-OK batches, most urgent first."""
        flagged = [b for b in batches if self.status(b) != "OK"]
        return sorted(flagged, key=lambda b: b.days_left(self.today))

    def fefo_order(self, batches, sku=None):
        """First-Expired-First-Out picking order for one or all SKUs."""
        pool = [b for b in batches if sku is None or b.sku == sku]
        return sorted(pool, key=lambda b: (b.expiry, b.sku))

    def consume(self, batches, sku, units):
        """Consume units FEFO-style; returns (taken, shortfall)."""
        remaining, taken = units, []
        for batch in self.fefo_order(batches, sku):
            if remaining <= 0:
                break
            use = min(batch.quantity, remaining)
            if use:
                batch.quantity -= use
                remaining -= use
                taken.append((batch.expiry.isoformat(), use))
        return taken, remaining

    def reorder_suggestions(self, batches, cover_days=21):
        """SKUs whose non-expired stock covers fewer than cover_days."""
        by_sku = {}
        for b in batches:
            if self.status(b) != "EXPIRED":
                by_sku.setdefault(b.sku, []).append(b)
        suggestions = []
        for sku, group in sorted(by_sku.items()):
            stock = sum(b.quantity for b in group)
            usage = max(b.daily_usage for b in group)
            cover = stock / usage if usage else float("inf")
            if cover < cover_days:
                suggestions.append((sku, group[0].name, stock,
                                    round(cover, 1),
                                    int(usage * cover_days - stock)))
        return suggestions

    def report(self, batches):
        lines = []
        for b in self.fefo_order(batches):
            value, surplus = b.value_at_risk(self.today)
            lines.append(
                f"{self.status(b):8} {b.sku} {b.name}: {b.quantity} units, "
                f"expires {b.expiry} ({b.days_left(self.today)}d), "
                f"surplus {surplus} worth Rs.{value}")
        return lines


def demo():
    today = date(2026, 12, 22)
    batches = [
        Batch("MILK-1L", "Milk 1L", 40, date(2026, 12, 24), 60, daily_usage=8),
        Batch("MILK-1L", "Milk 1L", 30, date(2026, 12, 30), 60, daily_usage=8),
        Batch("RICE-5KG", "Rice 5kg", 12, date(2027, 6, 1), 420, daily_usage=0.5),
        Batch("YOG-400", "Yoghurt 400g", 25, date(2026, 12, 20), 45, daily_usage=5),
        Batch("CHEESE", "Cheese slices", 18, date(2027, 1, 4), 95, daily_usage=2),
    ]
    engine = ExpiryAlertEngine(today=today)
    print("Inventory report (FEFO order):")
    for line in engine.report(batches):
        print(" ", line)
    print("\nAlerts:", [f"{b.sku} {engine.status(b)}" for b in engine.alerts(batches)])
    taken, shortfall = engine.consume(batches, "MILK-1L", 50)
    print("Consumed 50 milk FEFO:", taken, "shortfall:", shortfall)
    print("Reorder suggestions (sku, name, stock, cover_days, order_qty):")
    for row in engine.reorder_suggestions(batches):
        print(" ", row)


if __name__ == "__main__":
    demo()
