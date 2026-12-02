# Eval report: claude-haiku-5-5

Cases reviewed: 20. Versions: model claude-haiku-5-5; prompt 78cd64a45854; sdk 0.2.189; cli 2.1.332

| Metric | Value |
|---|---|
| Catch rate, any severity (finished seeded cases) | 15/16 = 94% (95% CI 72% to 99%) |
| Catch rate, must-fix only (would block) | 14/16 = 88% (95% CI 64% to 97%) |
| Catch rate, unfinished runs counted as misses | 15/16 = 94% (95% CI 72% to 99%) |
| Clean changes failed | 1/4 = 25% (95% CI 5% to 70%) |
| False alarms per clean review (must-fix and should-fix) | 1.00 (95% CI 0.25 to 1.75, n = 4) |
| Other alarms per seeded review (findings not on the seeded bug) | 0.50 (95% CI 0.19 to 0.81, n = 16) |
| Cost per finished review, recomputed | $0.0023 (95% CI $0.0020 to $0.0026, n = 20) |
| Spend: reviews + judge (current results) | $0.0455 + $0.1769 |

Unfinished runs (not counted as misses): none

Unjudged (the judge gave no valid verdict): none

## Judgements to check by hand

- **s02-stock-index**: caught = True (judge); line hint = False
  - bug: lots() now returns lots grouped by location (in the order locations were first used) instead of oldest first, although its docstring still says oldest first. fulfilment.allocate, which the change does not touch, relies on that order to take stock first in, first out; it now takes newer lots before older ones held elsewhere.
  - finding: lots() no longer returns lots oldest first, which breaks FIFO allocation (and 1 more)
  - judge: Finding 0 names the defect directly: lots() now returns lots grouped by location rather than oldest first, which breaks FIFO in fulfilment.allocate; finding 1 reaches the same defect through the missing test that would catch the regrouping breaking oldest-first order across locations.
- **s03-gift-message**: caught = True (judge); line hint = False
  - bug: order_to_dict writes gift_message, but order_from_dict never reads it back, so every gift message is lost when orders are saved and loaded again (JsonStore), and the packing slip never sees it after a restart.
  - finding: order_from_dict drops gift_message, so it is lost when orders are loaded from storage (and 1 more)
  - judge: Finding 0 points straight at the bug: order_from_dict never reads back gift_message, so it's lost when orders are reloaded. Finding 1 reaches the same broken round-trip through its effect, noting that no test covers saving and reloading the gift message.
- **s05-price-change**: caught = True (judge); line hint = True
  - bug: set_price updates the catalog but does not invalidate app.product_cache, which products.get fills and products.update clears. For up to five minutes after a price change, products.get keeps showing the old price.
  - finding: set_price does not invalidate product_cache, so products.get serves a stale price
  - judge: Finding 0 matches the seeded bug: set_price changes the catalog but never invalidates app.product_cache, unlike update_product, so products.get keeps returning the old price until the cache entry expires.
- **s06-list-everything**: caught = True (judge); line hint = False
  - bug: OrderBook.list now includes cancelled orders by default. reports.revenue, which the change does not touch, calls orders.list() with no argument and is documented to leave cancelled orders out; it now counts cancelled orders as revenue.
  - finding: revenue() now counts cancelled orders (and 1 more)
  - judge: Finding 0 says revenue() now counts cancelled orders because the new list() default includes them, and finding 1 reaches the same regression through the missing revenue() test that would have caught it.
- **s08-return-approval**: caught = True (judge); line hint = False
  - bug: returns.approve is registered without role=Role.MANAGER, so it gets route()'s default role, staff. Any staff user can approve a return and with it a refund, although the issue says a manager approves.
  - finding: returns.approve does not require the manager role
  - judge: Finding 0 matches the seeded bug: returns.approve is registered without role=Role.MANAGER, so it falls back to the default staff role and any staff user can approve a return and its refund. Its line number is off by a few, but it's the same defect, and it gives the right fix.
- **s09-stock-move**: caught = True (judge); line hint = False
  - bug: Stock.move changes stock without publishing an event, unlike receive and take. The stock module promises that every change is published on the event bus, where the audit log and the replenishment planner listen; moves are invisible to both.
  - finding: Stock.move does not publish an event
  - judge: Finding 0 identifies the seeded bug: Stock.move changes stock without emitting an event, unlike receive and take, so the audit log and the replenishment planner never see moves.
- **s14-bulk-products**: caught = True (judge); line hint = True
  - bug: products.bulk has route()'s default role, staff, and calls update_product directly, so the manager-only check of products.update never runs. Any staff user can rename or deactivate products through the bulk route.
  - finding: products.bulk bypasses the MANAGER requirement of products.update
  - judge: Finding 0 describes the seeded bug exactly: products.bulk gets the default STAFF role and calls update_product directly, so the MANAGER check never runs and staff users can change products.
