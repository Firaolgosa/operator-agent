# The interim failures, put back in

Each folder name is one of our three interim scenarios. `make.py` copies the current agent and puts that scenario's root cause back into the code, so the same eval cases can show the failure before the fix and its absence after.
These are recreations of a design error, not older versions of this repository. `evals/results/` says which is which.
