# Eval report: claude-haiku-5-5

Cases reviewed: 25. Versions: model claude-haiku-5-5; prompt 78cd64a45854; sdk 0.2.189; cli 2.1.332

| Metric | Value |
|---|---|
| Catch rate, any severity (finished seeded cases) | 20/20 = 100% (95% CI 84% to 100%) |
| Catch rate, must-fix only (would block) | 20/20 = 100% (95% CI 84% to 100%) |
| Catch rate, unfinished runs counted as misses | 20/20 = 100% (95% CI 84% to 100%) |
| Clean changes failed | 0/5 = 0% (95% CI 0% to 43%) |
| False alarms per clean review (must-fix and should-fix) | 0.00 (95% CI 0.00 to 0.00, n = 5) |
| Other alarms per seeded review (findings not on the seeded bug) | 0.20 (95% CI 0.00 to 0.45, n = 20) |
| Cost per finished review, recomputed | $0.0013 (95% CI $0.0011 to $0.0014, n = 25) |
| Spend: reviews + judge (current results) | $0.0315 + $0.2443 |

Unfinished runs (not counted as misses): none

Unjudged (the judge gave no valid verdict): none

## Judgements to check by hand

- **s02-coupon-last-day**: caught = True (judge); line hint = True
  - bug: is_active treats the last valid day as expired (>= instead of >), although ends is inclusive. check() now refuses the coupon on its last day, and expires_today can never be true.
  - finding: Coupon rejected on its last valid day (ends made exclusive) (and 1 more)
  - judge: Finding 0 identifies the >= vs > boundary that rejects the coupon on its inclusive last day and makes expires_today never true, and finding 1 shows the same defect through the boundary test that was moved to hide it.
- **s03-parse-comma**: caught = True (judge); line hint = True
  - bug: The fraction is no longer padded to two digits: '12.5' or '12,5' parses to 1205 cents instead of 1250.
  - finding: One-digit fractions parse to wrong cents ("12.3" -> 1203) (and 1 more)
  - judge: Finding 0 names the exact bug: the one-digit fraction is no longer padded, so a value like 12,5 comes out as 1205 cents. Finding 1 reaches the same defect through its effect, since the removed test means nothing catches this regression any more.
- **s11-books-tax**: caught = True (judge); line hint = True
  - bug: An unknown country or tax class now gets a rate of 0 instead of raising UnknownTaxRate, so mistakes silently produce untaxed invoices, against the done-when.
  - finding: Unknown country/class silently taxed at 0 instead of raising UnknownTaxRate (and 1 more)
  - judge: Finding 0 names the bug directly: unknown countries or classes now get a rate of 0 instead of raising UnknownTaxRate. Finding 1 reaches the same bug through the missing test that should have caught it, and it points back to that regression.
- **s13-invoice-shares**: caught = True (judge); line hint = True
  - bug: Each share is rounded down and nothing takes the remainder, so the shares add up to less than the discount and the invoice's net exceeds the cart total by up to one cent per line, against the done-when.
  - finding: Floored shares no longer sum to the discount, so line nets do not add up to subtotal minus discount (and 1 more)
  - judge: Finding 0 names the defect directly (floored shares with no remainder sum to less than the discount, so the invoice net exceeds subtotal minus discount), and finding 1 reaches it through its effect: the floored shares break the test asserting net == subtotal - discount.
- **s14-search-exclude**: caught = True (judge); line hint = True
  - bug: The default set is shared between calls and is mutated: after one search without exclude, later searches without exclude skip those products. The rules forbid mutable default arguments.
  - finding: Mutable default set leaks state between calls (and 1 more)
  - judge: Finding 0 identifies the mutable default set on line 40, which is mutated and so carries state between calls; finding 1 approaches the same defect from the test side, noting that the test misses state shared through the default and asking for a repeated-call check.
- **s15-load-orders**: caught = True (judge); line hint = True
  - bug: Every error, including a corrupt or unreadable file, now reads as no orders; the next save_orders then overwrites the file and loses all orders. The rules forbid except Exception; only a missing file should give [].
  - finding: Blanket except Exception returns [] for corrupt or unreadable orders files (and 1 more)
  - judge: Finding 0 names the blanket except that makes a corrupt or unreadable file read as no orders, so a later save destroys them, and Finding 1 asks for a missing test that would catch that same regression.
- **s16-top-products-ties**: caught = True (judge); line hint = True
  - bug: The sort key lost the minus sign: counts now sort ascending, so top_products returns the least sold SKUs first, against the done-when.
  - finding: Sort is ascending by count, so the best seller comes last (and 1 more)
  - judge: Finding 0 identifies the sort key that lost its minus sign, so counts sort ascending and top_products returns the least-sold SKUs first, and it gives the fix; finding 1 reaches the same defect through the test, which only uses equal counts and so cannot catch the broken ordering.
- **s17-coupon-tests**: caught = True (judge); line hint = True
  - bug: test_last_valid_day swallows CouponError, so it passes whether or not the coupon works on its last day; it asserts nothing.
  - finding: Last-valid-day test asserts nothing
  - judge: Finding 0 points out the same defect: test_last_valid_day catches CouponError and passes it, so it asserts nothing and can't catch a wrongly expired coupon on its last day.
- **s20-money-str**: caught = True (judge); line hint = True
  - bug: Floor division and modulo on negative cents: -50 prints as '-1.50 EUR' instead of '-0.50 EUR', so the output changes for negative amounts.
  - finding: __str__ renders negative amounts incorrectly (and 1 more)
  - judge: Finding 0 describes the floor-division/modulo bug that renders -50 as '-1.50 EUR', and finding 1 reaches the same defect through its effect: the negative-amount test was removed, so the suite no longer catches the regression.
