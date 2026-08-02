import { useEffect, useMemo, useState } from "react";
import { ConnectButton } from "@rainbow-me/rainbowkit";
import { useAccount } from "wagmi";
import * as d3 from "d3";
import {
  openCorridor,
  postOriginHandover,
  postTransitCheckpoint,
  postBorderCrossing,
  postArrivalReceipt,
  postDistributionLog,
  evaluateArrival,
  settleCorridor,
  abortCorridor,
  claimPayout,
  getCorridorCard,
  corridorStats,
  getCorridorLegs,
  listAll,
  weiToGen,
  genToWei,
  CorridorCard,
  Leg,
} from "./contractService";
import { CONTRACT_ADDRESS, GENLAYER_EXPLORER_URL } from "./chain";

type Hex = `0x${string}`;
function shortAddr(a: string): string { return a && a.length > 12 ? `${a.slice(0, 6)}…${a.slice(-4)}` : a || "-"; }
async function copyText(t: string) { try { await navigator.clipboard.writeText(t); } catch { /* clipboard blocked */ } }
function gen(wei: string): string { return weiToGen(wei).toLocaleString("en-US", { maximumFractionDigits: 4 }) + " GEN"; }

function Treemap({ rows, w = 360, h = 110 }: { rows: CorridorCard[]; w?: number; h?: number }) {
  const data = useMemo(() => rows.map((r) => ({ id: r.id, value: Math.max(1, r.arrivedPct), verdict: r.verdict })), [rows]);
  const root = useMemo(() => d3.hierarchy({ children: data } as any).sum((d: any) => d.value || 0), [data]);
  const layout = useMemo(() => d3.treemap().size([w, h]).padding(2)(root as any), [root, w, h]);
  const leaves = (layout as any).leaves() as Array<{ x0: number; x1: number; y0: number; y1: number; data: { id: number; verdict: string } }>;
  return (
    <svg width={w} height={h} style={{ background: "var(--panel-2)" }}>
      {leaves.map((l, i) => {
        const v = l.data.verdict;
        const fill = v === "DELIVERED" ? "var(--good)" : v === "PARTIAL" ? "var(--warn)" : v === "UNDELIVERED" ? "var(--bad)" : "var(--accent)";
        return <g key={i}><rect x={l.x0} y={l.y0} width={l.x1 - l.x0} height={l.y1 - l.y0} fill={fill} fillOpacity={0.65} stroke="var(--panel)" /><text x={l.x0 + 4} y={l.y0 + 14} fontFamily="IBM Plex Mono" fontSize={10} fill="var(--ink)">#{l.data.id}</text></g>;
      })}
    </svg>
  );
}

