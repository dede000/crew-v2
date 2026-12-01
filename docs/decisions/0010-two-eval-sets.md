# 0010 Two eval sets

- Status: decided
- Date: 2026-12-01
- Amended: 2026-12-01, after a design audit

## Context
The reviewer needs numbers before it may block (0008), and a reader needs numbers they can reproduce. The first consumer's code is private. The eval budget is $100 a month (0009). Small sets give wide intervals: about ±22 points on a catch rate at 20 cases, about ±14 at 50.

## Decision
- **Public set.** About 20 small seeded-bug cases in a fixture inside this repository. Anyone can re-run it. It is built first, because the harness is developed on it. Its interval is stated next to every number from it, and the set grows when the eval budget allows.
- **Private set.** 50 to 100 cases mined from the first consumer's history: each fix commit is traced back to the change that introduced the bug, and clean changes serve as negatives.
- **Where the private eval runs.** On the developer's machine with the eval key, never in this repository's Actions, whose logs are public. Only aggregate numbers are published.
- **Budget per sweep.** A sweep is at most 50 private cases on three models, about $68 at estimated prices. The eval key also pays for reviews on this repository, so that is about one sweep a month. A larger sweep is split across months.
- **Per-run cap.** Eval runs use a higher per-run cap than live reviews, or none; the eval key's credit and workspace limit are the stops (0009). A run that hits a cap is recorded as not finished, not as a miss.
- **Labelling.** Mining is AI-assisted and the owner spot-checks a sample.
- **Grading.** A finding counts as a catch when a judge model matches it to the known bug; a sample of those judgements is checked by hand.
- **Metrics, per model:** catch rate, false alarms per review, cost per review. Each is published with its confidence interval and case count.
- **Other vendors' reviewers** are comparison points on the public set. The consumer's private code goes to no other vendor until the owner has read that vendor's data terms.

## Alternatives rejected
- **Private set only.** Nobody outside could check a number.
- **Public set only.** Seeded cases say little about real work.
- **Hand labelling throughout.** Too slow for one person.
- **A larger public set from the start.** The eval budget pays for about one sweep a month; the interval is stated instead.
- **Evals under the live per-run cap.** A capped run returns no output and would count as a miss.
- **Running the private eval in this repository's Actions.** Public logs record every tool call, so consumer code and facts could leak.
- **Publishing point estimates alone.** At these sizes they overstate what the numbers show.

## Consequences
- Published numbers from the private set rest on trust; the public set is what a reader can verify. The README keeps the two apart.
- The judge model is itself a source of error, which the hand-checked sample bounds.
- Small differences between models will not be distinguishable at these sizes.
- The cost per sweep is an estimate until the first sweep measures it; the sweep size follows the measured cost.
