# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }

import json
import hashlib
from dataclasses import dataclass
from enum import IntEnum
from genlayer import *


class Role(IntEnum):
    SPONSOR = 1
    OPERATOR = 2
    CUSTODIAN = 3
    AUDITOR = 4
    BENEFICIARY_AGENT = 5


ROLE_NAMES = {
    int(Role.SPONSOR): "SPONSOR",
    int(Role.OPERATOR): "OPERATOR",
    int(Role.CUSTODIAN): "CUSTODIAN",
    int(Role.AUDITOR): "AUDITOR",
    int(Role.BENEFICIARY_AGENT): "BENEFICIARY_AGENT",
}


class LegKind(IntEnum):
    ORIGIN_HANDOVER = 1
    TRANSIT_CHECKPOINT = 2
    BORDER_CROSSING = 3
    ARRIVAL_RECEIPT = 4
    DISTRIBUTION_LOG = 5
    AUDIT_SIGNOFF = 6


LEG_KIND_NAMES = {
    int(LegKind.ORIGIN_HANDOVER): "ORIGIN_HANDOVER",
    int(LegKind.TRANSIT_CHECKPOINT): "TRANSIT_CHECKPOINT",
    int(LegKind.BORDER_CROSSING): "BORDER_CROSSING",
    int(LegKind.ARRIVAL_RECEIPT): "ARRIVAL_RECEIPT",
    int(LegKind.DISTRIBUTION_LOG): "DISTRIBUTION_LOG",
    int(LegKind.AUDIT_SIGNOFF): "AUDIT_SIGNOFF",
}


LEG_KIND_REQUIRED_ROLE = {
    int(LegKind.ORIGIN_HANDOVER): int(Role.OPERATOR),
    int(LegKind.TRANSIT_CHECKPOINT): int(Role.OPERATOR),
    int(LegKind.BORDER_CROSSING): int(Role.CUSTODIAN),
    int(LegKind.ARRIVAL_RECEIPT): int(Role.CUSTODIAN),
    int(LegKind.DISTRIBUTION_LOG): int(Role.BENEFICIARY_AGENT),
    int(LegKind.AUDIT_SIGNOFF): int(Role.AUDITOR),
}


class CorridorPhase(IntEnum):
    OPENED = 0
    DISPATCHED = 1
    IN_TRANSIT = 2
    ARRIVED = 3
    EVALUATED = 4
    SETTLED = 5
    ABORTED = 6
    SETTLEMENT_PENDING = 7
    ABORT_PENDING = 8


PHASE_NAMES = {
    int(CorridorPhase.OPENED): "OPENED",
    int(CorridorPhase.DISPATCHED): "DISPATCHED",
    int(CorridorPhase.IN_TRANSIT): "IN_TRANSIT",
    int(CorridorPhase.ARRIVED): "ARRIVED",
    int(CorridorPhase.EVALUATED): "EVALUATED",
    int(CorridorPhase.SETTLED): "SETTLED",
    int(CorridorPhase.ABORTED): "ABORTED",
    int(CorridorPhase.SETTLEMENT_PENDING): "SETTLEMENT_PENDING",
    int(CorridorPhase.ABORT_PENDING): "ABORT_PENDING",
}


class Verdict(IntEnum):
    PENDING = 0
    DELIVERED = 1
    PARTIAL = 2
    UNDELIVERED = 3


VERDICT_NAMES = {
    int(Verdict.PENDING): "PENDING",
    int(Verdict.DELIVERED): "DELIVERED",
    int(Verdict.PARTIAL): "PARTIAL",
    int(Verdict.UNDELIVERED): "UNDELIVERED",
}


E_EMPTY_ZONE = 14001
E_BAD_OPERATOR = 14002
E_BAD_CUSTODIAN = 14003
E_BAD_AUDITOR = 14004
E_NO_ESCROW = 14005
E_UNKNOWN_CORRIDOR = 14006
E_WRONG_PHASE = 14007
E_BAD_ROLE = 14008
E_NOT_AUTHORISED_ROLE = 14009
E_LEG_OUT_OF_ORDER = 14010
E_BAD_REPORT = 14011
E_BAD_LIMIT = 14012
E_NO_LEGS = 14013
E_AUDIT_NOT_DONE = 14014
E_ALREADY_SETTLED = 14015
E_NEGATIVE_VALUE = 14016
E_ROLE_ALREADY_ASSIGNED = 14017
E_BAD_OFFSET = 14018
E_PAYOUT_ALREADY_CLAIMED = 14019
E_NO_PAYOUT = 14020
E_BAD_ABORT = 14021

E_LLM_NOT_DICT = 14101
E_LLM_BAD_PCT = 14102
E_LLM_DISAGREE = 14103


# --- fault wire-format (humanitarian-corridor only) ---------------------------
# sigil + code + optional "{key=value ...}" context.
#   LANE_RULE  -> deterministic corridor / role / leg-order rule (match verbatim)
#   LANE_MODEL -> the LLM corridor auditor returned unusable output
_LANE_RULE = "corr$rule:"
_LANE_MODEL = "corr$model:"


DELIVERED_FLOOR_PCT = 85
PARTIAL_FLOOR_PCT = 30
ARRIVED_PCT_TOL = 12
ZONE_MAX_LEN = 160
REPORT_MIN_LEN = 30
REPORT_MAX_LEN = 6000
LEG_NOTE_MAX_LEN = 240


_LEG_SEQUENCE_REQUIRED = (
    int(LegKind.ORIGIN_HANDOVER),
    int(LegKind.TRANSIT_CHECKPOINT),
    int(LegKind.ARRIVAL_RECEIPT),
    int(LegKind.DISTRIBUTION_LOG),
    int(LegKind.AUDIT_SIGNOFF),
)


def _meta(pairs: dict) -> str:
    if not pairs:
        return ""
    return "{" + " ".join(f"{k}={pairs[k]}" for k in sorted(pairs)) + "}"


def _halt_rule(code: int, **extra) -> None:
    raise gl.vm.UserError(f"{_LANE_RULE}{code}{_meta(extra)}")