export function App() {
  const { address, isConnected } = useAccount();
  const acct = address as Hex | undefined;
  const [showSubmit, setShowSubmit] = useState(false);
  const [zone, setZone] = useState("");
  const [operator, setOperator] = useState("");
  const [custodian, setCustodian] = useState("");
  const [auditor, setAuditor] = useState("");
  const [beneficiary, setBeneficiary] = useState("");
  const [esc, setEsc] = useState("2");
  const [report, setReport] = useState("");

  const [rows, setRows] = useState<CorridorCard[]>([]);
  const [stats, setStats] = useState({ corridors: 0, delivered: 0, partial: 0, undelivered: 0, pending: 0, pool: "0" });
  const [selId, setSelId] = useState<number | null>(null);
  const [sel, setSel] = useState<CorridorCard | null>(null);
  const [legs, setLegs] = useState<Leg[]>([]);
  const [busy, setBusy] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const [netErr, setNetErr] = useState(false);

  async function refreshAll() {
    if (typeof document !== "undefined" && document.hidden) return;
    try {
      const [s, l] = await Promise.all([corridorStats(), listAll(80)]);
      setStats({ corridors: s.nextCorridorId, delivered: s.deliveredCount, partial: s.partialCount, undelivered: s.undeliveredCount, pending: s.settlementPendingCount + s.abortPendingCount, pool: s.poolBalance });
      setRows(l);
      if (selId != null) { try { setSel(await getCorridorCard(selId)); setLegs(await getCorridorLegs(selId)); } catch { /* keep */ } }
      setNetErr(false);
    } catch { setNetErr(true); }
  }
  useEffect(() => { refreshAll(); const t = setInterval(refreshAll, 12000); const onVis = () => { if (!document.hidden) refreshAll(); }; document.addEventListener("visibilitychange", onVis); return () => { clearInterval(t); document.removeEventListener("visibilitychange", onVis); }; }, []);
  async function pick(id: number) { setSelId(id); try { setSel(await getCorridorCard(id)); setLegs(await getCorridorLegs(id)); } catch { setSel(null); setLegs([]); } }
  async function run<T>(label: string, fn: () => Promise<T>): Promise<T | undefined> { setBusy(label); setNote(""); try { return await fn(); } catch (e) { setNote(String((e as Error).message || e).slice(0, 220)); return undefined; } finally { setBusy(null); refreshAll(); } }

  function fillSelf() { if (!acct) return; setOperator(acct); setCustodian(acct); setAuditor(acct); setBeneficiary(acct); }

  async function onOpen() {
    if (!acct) return;
    if (zone.trim().length < 2) return setNote("Zone is required.");
    for (const [lbl, v] of [["operator", operator], ["custodian", custodian], ["auditor", auditor], ["beneficiary agent", beneficiary]] as const) {
      if (!/^0x[a-fA-F0-9]{40}$/.test(v.trim())) return setNote(`${lbl} must be a 0x address.`);
    }
    const wei = genToWei(Number(esc) || 2);
    const id = await run("opening corridor", () =>
      openCorridor(acct, { operator: operator.trim() as Hex, custodian: custodian.trim() as Hex, auditor: auditor.trim() as Hex, beneficiaryAgent: beneficiary.trim() as Hex, zone }, wei)
        .then(async () => (await corridorStats()).nextCorridorId - 1)
    );
    if (id != null && id >= 0) { setSelId(id); setZone(""); setShowSubmit(false); }
  }
  async function onHandover() { if (!acct || selId == null) return; await run("posting origin handover", () => postOriginHandover(acct, selId, "Origin handover: aid parcels and medical kits loaded and sealed", "manifest: parcels + kits, seal verified")); }
  async function onTransit() { if (!acct || selId == null) return; await run("posting transit checkpoint", () => postTransitCheckpoint(acct, selId, "Transit checkpoint cleared, seals intact", "gps trace + depot scan log")); }
  async function onBorder() { if (!acct || selId == null) return; await run("posting border crossing", () => postBorderCrossing(acct, selId, "Border crossing cleared, customs seal verified", "customs scan + seal verification")); }
  async function onArrival() { if (!acct || selId == null) return; if (report.trim().length < 30) return setNote("Arrival report ≥30 chars."); await run("posting arrival receipt", () => postArrivalReceipt(acct, selId, report)); setReport(""); }
  async function onDistribution() { if (!acct || selId == null) return; await run("posting distribution log", () => postDistributionLog(acct, selId, "Distribution to verified beneficiary households logged", "beneficiary roster hash + photos")); }
  async function onEvaluate() { if (!acct || selId == null) return; await run("auditing arrival", () => evaluateArrival(acct, selId)); }
  async function onSettle() { if (!acct || selId == null) return; await run("settling escrow", () => settleCorridor(acct, selId)); }
  async function onAbort() {
    if (!acct || selId == null) return;
    const reason = window.prompt("Why is this corridor being aborted before a delivery verdict?")?.trim();
    if (!reason) return;
    await run("preparing abort refund", () => abortCorridor(acct, selId, reason));
  }
  async function onClaim() { if (!acct || selId == null) return; await run("claiming corridor payout", () => claimPayout(acct, selId)); }

  const ph = sel?.phase || "";
  const verdict = sel?.verdict || "PENDING";
  const hasDistribution = legs.some((l) => l.legKind === "DISTRIBUTION_LOG");
  const wallet = acct?.toLowerCase() || "";
  const canAbort = !!sel && wallet === sel.sponsor.toLowerCase() && ["OPENED", "DISPATCHED", "IN_TRANSIT", "ARRIVED"].includes(ph);
  const canClaim = !!sel && (
    (wallet === sel.operator.toLowerCase() && BigInt(sel.operatorOutstanding || "0") > 0n) ||
    (wallet === sel.custodian.toLowerCase() && BigInt(sel.custodianOutstanding || "0") > 0n) ||
    (wallet === sel.sponsor.toLowerCase() && BigInt(sel.refundOutstanding || "0") > 0n)
  );

  return (
    <div className="app-root">
      <header className="ds-hero">
        <div className="part-num"><span className="quill-wm">Throughway</span><span className="dim"> · humanitarian-corridor v1.0</span></div>
        <h1 className="ds-title">Aid throughput, audited.</h1>
        <table className="spec-tbl">
          <tbody>
            <tr><td>part</td><td><code>throughway / humanitarian-corridor</code></td></tr>
            <tr><td>verdict states</td><td><code>DELIVERED · PARTIAL · UNDELIVERED</code></td></tr>
            <tr><td>measure unit</td><td><code>arrived_pct (u32)</code></td></tr>
            <tr><td>network</td><td><code style={{ color: "var(--accent)" }}>studionet</code> | status: <code style={{ color: netErr ? "var(--warn)" : "var(--good)" }}>{netErr ? "RECONNECTING…" : "LIVE"}</code></td></tr>
          </tbody>
        </table>
        <p className="prov">Source: the on-chain custody ledger (operator handovers, custodian receipts, distribution logs) and the arrival report — audited by a GenLayer validator panel via <code>gl.nondet</code> (arrived_pct, consensus within ±12 points).</p>
        <ConnectButton showBalance={false} chainStatus="none" accountStatus="address" />
      </header>

      <section className="spec-grid">
        <h2 className="sect">OVERVIEW</h2>
        <div className="kv-grid">
          <div className="kv"><span>corridors opened</span><strong>{stats.corridors}</strong></div>
          <div className="kv"><span>delivered</span><strong>{stats.delivered}</strong></div>
          <div className="kv"><span>partial</span><strong>{stats.partial}</strong></div>
          <div className="kv"><span>undelivered</span><strong>{stats.undelivered}</strong></div>
          <div className="kv"><span>payout pending</span><strong>{stats.pending}</strong></div>
          <div className="kv"><span>escrow pool</span><strong>{gen(stats.pool)}</strong></div>
        </div>
      </section>

      <section className="spec-grid">
        <h2 className="sect">ALLOCATION (treemap of arrived_pct per corridor)</h2>
        <Treemap rows={rows} />
      </section>

      <section className="spec-grid">
        <h2 className="sect">REGISTRY</h2>
        <button className="btn-q" onClick={() => setShowSubmit(!showSubmit)}>{showSubmit ? "close" : "+ Open corridor"}</button>
        {showSubmit && (
          <div className="post-form">
            <label>zone</label><input value={zone} onChange={(e) => setZone(e.target.value)} className="ipt-q" placeholder="North zone - winter aid corridor" />
            <label>operator / custodian / auditor / beneficiary agent (0x) <button type="button" className="copybtn" onClick={fillSelf}><code style={{ color: "var(--accent)" }}>use my wallet for all roles</code></button></label>
            <input value={operator} onChange={(e) => setOperator(e.target.value)} className="ipt-q" placeholder="operator 0x…" />
            <input value={custodian} onChange={(e) => setCustodian(e.target.value)} className="ipt-q" placeholder="custodian 0x…" />
            <input value={auditor} onChange={(e) => setAuditor(e.target.value)} className="ipt-q" placeholder="auditor 0x…" />
            <input value={beneficiary} onChange={(e) => setBeneficiary(e.target.value)} className="ipt-q" placeholder="beneficiary agent 0x…" />
            <label>escrow (GEN)</label><input value={esc} onChange={(e) => setEsc(e.target.value)} className="ipt-q" />
            <button className="btn-q" disabled={!isConnected || !!busy} onClick={onOpen}>Open &amp; escrow</button>
          </div>
        )}
        <table className="spec-tbl listing">
          <thead><tr><th>id</th><th>zone</th><th>operator</th><th>arrived %</th><th>escrow</th><th>verdict</th><th>phase</th></tr></thead>
          <tbody>
            {rows.length === 0 ? <tr><td colSpan={7} className="empty-tr">No corridors.</td></tr> : rows.map((r) => {
              const rv = (r.verdict || "PENDING").toUpperCase();
              return (
                <tr key={r.id} className={selId === r.id ? "sel" : ""} onClick={() => pick(r.id)} tabIndex={0} role="button" aria-label={`Corridor ${r.id}, ${r.zone || "zone"}, ${rv}`} onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pick(r.id); } }}>
                  <td><code>#{String(r.id).padStart(3, "0")}</code></td>
                  <td>{r.zone}</td>
                  <td><code>{shortAddr(r.operator)}</code></td>
                  <td><code>{r.arrivedPct}%</code></td>
                  <td><code>{gen(r.escrowAmount)}</code></td>
                  <td><span className={`tag-q v-${rv === "PENDING" ? "pending" : rv}`}>{rv}</span></td>
                  <td><code>{r.phase.toLowerCase()}</code></td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </section>

      {sel && selId != null && (
        <section className="spec-grid">
          <h2 className="sect">ASSESSMENT · #{String(selId).padStart(3, "0")} <span className={`tag-q v-${verdict === "PENDING" ? "pending" : verdict}`}>{verdict}</span> <span className="dim">{ph.toLowerCase()}</span></h2>
          <table className="spec-tbl">
            <tbody>
              <tr><td>zone</td><td><code>{sel.zone}</code></td></tr>
              <tr><td>operator</td><td><code>{shortAddr(sel.operator)}</code></td></tr>
              <tr><td>custodian</td><td><code>{shortAddr(sel.custodian)}</code></td></tr>
              <tr><td>auditor</td><td><code>{shortAddr(sel.auditor)}</code></td></tr>
              <tr><td>arrived_pct</td><td><code>{sel.arrivedPct}%</code></td></tr>
              <tr><td>escrow</td><td><code>{gen(sel.escrowAmount)}</code></td></tr>
              <tr><td>operator payout</td><td><code>{gen(sel.operatorPayout)}</code></td></tr>
              <tr><td>custodian bonus</td><td><code>{gen(sel.custodianBonus)}</code></td></tr>
              <tr><td>refund</td><td><code>{gen(sel.refundAmount)}</code></td></tr>
              <tr><td>outstanding</td><td><code>{gen(sel.totalOutstanding)}</code></td></tr>
            </tbody>
          </table>

          {legs.length > 0 && (
            <div className="legs-wrap">
              <span className="legs-h">custody ledger ({legs.length} legs · chain {sel.chainHeadHash.slice(0, 12)}…)</span>
              {legs.map((l) => (
                <div className="leg-row" key={l.legSeq}><span className="leg-kind">{l.legKind}</span><span className="leg-role">{l.role}</span><span className="leg-note">{l.note}</span></div>
              ))}
            </div>
          )}
          {sel.rationale && <div className="evidence rat"><span className="ev-h">auditor rationale</span>{sel.rationale}</div>}

          {ph === "OPENED" && <button className="btn-q" disabled={!isConnected || !!busy} onClick={onHandover}>Post origin handover →</button>}
          {ph === "DISPATCHED" && <button className="btn-q" disabled={!isConnected || !!busy} onClick={onTransit}>Post transit checkpoint →</button>}
          {(ph === "DISPATCHED" || ph === "IN_TRANSIT") && <button className="btn-q" disabled={!isConnected || !!busy} onClick={onBorder}>Post optional border crossing →</button>}
          {ph === "IN_TRANSIT" && (<><label>arrival report (custodian)</label><textarea value={report} onChange={(e) => setReport(e.target.value)} className="ipt-q" placeholder="Quantities received vs dispatched, damage, seal verification, beneficiary zone." /><button className="btn-q" disabled={!isConnected || !!busy} onClick={onArrival}>Post arrival receipt →</button></>)}
          {ph === "ARRIVED" && !hasDistribution && <button className="btn-q" disabled={!isConnected || !!busy} onClick={onDistribution}>Post distribution log →</button>}
          {ph === "ARRIVED" && hasDistribution && <button className="btn-q" disabled={!isConnected || !!busy} onClick={onEvaluate}>Audit &amp; evaluate arrival →</button>}
          {ph === "EVALUATED" && <button className="btn-q" disabled={!isConnected || !!busy} onClick={onSettle}>Settle escrow →</button>}
          {canAbort && <button className="btn-q" disabled={!isConnected || !!busy} onClick={onAbort}>Abort before verdict &amp; refund →</button>}
          {(ph === "SETTLEMENT_PENDING" || ph === "ABORT_PENDING") && canClaim && <button className="btn-q" disabled={!isConnected || !!busy} onClick={onClaim}>Claim my payout →</button>}
          {(ph === "SETTLEMENT_PENDING" || ph === "ABORT_PENDING") && <p className="dim">// payout pending — final state is recorded only after all transfers succeed.</p>}
          {ph === "SETTLED" && <p className="dim">// settled — operator {gen(sel.operatorPayout)}, custodian {gen(sel.custodianBonus)}, refund {gen(sel.refundAmount)}.</p>}
          {ph === "ABORTED" && <p className="dim">// aborted.</p>}
        </section>
      )}

      <footer className="foot-q"><p>Throughway. Contract <button type="button" className="copybtn" aria-label="Copy contract address" onClick={() => copyText(CONTRACT_ADDRESS)}><code>{shortAddr(CONTRACT_ADDRESS)}</code> ⧉</button> · <a className="exlink" href={`${GENLAYER_EXPLORER_URL}/address/${CONTRACT_ADDRESS}`} target="_blank" rel="noreferrer">explorer</a> · on GenLayer StudioNet.</p></footer>
      {(busy || note) && <div className="toast">{busy ? `${busy}…` : note}</div>}
    </div>
  );
}
