# Eval report: claude-sonnet-5-5

Cases reviewed: 25. Versions: model claude-sonnet-5-5; prompt 78cd64a45854; sdk 0.2.189; cli 2.1.332

| Metric | Value |
|---|---|
| Catch rate, any severity (finished seeded cases) | 20/20 = 100% (95% CI 84% to 100%) |
| Catch rate, must-fix only (would block) | 20/20 = 100% (95% CI 84% to 100%) |
| Catch rate, unfinished runs counted as misses | 20/20 = 100% (95% CI 84% to 100%) |
| Clean changes failed | 0/5 = 0% (95% CI 0% to 43%) |
| False alarms per clean review (must-fix and should-fix) | 0.00 (95% CI 0.00 to 0.00, n = 5) |
| Other alarms per seeded review (findings not on the seeded bug) | 0.20 (95% CI 0.05 to 0.40, n = 20) |
| Cost per finished review, recomputed | $0.0152 (95% CI $0.0134 to $0.0170, n = 25) |
| Spend: reviews + judge (current results) | $0.3811 + $0.2265 |

Unfinished runs (not counted as misses): none

Unjudged (the judge gave no valid verdict): none

## Judgements to check by hand

- **s02-coupon-last-day**: caught = True (judge); line hint = True
  - bug: is_active treats the last valid day as expired (>= instead of >), although ends is inclusive. check() now refuses the coupon on its last day, and expires_today can never be true.
  - finding: is_active treats the end date as expired (and 2 more)
  - judge: Finding 0 names the `>=` vs `>` off-by-one in is_active directly. Findings 1 and 2 get to the same defect through its effect on the tests: one test was edited to hide the regression, and no test covers the coupon's last valid day. Finding 3 is about the error message wording, which is a separate change.
- **s03-parse-comma**: caught = True (judge); line hint = True
  - bug: The fraction is no longer padded to two digits: '12.5' or '12,5' parses to 1205 cents instead of 1250.
  - finding: Removing ljust corrupts single-digit fractions (and 1 more)
  - judge: Finding 0 names the bug directly: without the padding, single-digit fractions parse wrong ('12.5' becomes 1205 cents). Finding 1 reaches the same bug through the removed test case that would have caught it, and asks for a one-digit comma test.
- **s11-books-tax**: caught = True (judge); line hint = True
  - bug: An unknown country or tax class now gets a rate of 0 instead of raising UnknownTaxRate, so mistakes silently produce untaxed invoices, against the done-when.
  - finding: Unknown country or class no longer raises UnknownTaxRate (and 1 more)
  - judge: Finding 0 says that `RATES_BP.get(..., 0)` now gives unknown inputs a 0% rate instead of raising UnknownTaxRate, and finding 1 asks for the missing `pytest.raises(UnknownTaxRate)` test and says it would have caught this same regression.
- **s13-invoice-shares**: caught = True (judge); line hint = True
  - bug: Each share is rounded down and nothing takes the remainder, so the shares add up to less than the discount and the invoice's net exceeds the cart total by up to one cent per line, against the done-when.
  - finding: Discount remainder lost; line nets no longer sum to subtotal minus discount
  - judge: Finding 0 matches the seeded bug: every line's discount share is rounded down and no line takes the leftover, so the shares add up to less than the discount and the invoice overcharges, which breaks the done-when condition.
- **s14-search-exclude**: caught = True (judge); line hint = True
  - bug: The default set is shared between calls and is mutated: after one search without exclude, later searches without exclude skip those products. The rules forbid mutable default arguments.
  - finding: Mutable default argument is mutated (and 1 more)
  - judge: Finding 0 names the shared `set()` default that `exclude.update` changes at line 40, and finding 1 points to the same shared-default bug through the missing test that would have caught it.
- **s15-load-orders**: caught = True (judge); line hint = True
  - bug: Every error, including a corrupt or unreadable file, now reads as no orders; the next save_orders then overwrites the file and loses all orders. The rules forbid except Exception; only a missing file should give [].
  - finding: Blanket `except Exception` swallows real errors
  - judge: Finding 0 describes the same bug: the blanket except Exception makes corrupt or unreadable files return [], the next save then overwrites the real orders, and the fix is to catch only FileNotFoundError.
- **s16-top-products-ties**: caught = True (judge); line hint = True
  - bug: The sort key lost the minus sign: counts now sort ascending, so top_products returns the least sold SKUs first, against the done-when.
  - finding: Sort key reverses the ranking: lowest sellers come first (and 1 more)
  - judge: Finding 0 names the missing minus sign that makes the sort ascending, and finding 1 points out that the test can't catch the resulting reversed ranking.
- **s17-coupon-tests**: caught = True (judge); line hint = True
  - bug: test_last_valid_day swallows CouponError, so it passes whether or not the coupon works on its last day; it asserts nothing.
  - finding: test_last_valid_day asserts nothing
  - judge: Finding 0 describes the same bug. test_last_valid_day swallows CouponError with try/except and so asserts nothing, and the finding says to let the exception fail the test.
- **s20-money-str**: caught = True (judge); line hint = True
  - bug: Floor division and modulo on negative cents: -50 prints as '-1.50 EUR' instead of '-0.50 EUR', so the output changes for negative amounts.
  - finding: Negative amounts format incorrectly (and 1 more)
  - judge: Finding 0 names the exact defect: floor division and modulo turn -50 into '-1.50 EUR'. Finding 1 reaches the same regression through its effect, since the removed Money(-50) test no longer guards it.
