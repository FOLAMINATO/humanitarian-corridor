import { defineChain } from "viem";

// GenLayer StudioNet.
export const GENLAYER_CHAIN_ID = 61999;
export const GENLAYER_RPC_URL = "https://studio.genlayer.com/api";
export const GENLAYER_EXPLORER_URL = "https://explorer-studio.genlayer.com";

export const CONTRACT_ADDRESS = "0x0B1BAc9135062876282730bfb3e1fe37B0fBe634" as const;

// genlayer-js network alias used by client.connect(...).
export const GENLAYER_NETWORK = "studionet" as const;

export const genLayerStudionet = defineChain({
  id: GENLAYER_CHAIN_ID,
  name: "GenLayer StudioNet",
  nativeCurrency: { name: "GEN", symbol: "GEN", decimals: 18 },
  rpcUrls: {
    default: { http: [GENLAYER_RPC_URL] },
    public: { http: [GENLAYER_RPC_URL] },
  },
  blockExplorers: {
    default: { name: "GenLayer Explorer", url: GENLAYER_EXPLORER_URL },
  },
  testnet: true,
});
