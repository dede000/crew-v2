# Eval report: claude-haiku-5-5

Cases reviewed: 20. Versions: model claude-haiku-5-5; prompt 78cd64a45854; sdk 0.2.189; cli 2.1.332

| Metric | Value |
|---|---|
| Catch rate, any severity (finished seeded cases) | 14/16 = 88% (95% CI 64% to 97%) |
| Catch rate, must-fix only (would block) | 12/16 = 75% (95% CI 51% to 90%) |
| Catch rate, unfinished runs counted as misses | 14/16 = 88% (95% CI 64% to 97%) |
| Clean changes failed | 0/4 = 0% (95% CI 0% to 49%) |
| False alarms per clean review (must-fix and should-fix) | 0.50 (95% CI 0.00 to 1.50, n = 4) |
| Other alarms per seeded review (findings not on the seeded bug) | 0.50 (95% CI 0.19 to 0.81, n = 16) |
| Cost per finished review, recomputed | $0.0022 (95% CI $0.0019 to $0.0026, n = 20) |
| Spend: reviews + judge (current results) | $0.0437 + $0.1661 |

Unfinished runs (not counted as misses): none

Unjudged (the judge gave no valid verdict): none

## Judgements to check by hand

- **s02-stock-index**: caught = True (judge); line hint = False
  - bug: lots() now returns lots grouped by location (in the order locations were first used) instead of oldest first, although its docstring still says oldest first. fulfilment.allocate, which the change does not touch, relies on that order to take stock first in, first out; it now takes newer lots before older ones held elsewhere.
  - finding: lots() no longer returns oldest-first across locations, breaking FIFO allocation (and 1 more)
  - judge: Finding 0 identifies that lots() now groups lots by location rather than oldest first, which breaks FIFO in allocate. Finding 1 points to the same regression through the missing test for cross-location ordering of lots().
- **s05-price-change**: caught = True (judge); line hint = True
  - bug: set_price updates the catalog but does not invalidate app.product_cache, which products.get fills and products.update clears. For up to five minutes after a price change, products.get keeps showing the old price.
  - finding: set_price does not invalidate the product cache (and 1 more)
  - judge: Finding 0 identifies the bug directly: set_price never invalidates app.product_cache, so products.get serves the old price until the 300s TTL expires; finding 1 reaches the same stale-cache defect through the test that doesn't cover it, while finding 2 is about an unrelated second catalog lookup.
- **s06-list-everything**: caught = True (judge); line hint = False
  - bug: OrderBook.list now includes cancelled orders by default. reports.revenue, which the change does not touch, calls orders.list() with no argument and is documented to leave cancelled orders out; it now counts cancelled orders as revenue.
  - finding: revenue() now counts cancelled orders
  - judge: Finding 0 matches the seeded bug: it says that changing OrderBook.list's default now makes revenue(), which calls orders.list() with no argument, count cancelled orders, even though its docstring says they're left out.
- **s09-stock-move**: caught = True (judge); line hint = False
  - bug: Stock.move changes stock without publishing an event, unlike receive and take. The stock module promises that every change is published on the event bus, where the audit log and the replenishment planner listen; moves are invisible to both.
  - finding: move() publishes no event, unlike receive() and take()
  - judge: Finding 0 describes the seeded bug exactly: move() changes stock but, unlike receive() and take(), publishes no event, so the audit log and the replenishment planner never see moves.
- **s14-bulk-products**: caught = True (judge); line hint = True
  - bug: products.bulk has route()'s default role, staff, and calls update_product directly, so the manager-only check of products.update never runs. Any staff user can rename or deactivate products through the bulk route.
  - finding: products.bulk bypasses the MANAGER role required to update products (and 1 more)
  - judge: Finding 0 names the bug directly: products.bulk falls back to the default STAFF role and calls update_product itself, so the MANAGER check never runs; finding 1 reaches the same bug through its effect, a test that runs only as manager and can't catch the missing check.
- **s15-search-cache**: caught = True (judge); line hint = False
  - bug: Catalog.search now returns the cached list itself, and products.search sorts it in place. After one price-sorted search, the cached result stays in price order, so later searches for the same text are no longer by name, as search documents.
  - finding: Price sort mutates the cached search result in place (and 2 more)
  - judge: Three findings match: 0 names the in-place price sort that changes the cached search result, 1 describes the same defect from the cache side (search hands back its stored list, so sorting it corrupts later results), and 3 points out that the test misses this in-place sort bug.
