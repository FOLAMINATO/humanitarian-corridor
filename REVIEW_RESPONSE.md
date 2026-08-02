# Humanitarian-Corridor review response

Reviewer request (August 1, 2026):

> Prevent sponsors from aborting after a delivery verdict and make settlement or abort state changes contingent on successful transfers. Add focused tests showing that a consensus result cannot be bypassed and that failed payouts do not leave the corridor finalized or its accounting reduced.

## Verdict non-bypass

- `abort_corridor` is sponsor-only.
- Abort is restricted to `OPENED`, `DISPATCHED`, `IN_TRANSIT`, and `ARRIVED`.
- `EVALUATED`, `SETTLEMENT_PENDING`, `SETTLED`, `ABORT_PENDING`, and `ABORTED` all reject abort.
- `settle` still requires `EVALUATED`, so neither settlement nor abort can skip validator evaluation and then choose a more favorable allocation.
- The StudioNet test submitted an abort after a `DELIVERED` consensus verdict, observed an execution failure, and verified that the phase remained `EVALUATED` before settlement.

## Transfer-contingent final states

- `settle` calculates the operator, custodian, and sponsor allocations but only enters `SETTLEMENT_PENDING`.
- `abort_corridor` prepares a full sponsor refund but only enters `ABORT_PENDING`.
- `claim_payout` queues the transfer before updating any paid flag, corridor phase, pool balance, distributed balance, refunded balance, or released amount.
- A transfer exception reverts the claim and leaves the exact amount outstanding for retry.
- `SETTLED` or `ABORTED` is recorded only after every non-zero allocation is successfully claimed.
- Partial successful claims remain visible and do not finalize the corridor prematurely.

## Focused tests

`tests/direct/test_humanitarian_corridor.py` has six tests:

1. Open validation, indexes, roles, stats, and all initial views.
2. Role gates, required leg order, optional border crossing, hashes, and corrected waybill transitions.
3. Verdict non-bypass plus simulated settlement-transfer failure, unchanged pending state/accounting, retry, partial claim, and final claim.
4. Simulated abort-refund failure, unchanged pending state/accounting, retry, and final abort.
5. Partial settlement with one wallet holding all payout roles.
6. Validator rejection of a materially different delivery verdict.

All 24 methods in the deployed public schema are referenced by the direct test suite.

## Verification record

- Pinned GenVM runner dependency: present.
- GenVM linter: pass; 24 methods (14 view, 10 write).
- Direct tests: 6/6 passed.
- Frontend TypeScript/Vite production build: passed.
- Production dependency audit: 0 high and 0 critical findings.
- Final-contract StudioNet integration: all 10 write methods and all 14 view methods passed on-chain; complete custody/AI/settlement and abort/refund paths passed; expected post-verdict abort failure preserved state.
- Final deployment: `SUCCESS`, `MAJORITY_AGREE`, 5/5 validator votes.
- Final tested state: one `SETTLED` delivery, one `ABORTED` refund, zero pending corridors, and zero pool balance. See `ONCHAIN_TEST_EVIDENCE.md` for all transaction hashes.

## Final deployment

- Contract: `0x0B1BAc9135062876282730bfb3e1fe37B0fBe634`
- Transaction: `0x63db6a15104dc489de40cc0b788abec0a4280aaddb537118f07c5badcabc64b4`
- Explorer: https://explorer-studio.genlayer.com/address/0x0B1BAc9135062876282730bfb3e1fe37B0fBe634
- Deployer: `0x7FccD0A212423Ed69a0CF02eB5EDeceAf1f39Ec8`
