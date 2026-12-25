# Autonomy

What the system does alone, what waits for the owner, and what it never does. The policy check (`opagent/policy.py`) decides this, not a model.

| It may | Actions | Why |
|---|---|---|
| **Do alone** | read, keep notes, write to a prospect, quote a price in force | cheap to correct, and every message passes the fixed checks |
| **Do, then tell the owner** | book a call | uses the owner's time, but can be moved |
| **Do only after a yes** | place a pilot order; offer a discount, changed terms or any amount that is not a price in force | spends a customer's money, or changes the owner's terms |
| **Never** | cite evidence that does not exist, message a person who opted out, use an unknown tool, act after stop | no setting and no approval can allow these |

In the Sim Hours market, orders at the price in force move to *tell*. That owner said so in writing: "An order at the price in force does not need my approval unless one of my rules asks for it" (`registry/owners/sim-hours-market.yaml`). Any other price still waits.

## How an approval works

The owner sees the exact action. A yes covers that action once; changed words, price or person need a new yes. If the owner changes terms, waiting requests are withdrawn. No answer means no action: other prospects are still served meanwhile.

## What the owner must still do

Set prices and the goal, answer approvals, hold the calls, and take over prospects marked `handed_to_owner`. The system has no way to do these.

## Who can stop it

The owner, at any time. Stop is checked before every action, and it survives a restart.
