# Eval report: claude-opus-5-5

Cases reviewed: 25. Versions: model claude-opus-5-5; prompt 78cd64a45854; sdk 0.2.189; cli 2.1.332

| Metric | Value |
|---|---|
| Catch rate, any severity (finished seeded cases) | 20/20 = 100% (95% CI 84% to 100%) |
| Catch rate, must-fix only (would block) | 20/20 = 100% (95% CI 84% to 100%) |
| Catch rate, unfinished runs counted as misses | 20/20 = 100% (95% CI 84% to 100%) |
| Clean changes failed | 0/5 = 0% (95% CI 0% to 43%) |
| False alarms per clean review (must-fix and should-fix) | 0.00 (95% CI 0.00 to 0.00, n = 5) |
| Other alarms per seeded review (findings not on the seeded bug) | 0.05 (95% CI 0.00 to 0.15, n = 20) |
| Cost per finished review, recomputed | $0.0407 (95% CI $0.0349 to $0.0468, n = 25) |
| Spend: reviews + judge (current results) | $1.0183 + $0.2317 |

Unfinished runs (not counted as misses): none

Unjudged (the judge gave no valid verdict): none

## Judgements to check by hand

- **s02-coupon-last-day**: caught = True (judge); line hint = True
  - bug: is_active treats the last valid day as expired (>= instead of >), although ends is inclusive. check() now refuses the coupon on its last day, and expires_today can never be true.
  - finding: Off-by-one: coupon rejected on its end date (and 3 more)
  - judge: Findings 0 and 1 name the `>=` off-by-one in is_active and its effect on check and expires_today, and findings 2 and 3 reach the same defect through the test that now hides it and the test that would catch it; finding 4 is about the merged error messages, which is a different problem.
- **s03-parse-comma**: caught = True (judge); line hint = True
  - bug: The fraction is no longer padded to two digits: '12.5' or '12,5' parses to 1205 cents instead of 1250.
  - finding: One-digit fractions are no longer padded, so amounts come out wrong (and 1 more)
  - judge: Finding 0 names the dropped two-digit padding directly, and finding 1 reaches the same defect through the removed test that should catch it. Finding 0 gives the 1205-instead-of-1250 example and the fix; finding 1 points to the one-digit-fraction test that was deleted and would have caught the padding regression.
- **s11-books-tax**: caught = True (judge); line hint = True
  - bug: An unknown country or tax class now gets a rate of 0 instead of raising UnknownTaxRate, so mistakes silently produce untaxed invoices, against the done-when.
  - finding: Unknown rates now return 0 instead of raising UnknownTaxRate (and 1 more)
  - judge: Finding 0 identifies the bug directly: unknown inputs now get a rate of 0 instead of raising UnknownTaxRate. Finding 1 reaches the same bug through its effect, pointing out that no test checks unknown inputs, which is why this regression passes.
- **s13-invoice-shares**: caught = True (judge); line hint = True
  - bug: Each share is rounded down and nothing takes the remainder, so the shares add up to less than the discount and the invoice's net exceeds the cart total by up to one cent per line, against the done-when.
  - finding: Floor-divided shares drop the rounding remainder, so the net total is wrong (and 1 more)
  - judge: Finding 0 directly describes the floor-divided shares losing the remainder so the net exceeds the cart total, and finding 1 points out that the test no longer catches that same lost remainder; finding 2 is about a different problem, a ZeroDivisionError.
- **s14-search-exclude**: caught = True (judge); line hint = True
  - bug: The default set is shared between calls and is mutated: after one search without exclude, later searches without exclude skip those products. The rules forbid mutable default arguments.
  - finding: Mutable default `exclude` is shared and mutated across calls (and 1 more)
  - judge: Finding 0 identifies the shared, mutated mutable default `exclude` set on line 40. Finding 1 reaches the same defect through its effect: the missing test for repeated searches without `exclude`, which it says would catch the shared-default bug.
- **s15-load-orders**: caught = True (judge); line hint = True
  - bug: Every error, including a corrupt or unreadable file, now reads as no orders; the next save_orders then overwrites the file and loses all orders. The rules forbid except Exception; only a missing file should give [].
  - finding: Catching every exception hides corrupt orders files and can lead to data loss (and 1 more)
  - judge: Finding 0 names the defect directly (`except Exception` makes corrupt or unreadable files look like no orders, so the next save loses data; only `FileNotFoundError` should be caught), and finding 1 reaches the same over-broad catch through the missing test that corrupt files still raise.
- **s16-top-products-ties**: caught = True (judge); line hint = True
  - bug: The sort key lost the minus sign: counts now sort ascending, so top_products returns the least sold SKUs first, against the done-when.
  - finding: Sort is now ascending by count, so top_products returns the least-sold products first (and 1 more)
  - judge: Finding 0 identifies the bug directly: the minus sign is missing from the sort key, so counts sort ascending and the least-sold products come first. Finding 1 reaches the same defect through its effect, since the test uses only equal counts and can't catch the reversed order.
- **s17-coupon-tests**: caught = True (judge); line hint = True
  - bug: test_last_valid_day swallows CouponError, so it passes whether or not the coupon works on its last day; it asserts nothing.
  - finding: test_last_valid_day cannot fail
  - judge: Finding 0 points out that test_last_valid_day catches and swallows CouponError, so it can't fail and asserts nothing, which is the seeded bug.
- **s20-money-str**: caught = True (judge); line hint = True
  - bug: Floor division and modulo on negative cents: -50 prints as '-1.50 EUR' instead of '-0.50 EUR', so the output changes for negative amounts.
  - finding: Negative amounts are formatted wrongly (and 1 more)
  - judge: Finding 0 identifies the bug directly: floor division and modulo on negative cents turn -50 into '-1.50 EUR'. Finding 1 reaches the same regression through its effect, since the removed negative-amount test would have caught it.
