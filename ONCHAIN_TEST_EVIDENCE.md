# Final-contract on-chain test evidence

Network: GenLayer StudioNet (chain 61999)

Contract: `0x0B1BAc9135062876282730bfb3e1fe37B0fBe634`

Explorer: https://explorer-studio.genlayer.com/address/0x0B1BAc9135062876282730bfb3e1fe37B0fBe634

Deployer wallet: `0x7FccD0A212423Ed69a0CF02eB5EDeceAf1f39Ec8`

On-chain test wallet, created only for this application: `0x21aadc518FC6C44cF8D7213C0FAfeD002dCeD5CE`

## Write transactions

Every one of the 10 public write methods was exercised on the final deployed contract. Each expected-success transaction was accepted with a successful execution result.

| Operation | Transaction |
| --- | --- |
| `open_corridor` (delivered flow) | `0x6954fd511f6690cbcecbdca11a0508ad6e56460b9ede50629a0106fb56405bee` |
| `post_origin_handover` | `0xb0dfb063dfcb3924aa48e8753a88e95d5d11b5f076cc46b53f7bfb0eb65592a4` |
| `post_transit_checkpoint` | `0xf599942217d5af9042bd06d2b494c33218a8c7e58b8cc8db51e6536a3ce840fc` |
| `post_border_crossing` | `0xa7fece1c4b7d38adf99c0be58266b585c0e161b84fad9c26461f4366162de403` |
| `post_arrival_receipt` | `0x893e1c36f841cf4bcb5bc826389c0dabc46e980beaf2da25d3ab026b6a79e2fd` |
| `post_distribution_log` | `0xbab9ca617c5e573ff90e788aa213dacb065f774774339c45e2bce56cc9198366` |
| `evaluate_arrival` | `0x04aefa589af6802e14de4e9fc175ea343800248b4efae9d405c2e512a381d815` |
| `abort_corridor` after verdict (expected execution failure) | `0x33f5d15527ecd627dd25eb3bbf1ec6ad7c08f8433cac928a3c248cb5c62aad2f` |
| `settle` | `0xb52291bc05e2a01924410fb647a081249bb7407b41c00037af602a1d2d1e01e7` |
| `claim_payout` (settlement) | `0x083d20a2af2484b36ffc073ae4bf90164e8b6de196d5b172fbc8d2bfcd2dc1ee` |
| `open_corridor` (abort flow) | `0x2687fe048d8412fc8ad1b192aeabdbf758775af385a9604ef8e47f4c2b1028db` |
| `abort_corridor` before verdict | `0xf7fa8ebd2d5420db756e710c09c05df3d8b977d86bc641eae522e4d7c9940c35` |
| `claim_payout` (refund) | `0xa57028b43a29a8fd8f2fd95bf1e7d4c85047d315902f92e91c8a12527b75fc4c` |

## View verification

All 14 public views were read on-chain and asserted: `get_corridor`, `get_corridor_card`, `get_settlement`, `get_corridor_legs`, `get_role`, `list_corridors_by_sponsor`, `list_corridors_by_operator`, `get_waybill`, `corridor_stats`, `get_phase_distribution`, `get_verdict_distribution`, `list_role_names`, `list_leg_kinds`, and `list_required_leg_sequence`.

Final asserted state:

- corridor `0`: `SETTLED`, `DELIVERED`, six custody/audit legs, zero outstanding payout;
- corridor `1`: `ABORTED`, full sponsor refund claimed;
- `settled_count = 1`, `aborted_count = 1`;
- `settlement_pending_count = 0`, `abort_pending_count = 0`;
- `distributed_balance = 10000`, `refunded_balance = 10000`;
- `pool_balance = 0`.
