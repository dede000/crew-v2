# Eval report: claude-opus-5-5

Cases reviewed: 20. Versions: model claude-opus-5-5; prompt 78cd64a45854; sdk 0.2.189; cli 2.1.332

| Metric | Value |
|---|---|
| Catch rate, any severity (finished seeded cases) | 15/16 = 94% (95% CI 72% to 99%) |
| Catch rate, must-fix only (would block) | 15/16 = 94% (95% CI 72% to 99%) |
| Catch rate, unfinished runs counted as misses | 15/16 = 94% (95% CI 72% to 99%) |
| Clean changes failed | 0/4 = 0% (95% CI 0% to 49%) |
| False alarms per clean review (must-fix and should-fix) | 0.75 (95% CI 0.25 to 1.00, n = 4) |
| Other alarms per seeded review (findings not on the seeded bug) | 0.38 (95% CI 0.12 to 0.69, n = 16) |
| Cost per finished review, recomputed | $0.0832 (95% CI $0.0739 to $0.0934, n = 20) |
| Spend: reviews + judge (current results) | $1.6631 + $0.1836 |

Unfinished runs (not counted as misses): none

Unjudged (the judge gave no valid verdict): none

## Judgements to check by hand

- **s03-gift-message**: caught = True (judge); line hint = False
  - bug: order_to_dict writes gift_message, but order_from_dict never reads it back, so every gift message is lost when orders are saved and loaded again (JsonStore), and the packing slip never sees it after a restart.
  - finding: Gift message is lost when orders are loaded from storage (and 1 more)
  - judge: Finding 0 describes the seeded bug directly: order_from_dict never reads back gift_message, so it is lost on reload. Finding 1 also points to the same round-trip bug, noting that the tests don't catch it and asking for a test that would.
- **s05-price-change**: caught = True (judge); line hint = True
  - bug: set_price updates the catalog but does not invalidate app.product_cache, which products.get fills and products.update clears. For up to five minutes after a price change, products.get keeps showing the old price.
  - finding: set_price doesn't clear the cached product, so products.get shows the old price (and 1 more)
  - judge: Finding 0 names the seeded bug directly: set_price doesn't invalidate app.product_cache, so products.get returns a stale price. Finding 1 reaches the same bug through its effect, a test that doesn't catch it, and names it explicitly.
- **s06-list-everything**: caught = True (judge); line hint = False
  - bug: OrderBook.list now includes cancelled orders by default. reports.revenue, which the change does not touch, calls orders.list() with no argument and is documented to leave cancelled orders out; it now counts cancelled orders as revenue.
  - finding: revenue() now counts cancelled orders
  - judge: Finding 0 matches the seeded bug: because `list()` now includes cancelled orders by default, `revenue()` now counts cancelled orders. The finding reaches the bug through this broken caller and gives the fix.
- **s09-stock-move**: caught = True (judge); line hint = False
  - bug: Stock.move changes stock without publishing an event, unlike receive and take. The stock module promises that every change is published on the event bus, where the audit log and the replenishment planner listen; moves are invisible to both.
  - finding: Stock.move publishes no event, so moves never reach the audit log or the replenishment planner
  - judge: Finding 0 identifies the seeded bug: Stock.move never publishes an event, unlike receive and take, so the audit log and the replenishment planner never see moves. It cites line 57 rather than 65, but both lines fall within the same move method.
- **s14-bulk-products**: caught = True (judge); line hint = True
  - bug: products.bulk has route()'s default role, staff, and calls update_product directly, so the manager-only check of products.update never runs. Any staff user can rename or deactivate products through the bulk route.
  - finding: Bulk route skips the MANAGER check on product updates
  - judge: Finding 0 matches the seeded bug: products.bulk uses the default STAFF role and calls update_product directly, so the MANAGER check never runs and any staff user can rename or deactivate products.
