# What we sell

Two products, each described once in `registry/products/`. The agents read those entries; nothing about a product is written in code or prompts. **Prices and the goal are placeholders until the owner confirms them.**

| Product | What the customer gets | Price | Limits we say out loud |
|---|---|---|---|
| Change delivery (`delivery-harness`) | A written spec turned into a checked, released change | 240 USD per accepted change | Tested only on two simulated support-desk clients. No paying customer yet. Results for a new client vary between runs. |
| Release check audit (`release-check-audit`) | A report on how many deliberately planted bugs the customer's own release checks catch | 400 USD per repository | The method has run only on our own two Python products. It measures checks; it does not fix them. |

## Claims an agent may make

| Id | Claim | Evidence (in the Week 2 repository `trp2-harness`) |
|---|---|---|
| H1 | Its release checks caught 18 of 20 planted bugs; the 2 missed do not change behaviour. | `results/mutants.md` |
| H2 | Best scores on two simulated clients: 94 (Halden Trail) and 72 (Larkspur Pantry). | `CLAIMS.md`, C11 |
| A1 | The audit method, run on our own two products, planted 20 bugs and showed 18 caught; it led to two new checks. | `results/mutants.md`; `CLAIMS.md`, C4 |

Anything else a prospect asks for (certificates, references, other languages, guarantees) gets the answer "we do not have that".

**Who it is for:** software teams of about 5 to 100 people with a backlog of small, well-described changes.
**Goal:** 8 qualified calls booked in 4 weeks (placeholder). **Owner:** the person who runs this repository.
