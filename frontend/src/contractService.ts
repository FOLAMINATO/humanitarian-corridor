import { createClient, createAccount } from "genlayer-js";
import { studionet } from "genlayer-js/chains";
import { TransactionStatus, CalldataAddress, ExecutionResult } from "genlayer-js/types";
import { hexToBytes } from "viem";
import { CONTRACT_ADDRESS, GENLAYER_NETWORK } from "./chain";

type Hex = `0x${string}`;
const ADDR = CONTRACT_ADDRESS as Hex;
const TIMEOUT_MS = 300_000;

export interface CorridorCard {
  id: number;
  sponsor: string;
  operator: string;
  custodian: string;
  auditor: string;
  beneficiaryAgent: string;
  zone: string;
  zoneHash: string;
  phase: string; // ... | EVALUATED | SETTLEMENT_PENDING | ABORT_PENDING | SETTLED | ABORTED
  verdict: string; // PENDING | DELIVERED | PARTIAL | UNDELIVERED
  arrivedPct: number;
  escrowAmount: string;
  releasedAmount: string;
  operatorPayout: string;
  custodianBonus: string;
  refundAmount: string;
  operatorPaid: boolean;
  custodianPaid: boolean;
  refundPaid: boolean;
  operatorOutstanding: string;
  custodianOutstanding: string;
  refundOutstanding: string;
  totalOutstanding: string;
  abortReason: string;
  legsPosted: number;
  chainHeadHash: string;
  rationale: string;
}

export interface Stats {
  nextCorridorId: number;
  poolBalance: string;
  distributedBalance: string;
  refundedBalance: string;
  deliveredCount: number;
  partialCount: number;
  undeliveredCount: number;
  settlementPendingCount: number;
  abortPendingCount: number;
  settledCount: number;
  abortedCount: number;
}

export interface Leg {
  legSeq: number;
  legKind: string;
  role: string;
  signer: string;
  note: string;
  payloadHash: string;
}

let _read: ReturnType<typeof createClient> | null = null;
function readClient() {
  if (!_read) _read = createClient({ chain: studionet, account: createAccount() });
  return _read;
}
function writeClient(account: Hex) {
  return createClient({ chain: studionet, account });
}

async function send(account: Hex, functionName: string, args: any[], value: bigint = 0n): Promise<string> {
  const client = writeClient(account);
  await client.connect(GENLAYER_NETWORK);
  const hash = await client.writeContract({ address: ADDR, functionName, args, value });
  let timer: ReturnType<typeof setTimeout> | undefined;
  const timeout = new Promise<never>((_, reject) => {
    timer = setTimeout(() => reject(new Error("The corridor desk timed out waiting for consensus")), TIMEOUT_MS);
  });
  try {
    const receipt = await Promise.race([
      client.waitForTransactionReceipt({ hash, status: TransactionStatus.ACCEPTED, interval: 5000, retries: 110 }),
      timeout,
    ]);
    const leaderResult = receipt.consensus_data?.leader_receipt?.[0]?.execution_result;
    if (receipt.txExecutionResultName !== ExecutionResult.FINISHED_WITH_RETURN && leaderResult !== "SUCCESS") {
      throw new Error(`Transaction execution failed: ${receipt.txExecutionResultName || leaderResult || "unknown"}`);
    }
  } finally {
    if (timer) clearTimeout(timer);
  }
  return String(hash);
}

function num(v: unknown): number { if (v === undefined || v === null) return 0; const n = Number(v); return Number.isFinite(n) ? n : 0; }
function str(v: unknown): string { return v === undefined || v === null ? "" : String(v); }
function big(v: unknown): string { try { return BigInt(String(v ?? "0")).toString(); } catch { return "0"; } }

export function weiToGen(wei: string): number {
  try { return Number(BigInt(wei || "0") / 1_000_000_000n) / 1_000_000_000; } catch { return 0; }
}
export function genToWei(gen: number): bigint {
  return BigInt(Math.round(Math.max(0, gen) * 1_000_000)) * 1_000_000_000_000n;
}

function toCard(id: number, r: Record<string, unknown>): CorridorCard {
  return {
    id,
    sponsor: str(r.sponsor),
    operator: str(r.operator),
    custodian: str(r.custodian),
    auditor: str(r.auditor),
    beneficiaryAgent: str(r.beneficiary_agent),
    zone: str(r.zone),
    zoneHash: str(r.zone_hash),
    phase: str(r.phase),
    verdict: str(r.verdict),
    arrivedPct: num(r.arrived_pct),
    escrowAmount: big(r.escrow_amount),
    releasedAmount: big(r.released_amount),
    operatorPayout: big(r.operator_payout),
    custodianBonus: big(r.custodian_bonus),
    refundAmount: big(r.refund_amount),
    operatorPaid: Boolean(r.operator_paid),
    custodianPaid: Boolean(r.custodian_paid),
    refundPaid: Boolean(r.refund_paid),
    operatorOutstanding: big(r.operator_outstanding),
    custodianOutstanding: big(r.custodian_outstanding),
    refundOutstanding: big(r.refund_outstanding),
    totalOutstanding: big(r.total_outstanding),
    abortReason: str(r.abort_reason),
    legsPosted: num(r.legs_posted),
    chainHeadHash: str(r.chain_head_hash),
    rationale: str(r.rationale),
  };
}