def _halt_model(code: int, **extra) -> None:
    raise gl.vm.UserError(f"{_LANE_MODEL}{code}{_meta(extra)}")


def _auditors_align_on_fault(leaders_res, rerun) -> bool:
    head = leaders_res.message if hasattr(leaders_res, "message") else ""
    try:
        rerun()
        return False
    except gl.vm.UserError as e:
        mine = e.message if hasattr(e, "message") else str(e)
        if head.startswith(_LANE_RULE) and mine.startswith(_LANE_RULE):
            return mine == head
        if head.startswith(_LANE_MODEL) and mine.startswith(_LANE_MODEL):
            return True
        return False


def _whole(value, default=None):
    # float-free integer parse (GenVM linter forbids bare float)
    raw = str(value).strip().replace(",", "").replace("%", "")
    neg = raw.startswith("-")
    if raw[:1] in "+-":
        raw = raw[1:]
    head = raw.split(".")[0]
    if not head.isdigit():
        return default
    return -int(head) if neg else int(head)


def _within(n, lo, hi):
    return max(lo, min(hi, n))


def _truncate(value, n: int) -> str:
    s = value if isinstance(value, str) else str(value)
    return s[:n]


def _addr(value) -> Address:
    if isinstance(value, Address):
        return value
    if isinstance(value, (bytes, bytearray)):
        return Address(bytes(value))
    if hasattr(value, "as_bytes"):
        return Address(value.as_bytes)
    return Address(value)


def _imprint(text: str, n: int = 24) -> str:
    try:
        return hashlib.sha256(("corr$" + text).encode("utf-8", "ignore")).hexdigest()[:n]
    except Exception:
        return "0" * n


def _principal(addr) -> str:
    # Stable hex rendering for wallet comparisons in clients.
    try:
        return "0x" + bytes(addr.as_bytes).hex().upper()
    except Exception:
        try:
            return "0x" + bytes(addr).hex().upper()
        except Exception:
            return "0x"


def _same_addr(a, b) -> bool:
    return a == b


def _blank_addr(a) -> bool:
    try:
        raw = bytes(a.as_bytes)
    except Exception:
        try:
            raw = bytes(a)
        except Exception:
            return True
    return all(byte == 0 for byte in raw)


def _delivery_verdict(pct: int) -> Verdict:
    if pct >= DELIVERED_FLOOR_PCT:
        return Verdict.DELIVERED
    if pct >= PARTIAL_FLOOR_PCT:
        return Verdict.PARTIAL
    return Verdict.UNDELIVERED


@allow_storage
@dataclass
class RoleAssignment:
    role: u8
    actor: Address
    assigned_seq: u64


@allow_storage
@dataclass
class CorridorLeg:
    leg_seq: u64
    corridor_id: u32
    leg_kind: u8
    role: u8
    signer: Address
    note: str
    payload_hash: str
    chained_hash: str
    posted_at_seq: u64


@allow_storage
@dataclass
class Corridor:
    corridor_id: u32
    sponsor: Address
    operator: Address
    custodian: Address
    auditor: Address
    beneficiary_agent: Address
    zone: str
    zone_hash: str
    arrival_report: str
    arrival_report_hash: str
    escrow_amount: u256
    released_amount: u256
    operator_payout: u256
    custodian_bonus: u256
    refund_amount: u256
    phase: u8
    verdict: u8
    arrived_pct: u32
    rationale: str
    legs_posted: u32
    chain_head_hash: str
    opened_seq: u64
    dispatched_seq: u64
    in_transit_seq: u64
    arrived_seq: u64
    evaluated_seq: u64
    settled_seq: u64
    aborted_seq: u64
    payout_started_seq: u64
    operator_paid_seq: u64
    custodian_paid_seq: u64
    refund_paid_seq: u64
    operator_paid: bool
    custodian_paid: bool
    refund_paid: bool
    abort_reason: str


@allow_storage
@dataclass
class WaybillEntry:
    seq: u64
    corridor_id: u32
    phase_from: u8
    phase_to: u8
    actor: Address
    note: str


@gl.evm.contract_interface
class _AidWallet:
    class View:
        pass

    class Write:
        pass


