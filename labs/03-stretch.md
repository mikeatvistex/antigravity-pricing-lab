# Lab 3: Stretch (30 minutes)

Pick one. Both need the generated database from Lab 2.

## Option A: Find out why it is slow

With a million order lines loaded, this request now takes a long time for your
busiest customer:

```powershell
Measure-Command { Invoke-RestMethod http://localhost:5080/customers/<busiest-customer-id>/summary }
```

1. Find your busiest customer with a quick query, or ask an agent to.
2. Record the response time and the returned total.
3. Ask an agent to diagnose the cause and propose a plan. Do not accept "add a cache".
   Ask it for evidence: which queries run, how many times, and what the query plan says.
4. Have it fix the problem. The schema may change here, so `datagen/CONTRACT.md` and the
   validator may need to change with it. Decide whether that is one agent's job or two.
5. Verify: the total for the same customer must be identical before and after, and
   the response should take well under a second.

**Discuss:** did the agent find every cause, or only the first one? How did you know when to stop?

## Option B: A larger feature with subagents

Give one agent this single request and let it decide how to split the work,
using dynamic subagents or `/swarm` if your build has it:

> Add customer-specific contract pricing. A contract gives one customer a fixed
> price for one product between two dates. A contract price replaces the list
> price, and volume discounts do not apply on top of it. Child customers inherit
> their parent's contracts unless they have their own. Cover the schema, the
> pricing rules, the quote endpoint, tests and the data generators.

1. Read the decomposition before any code is written. Would you have split it the same way?
2. Let it run. Watch how the subagents coordinate.
3. Review the result against the request, rule by rule.

**Discuss:** compare this with Lab 2, where you did the splitting yourself. Which gave a
better result? Which cost more? Which would you trust on your own codebase today?