// --- Reads ----------------------------------------------------------------

export async function getCorridorCard(id: number): Promise<CorridorCard> {
  const r = (await readClient().readContract({ address: ADDR, functionName: "get_corridor_card", args: [id] })) as Record<string, unknown>;
  return toCard(id, r);
}

export async function corridorStats(): Promise<Stats> {
  const r = (await readClient().readContract({ address: ADDR, functionName: "corridor_stats", args: [] })) as Record<string, unknown>;
  return {
    nextCorridorId: num(r.next_corridor_id),
    poolBalance: big(r.pool_balance),
    distributedBalance: big(r.distributed_balance),
    refundedBalance: big(r.refunded_balance),
    deliveredCount: num(r.delivered_count),
    partialCount: num(r.partial_count),
    undeliveredCount: num(r.undelivered_count),
    settlementPendingCount: num(r.settlement_pending_count),
    abortPendingCount: num(r.abort_pending_count),
    settledCount: num(r.settled_count),
    abortedCount: num(r.aborted_count),
  };
}

export async function getCorridorLegs(id: number): Promise<Leg[]> {
  try {
    const r = (await readClient().readContract({ address: ADDR, functionName: "get_corridor_legs", args: [id] })) as any[];
    return (r || []).map((l) => ({
      legSeq: num(l.leg_seq),
      legKind: str(l.leg_kind),
      role: str(l.role),
      signer: str(l.signer),
      note: str(l.note),
      payloadHash: str(l.payload_hash),
    }));
  } catch {
    return [];
  }
}

export async function listAll(maxRows = 80): Promise<CorridorCard[]> {
  const { nextCorridorId } = await corridorStats();
  if (nextCorridorId === 0) return [];
  const ids: number[] = [];
  for (let i = nextCorridorId - 1; i >= 0 && i >= nextCorridorId - maxRows; i--) ids.push(i);
  const rows = await Promise.all(ids.map(async (id) => { try { return await getCorridorCard(id); } catch { return null; } }));
  return rows.filter((r): r is CorridorCard => r !== null);
}

// --- Writes (full custody lifecycle) -------------------------------------

export interface OpenInput {
  operator: Hex;
  custodian: Hex;
  auditor: Hex;
  beneficiaryAgent: Hex;
  zone: string;
}

export function openCorridor(account: Hex, p: OpenInput, escrowWei: bigint): Promise<string> {
  return send(
    account,
    "open_corridor",
    [
      new CalldataAddress(hexToBytes(p.operator)),
      new CalldataAddress(hexToBytes(p.custodian)),
      new CalldataAddress(hexToBytes(p.auditor)),
      new CalldataAddress(hexToBytes(p.beneficiaryAgent)),
      p.zone.trim(),
    ],
    escrowWei
  );
}
export function postOriginHandover(account: Hex, id: number, note: string, manifest: string): Promise<string> {
  return send(account, "post_origin_handover", [id, note, manifest]);
}
export function postTransitCheckpoint(account: Hex, id: number, note: string, payload: string): Promise<string> {
  return send(account, "post_transit_checkpoint", [id, note, payload]);
}
export function postBorderCrossing(account: Hex, id: number, note: string, payload: string): Promise<string> {
  return send(account, "post_border_crossing", [id, note, payload]);
}
export function postArrivalReceipt(account: Hex, id: number, report: string): Promise<string> {
  return send(account, "post_arrival_receipt", [id, report.trim()]);
}
export function postDistributionLog(account: Hex, id: number, note: string, payload: string): Promise<string> {
  return send(account, "post_distribution_log", [id, note, payload]);
}
export function evaluateArrival(account: Hex, id: number): Promise<string> {
  return send(account, "evaluate_arrival", [id]);
}
export function settleCorridor(account: Hex, id: number): Promise<string> {
  return send(account, "settle", [id]);
}
export function abortCorridor(account: Hex, id: number, reason: string): Promise<string> {
  return send(account, "abort_corridor", [id, reason.trim()]);
}
export function claimPayout(account: Hex, id: number): Promise<string> {
  return send(account, "claim_payout", [id]);
}