class HumanitarianCorridor(gl.Contract):
    corridors: TreeMap[u32, Corridor]
    role_assignments: TreeMap[str, RoleAssignment]
    corridor_legs: TreeMap[u32, DynArray[u64]]
    legs: TreeMap[str, CorridorLeg]
    sponsor_corridors: TreeMap[Address, DynArray[u32]]
    operator_corridors: TreeMap[Address, DynArray[u32]]
    waybill: DynArray[WaybillEntry]
    next_corridor_id: u32
    next_seq: u64
    next_leg_seq: u64
    pool_balance: u256
    distributed_balance: u256
    refunded_balance: u256
    delivered_count: u32
    partial_count: u32
    undelivered_count: u32
    settlement_pending_count: u32
    abort_pending_count: u32
    settled_count: u32
    aborted_count: u32
    blank_u32: DynArray[u32]
    blank_u64: DynArray[u64]

    def __init__(self):
        self.next_corridor_id = u32(0)
        self.next_seq = u64(1)
        self.next_leg_seq = u64(1)
        self.pool_balance = u256(0)
        self.distributed_balance = u256(0)
        self.refunded_balance = u256(0)
        self.delivered_count = u32(0)
        self.partial_count = u32(0)
        self.undelivered_count = u32(0)
        self.settlement_pending_count = u32(0)
        self.abort_pending_count = u32(0)
        self.settled_count = u32(0)
        self.aborted_count = u32(0)

    def _alloc_seq(self) -> int:
        s = int(self.next_seq)
        self.next_seq = u64(s + 1)
        return s

    def _alloc_leg_seq(self) -> int:
        s = int(self.next_leg_seq)
        self.next_leg_seq = u64(s + 1)
        return s

    def _role_key(self, corridor_id: int, role: Role) -> str:
        return f"{int(corridor_id)}::{ROLE_NAMES[int(role)]}"

    def _set_role(self, corridor_id: int, role: Role, actor: Address) -> None:
        if _blank_addr(actor):
            _halt_rule(E_BAD_ROLE, role=ROLE_NAMES[int(role)], reason="zero_address")
        key = self._role_key(corridor_id, role)
        seq = self._alloc_seq()
        ra = RoleAssignment(role=u8(int(role)), actor=actor, assigned_seq=u64(seq))
        self.role_assignments[key] = ra

    def _get_role(self, corridor_id: int, role: Role) -> Address:
        key = self._role_key(corridor_id, role)
        ra = self.role_assignments.get(key)
        if ra is None:
            _halt_rule(E_NOT_AUTHORISED_ROLE, role=ROLE_NAMES[int(role)])
        return ra.actor

    def _require_role(self, corridor_id: int, role: Role, actor: Address) -> None:
        if not _same_addr(self._get_role(corridor_id, role), actor):
            _halt_rule(
                E_NOT_AUTHORISED_ROLE,
                role=ROLE_NAMES[int(role)],
                expected=_principal(self._get_role(corridor_id, role)),
                actor=_principal(actor),
            )

    def _push_sponsor(self, sponsor: Address, corridor_id: int) -> None:
        if sponsor not in self.sponsor_corridors:
            self.sponsor_corridors[sponsor] = self.blank_u32
        self.sponsor_corridors[sponsor].append(u32(corridor_id))

    def _push_operator(self, operator: Address, corridor_id: int) -> None:
        if operator not in self.operator_corridors:
            self.operator_corridors[operator] = self.blank_u32
        self.operator_corridors[operator].append(u32(corridor_id))

    def _waybill(self, corridor_id: int, phase_from: int, phase_to: int, note: str) -> int:
        seq = self._alloc_seq()
        entry = WaybillEntry(
            seq=u64(seq),
            corridor_id=u32(int(corridor_id)),
            phase_from=u8(int(phase_from)),
            phase_to=u8(int(phase_to)),
            actor=gl.message.sender_address,
            note=_truncate(note, 240),
        )
        self.waybill.append(entry)
        return seq

    def _validate_zone(self, zone: str) -> str:
        s = (zone or "").strip()
        if not s:
            _halt_rule(E_EMPTY_ZONE)
        if len(s) > ZONE_MAX_LEN:
            _halt_rule(E_EMPTY_ZONE, reason="too_long", len=len(s))
        return s

    @gl.public.write.payable
    def open_corridor(
        self,
        operator: Address,
        custodian: Address,
        auditor: Address,
        beneficiary_agent: Address,
        zone: str,
    ) -> u32:
        zone_clean = self._validate_zone(zone)
        operator_addr = _addr(operator)
        custodian_addr = _addr(custodian)
        auditor_addr = _addr(auditor)
        beneficiary_addr = _addr(beneficiary_agent)
        if _blank_addr(operator_addr):
            _halt_rule(E_BAD_OPERATOR)
        if _blank_addr(custodian_addr):
            _halt_rule(E_BAD_CUSTODIAN)
        if _blank_addr(auditor_addr):
            _halt_rule(E_BAD_AUDITOR)
        if _blank_addr(beneficiary_addr):
            _halt_rule(E_BAD_ROLE, role=ROLE_NAMES[int(Role.BENEFICIARY_AGENT)], reason="zero_address")
        try:
            attached = int(gl.message.value)
        except Exception:
            attached = 0
        if attached <= 0:
            _halt_rule(E_NO_ESCROW, attached=attached)
        seq = self._alloc_seq()
        cid = int(self.next_corridor_id)
        corridor = Corridor(
            corridor_id=u32(cid),
            sponsor=gl.message.sender_address,
            operator=operator_addr,
            custodian=custodian_addr,
            auditor=auditor_addr,
            beneficiary_agent=beneficiary_addr,
            zone=zone_clean,
            zone_hash=_imprint(zone_clean.lower(), 24),
            arrival_report="",
            arrival_report_hash="",
            escrow_amount=u256(attached),
            released_amount=u256(0),
            operator_payout=u256(0),
            custodian_bonus=u256(0),
            refund_amount=u256(0),
            phase=u8(int(CorridorPhase.OPENED)),
            verdict=u8(int(Verdict.PENDING)),
            arrived_pct=u32(0),
            rationale="",
            legs_posted=u32(0),
            chain_head_hash="0" * 24,
            opened_seq=u64(seq),
            dispatched_seq=u64(0),
            in_transit_seq=u64(0),
            arrived_seq=u64(0),
            evaluated_seq=u64(0),
            settled_seq=u64(0),
            aborted_seq=u64(0),
            payout_started_seq=u64(0),
            operator_paid_seq=u64(0),
            custodian_paid_seq=u64(0),
            refund_paid_seq=u64(0),
            operator_paid=False,
            custodian_paid=False,
            refund_paid=False,
            abort_reason="",
        )
        self.corridors[u32(cid)] = corridor
        self._set_role(cid, Role.SPONSOR, gl.message.sender_address)
        self._set_role(cid, Role.OPERATOR, operator_addr)
        self._set_role(cid, Role.CUSTODIAN, custodian_addr)
        self._set_role(cid, Role.AUDITOR, auditor_addr)
        self._set_role(cid, Role.BENEFICIARY_AGENT, beneficiary_addr)
        self._push_sponsor(gl.message.sender_address, cid)
        self._push_operator(operator_addr, cid)
        self.pool_balance = u256(int(self.pool_balance) + attached)
        self.next_corridor_id = u32(cid + 1)
        self._waybill(cid, 0, int(CorridorPhase.OPENED), f"corridor_opened sponsor={_principal(gl.message.sender_address)[:12]}")
        return u32(cid)

    def _require_corridor(self, corridor_id: u32) -> Corridor:
        if corridor_id not in self.corridors:
            _halt_rule(E_UNKNOWN_CORRIDOR, corridor_id=int(corridor_id))
        return self.corridors[corridor_id]

    def _last_leg_kind(self, corridor_id: int) -> int:
        bucket = self.corridor_legs.get(u32(int(corridor_id)))
        if bucket is None or len(bucket) == 0:
            return 0
        last_seq = bucket[len(bucket) - 1]
        leg = self.legs.get(str(int(last_seq)))
        if leg is None:
            return 0
        return int(leg.leg_kind)

    def _enforce_leg_order(self, corridor_id: int, leg_kind: LegKind) -> None:
        bucket = self.corridor_legs.get(u32(int(corridor_id)))
        prior_kinds = []
        if bucket is not None:
            n = len(bucket)
            i = 0
            while i < n:
                ls = bucket[i]
                leg = self.legs.get(str(int(ls)))
                if leg is not None:
                    prior_kinds.append(int(leg.leg_kind))
                i += 1
        idx = -1
        for j, k in enumerate(_LEG_SEQUENCE_REQUIRED):
            if k == int(leg_kind):
                idx = j
                break
        if idx <= 0:
            return
        required_prev = _LEG_SEQUENCE_REQUIRED[idx - 1]
        if required_prev not in prior_kinds and int(leg_kind) != int(LegKind.TRANSIT_CHECKPOINT) and int(leg_kind) != int(LegKind.BORDER_CROSSING):
            _halt_rule(
                E_LEG_OUT_OF_ORDER,
                leg_kind=LEG_KIND_NAMES[int(leg_kind)],
                missing_predecessor=LEG_KIND_NAMES[required_prev],
            )

    def _chain_hash(self, prev: str, new_payload_hash: str) -> str:
        return _imprint(prev + ":" + new_payload_hash, 24)

    def _record_leg(
        self,
        corridor: Corridor,
        leg_kind: LegKind,
        note: str,
        payload: str,
    ) -> int:
        required_role = Role(LEG_KIND_REQUIRED_ROLE[int(leg_kind)])
        self._require_role(int(corridor.corridor_id), required_role, gl.message.sender_address)
        self._enforce_leg_order(int(corridor.corridor_id), leg_kind)
        leg_seq = self._alloc_leg_seq()
        payload_hash = _imprint(payload, 32) if payload else "0" * 32
        chain_head_new = self._chain_hash(corridor.chain_head_hash or "0" * 24, payload_hash)
        leg = CorridorLeg(
            leg_seq=u64(leg_seq),
            corridor_id=corridor.corridor_id,
            leg_kind=u8(int(leg_kind)),
            role=u8(int(required_role)),
            signer=gl.message.sender_address,
            note=_truncate(note, LEG_NOTE_MAX_LEN),
            payload_hash=payload_hash,
            chained_hash=chain_head_new,
            posted_at_seq=u64(self._alloc_seq()),
        )
        self.legs[str(int(leg_seq))] = leg
        if corridor.corridor_id not in self.corridor_legs:
            self.corridor_legs[corridor.corridor_id] = self.blank_u64
        self.corridor_legs[corridor.corridor_id].append(u64(leg_seq))
        corridor.legs_posted = u32(int(corridor.legs_posted) + 1)
        corridor.chain_head_hash = chain_head_new
        return leg_seq

    @gl.public.write
    def post_origin_handover(self, corridor_id: u32, note: str, manifest_payload: str) -> u64:
        corridor = self._require_corridor(corridor_id)
        if int(corridor.phase) != int(CorridorPhase.OPENED):
            _halt_rule(E_WRONG_PHASE, phase=PHASE_NAMES[int(corridor.phase)])
        leg_seq = self._record_leg(corridor, LegKind.ORIGIN_HANDOVER, note, manifest_payload)
        seq = self._alloc_seq()
        corridor.phase = u8(int(CorridorPhase.DISPATCHED))
        corridor.dispatched_seq = u64(seq)
        self.corridors[corridor_id] = corridor
        self._waybill(int(corridor_id), int(CorridorPhase.OPENED), int(CorridorPhase.DISPATCHED), f"origin_handover leg_seq={leg_seq}")
        return u64(leg_seq)

    @gl.public.write
    def post_transit_checkpoint(self, corridor_id: u32, note: str, payload: str) -> u64:
        corridor = self._require_corridor(corridor_id)
        if int(corridor.phase) not in (int(CorridorPhase.DISPATCHED), int(CorridorPhase.IN_TRANSIT)):
            _halt_rule(E_WRONG_PHASE, phase=PHASE_NAMES[int(corridor.phase)])
        phase_from = int(corridor.phase)
        leg_seq = self._record_leg(corridor, LegKind.TRANSIT_CHECKPOINT, note, payload)
        seq = self._alloc_seq()
        if int(corridor.phase) == int(CorridorPhase.DISPATCHED):
            corridor.phase = u8(int(CorridorPhase.IN_TRANSIT))
            corridor.in_transit_seq = u64(seq)
        self.corridors[corridor_id] = corridor
        self._waybill(int(corridor_id), phase_from, int(corridor.phase), f"transit_checkpoint leg_seq={leg_seq}")
        return u64(leg_seq)

    @gl.public.write
    def post_border_crossing(self, corridor_id: u32, note: str, payload: str) -> u64:
        corridor = self._require_corridor(corridor_id)
        if int(corridor.phase) not in (int(CorridorPhase.DISPATCHED), int(CorridorPhase.IN_TRANSIT)):
            _halt_rule(E_WRONG_PHASE, phase=PHASE_NAMES[int(corridor.phase)])
        phase_from = int(corridor.phase)
        leg_seq = self._record_leg(corridor, LegKind.BORDER_CROSSING, note, payload)
        seq = self._alloc_seq()
        if int(corridor.phase) == int(CorridorPhase.DISPATCHED):
            corridor.phase = u8(int(CorridorPhase.IN_TRANSIT))
            corridor.in_transit_seq = u64(seq)
        self.corridors[corridor_id] = corridor
        self._waybill(int(corridor_id), phase_from, int(corridor.phase), f"border_crossing leg_seq={leg_seq}")
        return u64(leg_seq)

    @gl.public.write
    def post_arrival_receipt(self, corridor_id: u32, arrival_report: str) -> u64:
        corridor = self._require_corridor(corridor_id)
        if int(corridor.phase) not in (int(CorridorPhase.IN_TRANSIT), int(CorridorPhase.DISPATCHED)):
            _halt_rule(E_WRONG_PHASE, phase=PHASE_NAMES[int(corridor.phase)])
        report = arrival_report or ""
        if len(report.strip()) < REPORT_MIN_LEN:
            _halt_rule(E_BAD_REPORT, reason="too_short", min=REPORT_MIN_LEN)
        if len(report) > REPORT_MAX_LEN:
            _halt_rule(E_BAD_REPORT, reason="too_long", max=REPORT_MAX_LEN)
        leg_seq = self._record_leg(corridor, LegKind.ARRIVAL_RECEIPT, "arrival_receipt", report)
        seq = self._alloc_seq()
        corridor.arrival_report = report
        corridor.arrival_report_hash = _imprint(report, 32)
        corridor.phase = u8(int(CorridorPhase.ARRIVED))
        corridor.arrived_seq = u64(seq)
        self.corridors[corridor_id] = corridor
        self._waybill(int(corridor_id), int(CorridorPhase.IN_TRANSIT), int(CorridorPhase.ARRIVED), f"arrival_receipt leg_seq={leg_seq}")
        return u64(leg_seq)

    @gl.public.write
    def post_distribution_log(self, corridor_id: u32, note: str, log_payload: str) -> u64:
        corridor = self._require_corridor(corridor_id)
        if int(corridor.phase) != int(CorridorPhase.ARRIVED):
            _halt_rule(E_WRONG_PHASE, phase=PHASE_NAMES[int(corridor.phase)])
        leg_seq = self._record_leg(corridor, LegKind.DISTRIBUTION_LOG, note, log_payload)
        self.corridors[corridor_id] = corridor
        self._waybill(int(corridor_id), int(corridor.phase), int(corridor.phase), f"distribution_log leg_seq={leg_seq}")
        return u64(leg_seq)

    @gl.public.write
    def evaluate_arrival(self, corridor_id: u32) -> u64:
        corridor = self._require_corridor(corridor_id)
        if int(corridor.phase) != int(CorridorPhase.ARRIVED):
            _halt_rule(E_WRONG_PHASE, phase=PHASE_NAMES[int(corridor.phase)])
        self._require_role(int(corridor_id), Role.AUDITOR, gl.message.sender_address)
        bucket = self.corridor_legs.get(u32(int(corridor_id)))
        if bucket is None or len(bucket) == 0:
            _halt_rule(E_NO_LEGS, corridor_id=int(corridor_id))
        leg_summary = []
        n = len(bucket)
        i = 0
        while i < n:
            ls = bucket[i]
            leg = self.legs.get(str(int(ls)))
            if leg is not None:
                leg_summary.append({
                    "leg_seq": int(leg.leg_seq),
                    "kind": LEG_KIND_NAMES[int(leg.leg_kind)],
                    "role": ROLE_NAMES[int(leg.role)],
                    "payload_hash": leg.payload_hash,
                    "note": leg.note,
                })
            i += 1
        custody_text = json.dumps(leg_summary, sort_keys=True, ensure_ascii=False)[:2400]
        snap = gl.storage.copy_to_memory(corridor)
        report_text = snap.arrival_report[:REPORT_MAX_LEN]
        zone = snap.zone

        def call_eval():
            prompt = (
                "You sit as the auditor of a humanitarian corridor delivery. Using ONLY the chained leg ledger "
                "(operator handovers, custodian receipts, distribution logs) and the arrival report, output the "
                "arrived_pct: the integer percentage (0-100) of the dispatched aid that genuinely reached the "
                "named zone and was distributed to beneficiaries. Deduct for diversions, undocumented hand-offs, "
                "leakage, and beneficiary-list mismatches.\n"
                f"Zone: {zone}\n"
                f"Custody legs: {custody_text}\n"
                f"---ARRIVAL_REPORT---\n{report_text}\n---ARRIVAL_REPORT---\n"
                'Return strict JSON: {"arrived_pct":<0-100 int>,"rationale":"<=480 chars citing specific legs by leg_seq and quantified diversions"}'
            )
            raw = gl.nondet.exec_prompt(prompt, response_format="json")
            if not isinstance(raw, dict):
                _halt_model(E_LLM_NOT_DICT, step="evaluate")
            pct = _whole(raw.get("arrived_pct"), -1)
            if pct is None or pct < 0 or pct > 100:
                _halt_model(E_LLM_BAD_PCT, got=pct)
            return {
                "arrived_pct": int(pct),
                "rationale": _truncate(raw.get("rationale", ""), 480),
            }

        def validate_eval(leaders_res):
            if not isinstance(leaders_res, gl.vm.Return):
                return _auditors_align_on_fault(leaders_res, call_eval)
            data = leaders_res.calldata
            if not isinstance(data, dict):
                return False
            leader_pct = _whole(data.get("arrived_pct"), -1)
            if leader_pct is None or leader_pct < 0 or leader_pct > 100:
                return False
            try:
                mine = call_eval()
            except gl.vm.UserError:
                return False
            my_pct = int(mine.get("arrived_pct", 0))
            if abs(my_pct - int(leader_pct)) > ARRIVED_PCT_TOL:
                return False
            return int(_delivery_verdict(my_pct)) == int(_delivery_verdict(int(leader_pct)))

        outcome = gl.vm.run_nondet_unsafe(call_eval, validate_eval)
        pct = int(outcome.get("arrived_pct", 0))
        rationale = _truncate(outcome.get("rationale", ""), 480)
        verdict = _delivery_verdict(pct)
        audit_seq = self._record_leg(corridor, LegKind.AUDIT_SIGNOFF, f"audit verdict={VERDICT_NAMES[int(verdict)]} pct={pct}", rationale)
        seq = self._alloc_seq()
        corridor.arrived_pct = u32(_within(pct, 0, 100))
        corridor.verdict = u8(int(verdict))
        corridor.rationale = rationale
        corridor.phase = u8(int(CorridorPhase.EVALUATED))
        corridor.evaluated_seq = u64(seq)
        self.corridors[corridor_id] = corridor
        if verdict == Verdict.DELIVERED:
            self.delivered_count = u32(int(self.delivered_count) + 1)
        elif verdict == Verdict.PARTIAL:
            self.partial_count = u32(int(self.partial_count) + 1)
        else:
            self.undelivered_count = u32(int(self.undelivered_count) + 1)
        self._waybill(int(corridor_id), int(CorridorPhase.ARRIVED), int(CorridorPhase.EVALUATED), f"audit_signoff verdict={VERDICT_NAMES[int(verdict)]} arrived_pct={pct}")
        return u64(audit_seq)

    def _prepare_payout(
        self,
        corridor: Corridor,
        operator_amount: int,
        custodian_amount: int,
        refund_amount: int,
        pending_phase: CorridorPhase,
        note: str,
        abort_reason: str = "",
    ) -> int:
        escrow = int(corridor.escrow_amount)
        if (
            operator_amount < 0
            or custodian_amount < 0
            or refund_amount < 0
            or operator_amount + custodian_amount + refund_amount != escrow
        ):
            _halt_rule(E_NO_PAYOUT, reason="invalid_allocation")
        phase_from = int(corridor.phase)
        seq = self._alloc_seq()
        corridor.operator_payout = u256(operator_amount)
        corridor.custodian_bonus = u256(custodian_amount)
        corridor.refund_amount = u256(refund_amount)
        corridor.released_amount = u256(0)
        corridor.operator_paid = operator_amount == 0
        corridor.custodian_paid = custodian_amount == 0
        corridor.refund_paid = refund_amount == 0
        corridor.operator_paid_seq = u64(seq if operator_amount == 0 else 0)
        corridor.custodian_paid_seq = u64(seq if custodian_amount == 0 else 0)
        corridor.refund_paid_seq = u64(seq if refund_amount == 0 else 0)
        corridor.payout_started_seq = u64(seq)
        corridor.abort_reason = _truncate(abort_reason, 240)
        corridor.phase = u8(int(pending_phase))
        if pending_phase == CorridorPhase.SETTLEMENT_PENDING:
            self.settlement_pending_count = u32(int(self.settlement_pending_count) + 1)
        else:
            self.abort_pending_count = u32(int(self.abort_pending_count) + 1)
        self.corridors[corridor.corridor_id] = corridor
        self._waybill(int(corridor.corridor_id), phase_from, int(pending_phase), note)
        return seq

    @gl.public.write
    def settle(self, corridor_id: u32) -> u64:
        corridor = self._require_corridor(corridor_id)
        if int(corridor.phase) != int(CorridorPhase.EVALUATED):
            _halt_rule(E_AUDIT_NOT_DONE, phase=PHASE_NAMES[int(corridor.phase)])
        escrow = int(corridor.escrow_amount)
        if escrow <= 0:
            _halt_rule(E_NEGATIVE_VALUE, escrow=escrow)
        verdict = Verdict(int(corridor.verdict))
        operator_amount = 0
        custodian_bonus = 0
        refund_amount = 0
        if verdict == Verdict.DELIVERED:
            operator_amount = escrow * 9000 // 10000
            custodian_bonus = escrow - operator_amount
        elif verdict == Verdict.PARTIAL:
            operator_amount = escrow * int(corridor.arrived_pct) // 100
            custodian_bonus = (escrow - operator_amount) * 1000 // 10000
            refund_amount = escrow - operator_amount - custodian_bonus
        elif verdict == Verdict.UNDELIVERED:
            refund_amount = escrow
        else:
            _halt_rule(E_AUDIT_NOT_DONE, verdict=VERDICT_NAMES[int(verdict)])
        return u64(self._prepare_payout(
            corridor,
            operator_amount,
            custodian_bonus,
            refund_amount,
            CorridorPhase.SETTLEMENT_PENDING,
            f"settlement_prepared op={operator_amount} cust={custodian_bonus} refund={refund_amount}",
        ))

    @gl.public.write
    def abort_corridor(self, corridor_id: u32, reason: str) -> u64:
        corridor = self._require_corridor(corridor_id)
        self._require_role(int(corridor_id), Role.SPONSOR, gl.message.sender_address)
        phase_from = int(corridor.phase)
        if phase_from not in (
            int(CorridorPhase.OPENED),
            int(CorridorPhase.DISPATCHED),
            int(CorridorPhase.IN_TRANSIT),
            int(CorridorPhase.ARRIVED),
        ):
            _halt_rule(E_ALREADY_SETTLED, phase=PHASE_NAMES[phase_from])
        reason_clean = (reason or "").strip()
        if not reason_clean:
            _halt_rule(E_BAD_ABORT, reason="empty")
        escrow = int(corridor.escrow_amount)
        if escrow <= 0:
            _halt_rule(E_NO_PAYOUT, escrow=escrow)
        return u64(self._prepare_payout(
            corridor,
            0,
            0,
            escrow,
            CorridorPhase.ABORT_PENDING,
            "abort_refund_prepared",
            reason_clean,
        ))

    @gl.public.write
    def claim_payout(self, corridor_id: u32) -> u256:
        corridor = self._require_corridor(corridor_id)
        phase_from = int(corridor.phase)
        if phase_from not in (
            int(CorridorPhase.SETTLEMENT_PENDING),
            int(CorridorPhase.ABORT_PENDING),
        ):
            _halt_rule(E_WRONG_PHASE, phase=PHASE_NAMES[phase_from])
        sender = gl.message.sender_address
        is_operator = sender == corridor.operator
        is_custodian = sender == corridor.custodian
        is_sponsor = sender == corridor.sponsor
        if not is_operator and not is_custodian and not is_sponsor:
            _halt_rule(E_NOT_AUTHORISED_ROLE, actor=_principal(sender))
        operator_due = int(corridor.operator_payout) if is_operator and not corridor.operator_paid else 0
        custodian_due = int(corridor.custodian_bonus) if is_custodian and not corridor.custodian_paid else 0
        refund_due = int(corridor.refund_amount) if is_sponsor and not corridor.refund_paid else 0
        due = operator_due + custodian_due + refund_due
        if due <= 0:
            _halt_rule(E_PAYOUT_ALREADY_CLAIMED)
        if due > int(self.pool_balance):
            _halt_rule(E_NO_PAYOUT, due=due, pool=int(self.pool_balance))

        # Queue the transfer first. A transport failure reverts this call, so
        # the corridor remains pending and every balance stays retryable.
        _AidWallet(sender).emit_transfer(value=u256(due))

        seq = self._alloc_seq()
        if operator_due > 0:
            corridor.operator_paid = True
            corridor.operator_paid_seq = u64(seq)
        if custodian_due > 0:
            corridor.custodian_paid = True
            corridor.custodian_paid_seq = u64(seq)
        if refund_due > 0:
            corridor.refund_paid = True
            corridor.refund_paid_seq = u64(seq)
        released_due = operator_due + custodian_due
        corridor.released_amount = u256(int(corridor.released_amount) + released_due)
        self.pool_balance = u256(int(self.pool_balance) - due)
        self.distributed_balance = u256(int(self.distributed_balance) + released_due)
        self.refunded_balance = u256(int(self.refunded_balance) + refund_due)

        if corridor.operator_paid and corridor.custodian_paid and corridor.refund_paid:
            if phase_from == int(CorridorPhase.SETTLEMENT_PENDING):
                corridor.phase = u8(int(CorridorPhase.SETTLED))
                corridor.settled_seq = u64(seq)
                self.settlement_pending_count = u32(int(self.settlement_pending_count) - 1)
                self.settled_count = u32(int(self.settled_count) + 1)
            else:
                corridor.phase = u8(int(CorridorPhase.ABORTED))
                corridor.aborted_seq = u64(seq)
                self.abort_pending_count = u32(int(self.abort_pending_count) - 1)
                self.aborted_count = u32(int(self.aborted_count) + 1)
            self._waybill(
                int(corridor_id),
                phase_from,
                int(corridor.phase),
                f"all_payouts_claimed amount={due}",
            )
        else:
            self._waybill(
                int(corridor_id),
                phase_from,
                phase_from,
                f"partial_payout_claimed amount={due}",
            )
        self.corridors[corridor_id] = corridor
        return u256(due)

    @gl.public.view
    def get_corridor(self, corridor_id: u32) -> Corridor:
        return self._require_corridor(corridor_id)

    @gl.public.view
    def get_corridor_card(self, corridor_id: u32) -> dict:
        c = self._require_corridor(corridor_id)
        operator_outstanding = 0 if c.operator_paid else int(c.operator_payout)
        custodian_outstanding = 0 if c.custodian_paid else int(c.custodian_bonus)
        refund_outstanding = 0 if c.refund_paid else int(c.refund_amount)
        return {
            "corridor_id": int(c.corridor_id),
            "sponsor": _principal(c.sponsor),
            "operator": _principal(c.operator),
            "custodian": _principal(c.custodian),
            "auditor": _principal(c.auditor),
            "beneficiary_agent": _principal(c.beneficiary_agent),
            "zone": c.zone,
            "zone_hash": c.zone_hash,
            "phase": PHASE_NAMES[int(c.phase)],
            "verdict": VERDICT_NAMES[int(c.verdict)],
            "arrived_pct": int(c.arrived_pct),
            "escrow_amount": int(c.escrow_amount),
            "released_amount": int(c.released_amount),
            "operator_payout": int(c.operator_payout),
            "custodian_bonus": int(c.custodian_bonus),
            "refund_amount": int(c.refund_amount),
            "operator_paid": c.operator_paid,
            "custodian_paid": c.custodian_paid,
            "refund_paid": c.refund_paid,
            "operator_outstanding": operator_outstanding,
            "custodian_outstanding": custodian_outstanding,
            "refund_outstanding": refund_outstanding,
            "total_outstanding": operator_outstanding + custodian_outstanding + refund_outstanding,
            "abort_reason": c.abort_reason,
            "legs_posted": int(c.legs_posted),
            "chain_head_hash": c.chain_head_hash,
            "rationale": c.rationale,
            "opened_seq": int(c.opened_seq),
            "dispatched_seq": int(c.dispatched_seq),
            "in_transit_seq": int(c.in_transit_seq),
            "arrived_seq": int(c.arrived_seq),
            "evaluated_seq": int(c.evaluated_seq),
            "settled_seq": int(c.settled_seq),
            "aborted_seq": int(c.aborted_seq),
            "payout_started_seq": int(c.payout_started_seq),
        }

    @gl.public.view
    def get_settlement(self, corridor_id: u32) -> dict:
        c = self._require_corridor(corridor_id)
        operator_outstanding = 0 if c.operator_paid else int(c.operator_payout)
        custodian_outstanding = 0 if c.custodian_paid else int(c.custodian_bonus)
        refund_outstanding = 0 if c.refund_paid else int(c.refund_amount)
        return {
            "corridor_id": int(c.corridor_id),
            "phase": PHASE_NAMES[int(c.phase)],
            "verdict": VERDICT_NAMES[int(c.verdict)],
            "escrow_amount": int(c.escrow_amount),
            "released_amount": int(c.released_amount),
            "operator_payout": int(c.operator_payout),
            "custodian_bonus": int(c.custodian_bonus),
            "refund_amount": int(c.refund_amount),
            "operator_paid": c.operator_paid,
            "custodian_paid": c.custodian_paid,
            "refund_paid": c.refund_paid,
            "operator_outstanding": operator_outstanding,
            "custodian_outstanding": custodian_outstanding,
            "refund_outstanding": refund_outstanding,
            "total_outstanding": operator_outstanding + custodian_outstanding + refund_outstanding,
            "payout_started_seq": int(c.payout_started_seq),
            "operator_paid_seq": int(c.operator_paid_seq),
            "custodian_paid_seq": int(c.custodian_paid_seq),
            "refund_paid_seq": int(c.refund_paid_seq),
            "settled_seq": int(c.settled_seq),
            "aborted_seq": int(c.aborted_seq),
            "abort_reason": c.abort_reason,
        }

    @gl.public.view
    def get_corridor_legs(self, corridor_id: u32) -> list:
        bucket = self.corridor_legs.get(corridor_id)
        if bucket is None:
            return []
        out = []
        n = len(bucket)
        i = 0
        while i < n:
            ls = bucket[i]
            leg = self.legs.get(str(int(ls)))
            if leg is not None:
                out.append({
                    "leg_seq": int(leg.leg_seq),
                    "leg_kind": LEG_KIND_NAMES[int(leg.leg_kind)],
                    "role": ROLE_NAMES[int(leg.role)],
                    "signer": _principal(leg.signer),
                    "note": leg.note,
                    "payload_hash": leg.payload_hash,
                    "chained_hash": leg.chained_hash,
                    "posted_at_seq": int(leg.posted_at_seq),
                })
            i += 1
        return out

    @gl.public.view
    def get_role(self, corridor_id: u32, role_id: u8) -> dict:
        try:
            r = Role(int(role_id))
        except ValueError:
            _halt_rule(E_BAD_ROLE, role_id=int(role_id))
        key = self._role_key(int(corridor_id), r)
        ra = self.role_assignments.get(key)
        if ra is None:
            return {"role": ROLE_NAMES[int(r)], "exists": False}
        return {
            "role": ROLE_NAMES[int(r)],
            "exists": True,
            "actor": _principal(ra.actor),
            "assigned_seq": int(ra.assigned_seq),
        }

    @gl.public.view
    def list_corridors_by_sponsor(self, sponsor: Address) -> list:
        bucket = self.sponsor_corridors.get(_addr(sponsor))
        if bucket is None:
            return []
        out = []
        n = len(bucket)
        i = 0
        while i < n:
            cid = bucket[i]
            c = self.corridors.get(cid)
            if c is not None:
                out.append({
                    "corridor_id": int(cid),
                    "zone": c.zone,
                    "phase": PHASE_NAMES[int(c.phase)],
                    "verdict": VERDICT_NAMES[int(c.verdict)],
                    "escrow_amount": int(c.escrow_amount),
                    "operator_payout": int(c.operator_payout),
                })
            i += 1
        return out

    @gl.public.view
    def list_corridors_by_operator(self, operator: Address) -> list:
        bucket = self.operator_corridors.get(_addr(operator))
        if bucket is None:
            return []
        out = []
        n = len(bucket)
        i = 0
        while i < n:
            cid = bucket[i]
            c = self.corridors.get(cid)
            if c is not None:
                out.append({
                    "corridor_id": int(cid),
                    "zone": c.zone,
                    "phase": PHASE_NAMES[int(c.phase)],
                    "verdict": VERDICT_NAMES[int(c.verdict)],
                    "arrived_pct": int(c.arrived_pct),
                    "operator_payout": int(c.operator_payout),
                })
            i += 1
        return out

    @gl.public.view
    def get_waybill(self, offset: u32, limit: u32) -> list:
        off = int(offset)
        lim = int(limit)
        if off < 0 or lim <= 0 or lim > 500:
            _halt_rule(E_BAD_LIMIT, offset=off, limit=lim)
        out = []
        n = len(self.waybill)
        seen = 0
        emitted = 0
        i = 0
        while i < n and emitted < lim:
            if seen >= off:
                w = self.waybill[i]
                out.append({
                    "seq": int(w.seq),
                    "corridor_id": int(w.corridor_id),
                    "phase_from": PHASE_NAMES.get(int(w.phase_from), str(int(w.phase_from))),
                    "phase_to": PHASE_NAMES.get(int(w.phase_to), str(int(w.phase_to))),
                    "actor": _principal(w.actor),
                    "note": w.note,
                })
                emitted += 1
            seen += 1
            i += 1
        return out

    @gl.public.view
    def corridor_stats(self) -> dict:
        return {
            "next_corridor_id": int(self.next_corridor_id),
            "next_seq": int(self.next_seq),
            "next_leg_seq": int(self.next_leg_seq),
            "pool_balance": int(self.pool_balance),
            "distributed_balance": int(self.distributed_balance),
            "refunded_balance": int(self.refunded_balance),
            "delivered_count": int(self.delivered_count),
            "partial_count": int(self.partial_count),
            "undelivered_count": int(self.undelivered_count),
            "settlement_pending_count": int(self.settlement_pending_count),
            "abort_pending_count": int(self.abort_pending_count),
            "settled_count": int(self.settled_count),
            "aborted_count": int(self.aborted_count),
        }

    @gl.public.view
    def get_phase_distribution(self) -> dict:
        counts = {PHASE_NAMES[int(p)]: 0 for p in CorridorPhase}
        for cid in self.corridors:
            c = self.corridors[cid]
            counts[PHASE_NAMES[int(c.phase)]] += 1
        return counts

    @gl.public.view
    def get_verdict_distribution(self) -> dict:
        counts = {VERDICT_NAMES[int(v)]: 0 for v in Verdict}
        for cid in self.corridors:
            c = self.corridors[cid]
            counts[VERDICT_NAMES[int(c.verdict)]] += 1
        return counts

    @gl.public.view
    def list_role_names(self) -> list:
        return [ROLE_NAMES[int(r)] for r in Role]

    @gl.public.view
    def list_leg_kinds(self) -> list:
        return [
            {
                "leg_kind_id": int(k),
                "name": LEG_KIND_NAMES[int(k)],
                "required_role": ROLE_NAMES[int(LEG_KIND_REQUIRED_ROLE[int(k)])],
            }
            for k in LegKind
        ]

    @gl.public.view
    def list_required_leg_sequence(self) -> list:
        return [LEG_KIND_NAMES[k] for k in _LEG_SEQUENCE_REQUIRED]
