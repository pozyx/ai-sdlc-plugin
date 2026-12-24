# Verify: <title> (#<issue>)

Status: draft
Spec: [spec.md](spec.md), plan: [plan.md](plan.md). Verified on commit `<sha>`, <date>.

## Build and tests
`<build and test commands>` on `<sha>`: <passed / failed / skipped counts>.

## Acceptance criteria
<A row for every AC in the spec, and for every edge case no AC covers ("—" as its AC). "Covered by": the test names that
check it, and/or the browser step numbers below. An AC with neither is a finding.>
| AC | Covered by | Result |
|---|---|---|
| AC1 | `<TestClass.Method>`, step 1 | Pass / Fail / Not covered |

## Re-verification
<Only when something changed after the first verification; otherwise remove this section. A row for each time, newest last.
The last row's commit is the one this file now stands for.>
| Commit | Date | What changed since the row before | Redone | Result |
|---|---|---|---|---|
| `<sha>` | <date> | <e.g. review finding 2, fixed / only comments> | <build and tests, plus the AC rows and steps redone / build and tests only> | Pass / Fail |

## Browser smoke test
Driven by Claude in a real browser (<browser tool>). App: commit `<sha>`, started from the profile's `app` settings on
port <port>, with throwaway data (never the user's own). Setup: <what was in the data at the start, if anything>.
**Control:** <for a bug: the commit before the fix (`<sha>`); for a fix no test shows: the same commit without <what>.
Port <port>, own data. Or "None: <why no step needs one>".>

| # | Step | Expected (AC) | Result |
|---|---|---|---|
| 1 | | | Pass / Fail / Failed, fixed in `<sha>`, pass. Add "**Control fails:** <what it showed>" where a control ran |

## Findings
<Every failed row, AC without coverage, control that didn't fail, or problem seen on the way: what happened, and what was
done (fixed in `<sha>`, or waived and why). "None." if there are none.>
1.

## Notes
<How steps were driven (typed keys or scripted events), anything that limits what a Pass means, tests that were broken on
purpose to see them fail. Observations that aren't failures.>
-

Screenshot: [smoke-test.png](smoke-test.png) (<what it shows>)
