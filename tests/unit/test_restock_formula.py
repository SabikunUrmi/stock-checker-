from decimal import Decimal

from app.modules.restocking.services import compute_recommendation as calc

BASE = dict(pending=0, min_stock=10, units_sold=60, observation_days=30, lead_time=5, safety_days=3, cover_days=14)


def test_healthy_stock_needs_no_reorder():
    r = calc(available=20, **BASE)  # avg 2.0, safety 6, ROP max(10+6,10)=16, target 16+28=44
    assert r["avg"] == Decimal("2.0000") and r["safety_stock"] == 6 and r["reorder_point"] == 16 and r["target"] == 44
    assert r["suggested"] == 0 and r["urgency"] == "none"


def test_below_reorder_point_suggests_up_to_target():
    r = calc(available=10, **BASE)
    assert r["days_left"] == Decimal("5.0") and r["suggested"] == 34 and r["urgency"] == "high"  # 5 < 5+3


def test_critical_when_stock_will_run_out_before_delivery():
    assert calc(available=8, **BASE)["urgency"] == "critical"  # 4 days < 5 lead time
    assert calc(available=0, **BASE)["urgency"] == "critical" and calc(available=0, **BASE)["suggested"] == 44


def test_pending_orders_count_as_stock_on_order():
    assert calc(available=10, **{**BASE, "pending": 30})["suggested"] == 0
    assert calc(available=10, **{**BASE, "pending": 6})["suggested"] == 28  # position 16 <= ROP 16 -> 44 - 16
    assert calc(available=10, **{**BASE, "pending": 7})["suggested"] == 0   # position 17 > ROP 16


def test_no_sales_history_falls_back_to_minimum_stock_only():
    r = calc(available=3, pending=0, min_stock=10, units_sold=0, observation_days=0, lead_time=5, safety_days=3, cover_days=14)
    assert r["avg"] == 0 and r["days_left"] is None and r["reorder_point"] == 10 and r["suggested"] == 7
    assert r["urgency"] == "medium"
    assert any("no sales history" in line for line in r["calculation"])


def test_every_recommendation_explains_its_arithmetic():
    r = calc(available=10, **BASE)
    text = " ".join(r["calculation"])
    for fragment in ("60 units / 30 days", "reorder point", "target level", "stock position"):
        assert fragment in text


def test_rounding_is_deterministic_and_conservative():
    r = calc(available=50, pending=0, min_stock=0, units_sold=10, observation_days=3, lead_time=2, safety_days=1, cover_days=7)
    assert r["avg"] == Decimal("3.3333") and r["safety_stock"] == 4 and r["reorder_point"] == 11  # ceil(6.67)+4
    assert r == calc(available=50, pending=0, min_stock=0, units_sold=10, observation_days=3, lead_time=2, safety_days=1, cover_days=7)
