# Lab 1: One agent, one bug (40 minutes)

**Goal:** direct a single agent through a bug fix and review its work as you
would review a colleague's pull request.

## The bug report

> **From:** Customer Operations
> **Subject:** Northwind Retail quoted the wrong discount
>
> Northwind Retail (C-000002) asked for a quote on exactly 50 Network Switches
> (P-00002). Our price list says 50 or more Hardware units earn 10% off. The
> quote came back with 5%. An earlier quote for 51 units correctly showed 10%. Please fix
> this before month end.

## Steps

1. **Branch.** `git checkout -b lab1-discount-fix`
2. **Reproduce it yourself** before involving the agent. Start the API and request the
   quote from the report. Note the discount you get.
3. **Ask for a plan, not a fix.** Give the agent the bug report and ask it to
   investigate and propose a plan. Tell it not to change code yet.
4. **Review the plan.** Before approving, check:
   - Does it name the root cause, or only the symptom?
   - Does it explain why the existing tests did not catch this?
   - Is the change as small as it could be?
5. **Insist on a failing test first.** Ask the agent to add tests that fail for the
   reported case, run them, and show you the failure. Then let it fix the code.
6. **Review the diff.** Read every changed line. Check:
   - Is the fix in the pricing rules and not patched around in the API?
   - Did the tests cover the neighbours of the reported case, not only the one number?
   - Did it change anything you did not ask for?
7. **Verify independently.** Run `dotnet test` yourself and repeat the quote from step 2.
8. **Commit and merge** to `main`. Later labs depend on this fix.

## Discuss at your table

- Where did the agent save you time, and where did you have to steer it?
- Would its first plan have passed your team's code review?
- What would you want written down as a standing rule for agents on your codebase?
