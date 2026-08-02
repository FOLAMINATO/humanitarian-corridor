# Humanitarian-Corridor / Throughway

- **App**: https://KuroVerse88.github.io/humanitarian-corridor/

Humanitarian-Corridor is a GenLayer custody and escrow contract for aid shipments. A sponsor funds a corridor, assigned roles append an ordered and hash-chained waybill, and GenLayer validators agree on the arrival percentage before settlement can begin.

## Review fixes

The fund lifecycle now has two explicit safety guarantees:

1. **A delivery verdict cannot be bypassed.** `abort_corridor` is sponsor-only and is accepted only before evaluation (`OPENED`, `DISPATCHED`, `IN_TRANSIT`, or `ARRIVED`). Once validator consensus records any delivery verdict, abort is permanently unavailable and the corridor must follow that verdict's settlement allocation.
2. **Failed transfers cannot finalize or reduce accounting.** `settle` only calculates the verdict allocation and enters `SETTLEMENT_PENDING`. A pre-verdict abort enters `ABORT_PENDING`. Entitled parties then use `claim_payout`; the transfer is queued before paid flags, phase, pool, distributed, or refunded accounting changes. A failed transfer therefore leaves the claim and all accounting retryable.

The corridor reaches `SETTLED` or `ABORTED` only after every non-zero payout succeeds. Same-wallet roles can collect all their allocations atomically in one claim.

Additional fixes include GenVM address-calldata normalization, stable hex addresses in views, corrected waybill phase transitions, exact execution-result validation in the frontend, and UI actions for border crossings, pre-verdict aborts, and pending payout claims.

## Custody flow

```text
OPENED
  → ORIGIN_HANDOVER
DISPATCHED
  → TRANSIT_CHECKPOINT (+ optional BORDER_CROSSING)
IN_TRANSIT
  → ARRIVAL_RECEIPT
ARRIVED
  → DISTRIBUTION_LOG
  → validator evaluate_arrival
EVALUATED
  → settle
SETTLEMENT_PENDING
  → successful claim(s)
SETTLED
```

Before evaluation, the sponsor may instead choose `abort_corridor → ABORT_PENDING → successful refund claim → ABORTED`.

| Verdict | Operator | Custodian | Sponsor refund |
| --- | ---: | ---: | ---: |
| DELIVERED | 90% | 10% | 0% |
| PARTIAL | arrived percentage | 10% of the remainder | remaining balance |
| UNDELIVERED | 0% | 0% | 100% |

## Final contract

- Network: GenLayer StudioNet (chain 61999)
- Address: `0x0B1BAc9135062876282730bfb3e1fe37B0fBe634`
- Deployment transaction: `0x63db6a15104dc489de40cc0b788abec0a4280aaddb537118f07c5badcabc64b4`
- Explorer: https://explorer-studio.genlayer.com/address/0x0B1BAc9135062876282730bfb3e1fe37B0fBe634
- Deployer wallet: `0x7FccD0A212423Ed69a0CF02eB5EDeceAf1f39Ec8`

The deployment was accepted with five agreeing validator votes. The final address was then exercised on-chain with one complete delivered settlement and one pre-verdict abort/refund. Its verified current state is two corridors, one `SETTLED`, one `ABORTED`, zero pending corridors, and zero pool balance.

## Public API

The deployed schema has 24 public methods: 10 writes and 14 views.

Writes: `open_corridor`, `post_origin_handover`, `post_transit_checkpoint`, `post_border_crossing`, `post_arrival_receipt`, `post_distribution_log`, `evaluate_arrival`, `settle`, `abort_corridor`, and `claim_payout`.

Views: `get_corridor`, `get_corridor_card`, `get_settlement`, `get_corridor_legs`, `get_role`, `list_corridors_by_sponsor`, `list_corridors_by_operator`, `get_waybill`, `corridor_stats`, `get_phase_distribution`, `get_verdict_distribution`, `list_role_names`, `list_leg_kinds`, and `list_required_leg_sequence`.

## Verification

Focused tests are in `tests/direct/test_humanitarian_corridor.py`. They cover all 24 public methods, role and order enforcement, waybill hashing/transitions, validator disagreement, verdict non-bypass, transfer-failure retries for settlement and abort, partial allocations, same-wallet claims, and aggregate accounting.

```bash
genvm-lint check backend/humanitarian-corridor.py --json
pytest tests/direct -q
cd frontend
npm install
npm run build
```

`tests/integration/studionet-smoke.mjs` passed a live StudioNet flow against the final contract address:

- complete custody chain including border crossing;
- validator arrival verdict;
- expected failed abort after the verdict, with `EVALUATED` preserved;
- `settle → SETTLEMENT_PENDING → claim_payout → SETTLED`;
- `abort_corridor → ABORT_PENDING → claim_payout → ABORTED` on a separate pre-verdict corridor;
- final pool and pending counters returned to zero.
- all 10 write methods executed on-chain and all 14 view methods returned and passed assertions.

See `ONCHAIN_TEST_EVIDENCE.md` for transaction hashes and final state, and `REVIEW_RESPONSE.md` for the exact reviewer-request mapping.

## Frontend

```bash
cd frontend
npm install
npm run dev
```

The local Vite app is configured for StudioNet and the final contract above. Original demo: https://kuroverse88.github.io/humanitarian-corridor/

## Trust boundary

The contract makes the custody sequence tamper-evident and subjects the recorded waybill and arrival report to validator consensus. The underlying evidence is still supplied by the assigned shipment roles; deployments that require stronger real-world proof should add validator-retrievable carrier, customs, or signed device sources.
