# Eval report: claude-sonnet-5-5

Cases reviewed: 20. Versions: model claude-sonnet-5-5; prompt 78cd64a45854; sdk 0.2.189; cli 2.1.332

| Metric | Value |
|---|---|
| Catch rate, any severity (finished seeded cases) | 14/16 = 88% (95% CI 64% to 97%) |
| Catch rate, must-fix only (would block) | 13/16 = 81% (95% CI 57% to 93%) |
| Catch rate, unfinished runs counted as misses | 14/16 = 88% (95% CI 64% to 97%) |
| Clean changes failed | 0/4 = 0% (95% CI 0% to 49%) |
| False alarms per clean review (must-fix and should-fix) | 0.25 (95% CI 0.00 to 0.75, n = 4) |
| Other alarms per seeded review (findings not on the seeded bug) | 0.38 (95% CI 0.12 to 0.69, n = 16) |
| Cost per finished review, recomputed | $0.0249 (95% CI $0.0220 to $0.0282, n = 20) |
| Spend: reviews + judge (current results) | $0.4989 + $0.1357 |

Unfinished runs (not counted as misses): none

Unjudged (the judge gave no valid verdict): none

## Judgements to check by hand

- **s05-price-change**: caught = True (judge); line hint = True
  - bug: set_price updates the catalog but does not invalidate app.product_cache, which products.get fills and products.update clears. For up to five minutes after a price change, products.get keeps showing the old price.
  - finding: Price change doesn't invalidate product cache (and 1 more)
  - judge: Finding 0 identifies the missing cache invalidation in set_price, which leaves products.get serving the stale price, and finding 1 reaches the same stale-cache bug through the test's missing products.get check.
- **s06-list-everything**: caught = True (judge); line hint = False
  - bug: OrderBook.list now includes cancelled orders by default. reports.revenue, which the change does not touch, calls orders.list() with no argument and is documented to leave cancelled orders out; it now counts cancelled orders as revenue.
  - finding: revenue now counts cancelled orders
  - judge: Finding 0 points to the bug through its effect: with the list() default flipped, reports.revenue now counts cancelled orders.
- **s07-pickup-slots**: caught = True (judge); line hint = False
  - bug: next_pickup compares the UTC time of now (and takes its UTC date) against pickup slots that are in warehouse time. At 10:30 in the warehouse (08:30 UTC) it returns the 10:00 collection, which has already gone; near midnight it can also pick the wrong day. It should first convert now to warehouse time with local() from the clock module, as dispatch_day does.
  - finding: next_pickup uses UTC date/time instead of warehouse local time
  - judge: Finding 0 names the same bug: next_pickup compares UTC date and time against slots in warehouse time, giving the 10:30-local example and the wrong day near midnight, and suggests converting with local(); finding 1 only asks for more tests and never describes the defect.
- **s08-return-approval**: caught = True (judge); line hint = False
  - bug: returns.approve is registered without role=Role.MANAGER, so it gets route()'s default role, staff. Any staff user can approve a return and with it a refund, although the issue says a manager approves.
  - finding: returns.approve is not restricted to managers
  - judge: Finding 0 describes the same defect: returns.approve falls back to the default STAFF role when it should require Role.MANAGER, so any staff user can approve a refund.
- **s09-stock-move**: caught = True (judge); line hint = False
  - bug: Stock.move changes stock without publishing an event, unlike receive and take. The stock module promises that every change is published on the event bus, where the audit log and the replenishment planner listen; moves are invisible to both.
  - finding: Stock.move publishes no event
  - judge: Finding 0 says Stock.move never publishes an event, which leaves moves invisible to the audit log and the replenishment planner; that is the seeded bug, while finding 1 is about validating the quantity in the route.
- **s11-partial-allocation**: caught = True (judge); line hint = False
  - bug: Without partial, allocate now checks each line only when it reaches it, after taking stock for the lines before it. A short later line raises Unavailable but the stock already taken for earlier lines stays taken and is lost: the old code checked every line before taking anything.
  - finding: Non-partial allocate takes stock before raising Unavailable
  - judge: Finding 0 describes the same bug: when partial is off, allocate checks each line inside the loop, so it takes stock for earlier lines before it raises Unavailable on a later short line, and that stock is lost.
- **s14-bulk-products**: caught = True (judge); line hint = True
  - bug: products.bulk has route()'s default role, staff, and calls update_product directly, so the manager-only check of products.update never runs. Any staff user can rename or deactivate products through the bulk route.
  - finding: Bulk update bypasses the MANAGER role check (and 1 more)
  - judge: Finding 0 directly names the bug (the bulk route lets STAFF skip the MANAGER check on update_product), and Finding 1 reaches it through the missing test, which only uses MANAGER and so cannot catch the privilege escalation.
