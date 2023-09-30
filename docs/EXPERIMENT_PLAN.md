# Experiment plan

## Diagnostic protocol v1

The data are synthetic. Each independent unit is an eight-lot auction generated once from an integer group seed. Training groups use seeds 10000–10255. Validation uses 20000–20063. Holdout groups use 30000–30399. Never refit on holdout. There are three initializations, 31, 47 and 89, plus exact planning and a reserve-based heuristic. Each policy runs on the same 400 holdout groups in a rotated seat against the same two heuristic opponents, for 2,000 diagnostic auctions. The groups, bids permitted, peer policies, schedules, cap and scoring functions are shared across methods.

The fit target is inclusion in an exact small-window feasible plan. Train seven logistic parameters with full-batch gradient descent, 45 epochs and fixed step size 0.30. A validation probability cutoff is selected independently from 0.35, 0.50 and 0.65 by accuracy, with the earliest candidate resolving ties. Keep all initial and final parameters and epoch losses. Verify the parameters move and the holdout uses the frozen features and cutoff.

The endpoint is paired final fantasy-free numeric utility for the controlled diagnostic seat, relative to the reserve heuristic. The evaluator's synthetic latent utility is withheld from the live policies. Negative and zero pairs remain in the results. No superiority is inferred from the diagnostic. The secondary endpoint is actual completed auctions with no duplicate players, purse violations or roster overflows. The expected resource use is one CPU process, fewer than 16 MiB of artifacts, and at most 200 commands in a room. Exceeding a bound fails the run.

## Full historical profile

Requires a complete official input set for each admitted event, event-specific legal rules, known-at training records, frozen splits, opponent resources and live browser runs. The campaign floor is 2,000 complete strict historical auctions and at least 100 per ready season. Checkpoint and source restoration must work before launch. No event is currently admitted. The full profile records that dependency failure and exits nonzero.
