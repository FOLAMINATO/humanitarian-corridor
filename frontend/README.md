# Throughway frontend

React/Vite client for the reviewed Humanitarian-Corridor intelligent contract.

## Network

- GenLayer StudioNet, chain 61999
- Contract: `0x0B1BAc9135062876282730bfb3e1fe37B0fBe634`
- Explorer: https://explorer-studio.genlayer.com/address/0x0B1BAc9135062876282730bfb3e1fe37B0fBe634

The UI exposes the full custody sequence, optional border crossing, validator evaluation, pre-verdict abort, settlement preparation, and retryable payout claims. Transactions are considered successful only when the accepted receipt reports successful contract execution.

## Develop and build

```bash
npm install
npm run dev
npm run build
```

Static production output is written to `dist/`.
