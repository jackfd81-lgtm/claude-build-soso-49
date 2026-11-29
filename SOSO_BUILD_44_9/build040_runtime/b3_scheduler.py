"""Advisory Higher49 effort planning and durable optional dispatch accounting."""
from contextlib import contextmanager
from dataclasses import asdict, dataclass
import hashlib
import json
import re
import sqlite3

CAPS = (0, 1, 2, 4, 6)


@dataclass(frozen=True, slots=True)
class Limits:
    calls: int = 12
    cpu_ns: int = 20_000_000
    wall_ns: int = 50_000_000
    peak_bytes: int = 2_000_000
    provider_calls: int = 0


@dataclass(frozen=True, slots=True)
class Route:
    route_id: str
    slot: str
    clauses: tuple[str, ...] = ()
    iou: bool = False
    conflict: bool = False
    association: bool = False
    current: bool = True
    useful: bool = True
    cost: int = 1
    cpu_ns: int = 100_000
    wall_ns: int = 500_000
    peak_bytes: int = 100_000
    provider_calls: int = 0
    dependency_digests: tuple[str, ...] = ()
    eligibility_epoch: int = 0  # Advance only on a native confirmed eligibility transition.


@dataclass(frozen=True, slots=True)
class Snapshot:
    case: str
    revision: int
    evidence: str
    iou_state: str
    routes: tuple[Route, ...]
    mandatory: tuple[str, ...]  # Resolved by the native contract at the integration boundary.
    resolved_clause: bool = False
    predictive_alternatives: bool = False
    prior_cross_examined: bool = False
    disagreement: bool = False
    newly_decisive_route: str | None = None

    def __post_init__(self):
        def strings(value):
            return type(value) is tuple and all(type(x) is str and x for x in value)
        if (type(self.revision) is not int or self.revision < 0 or
                type(self.case) is not str or not self.case or
                type(self.routes) is not tuple or not strings(self.mandatory) or
                type(self.evidence) is not str or type(self.iou_state) is not str):
            raise ValueError("invalid snapshot")
        for route in self.routes:
            if (type(route) is not Route or not strings(route.clauses)
                    or not strings(route.dependency_digests)
                    or type(route.route_id) is not str or not route.route_id
                    or type(route.slot) is not str or not route.slot
                    or any(type(n) is not int or n < 0 for n in
                           (route.cost,route.eligibility_epoch,route.cpu_ns,route.wall_ns,
                            route.peak_bytes,route.provider_calls))
                    or any(type(b) is not bool for b in
                           (route.iou,route.conflict,route.association,route.current,route.useful))):
                raise ValueError("invalid route")
        if len(self.routes)!=len({route.route_id for route in self.routes}):
            raise ValueError("duplicate route IDs")


@dataclass(frozen=True, slots=True)
class Recommendation:
    tier: int
    route: Route | None
    trigger: str


def recommend(snapshot, enabled=False, attempted=frozenset()):
    active = tuple(r for r in snapshot.routes
                   if r.current and r.useful and r.route_id not in snapshot.mandatory
                   and re.fullmatch(r"U(0[1-9]|[1-4][0-9])", r.slot)
                   and context_digest(snapshot,r) not in attempted)
    if not enabled or not active:
        return Recommendation(0, None, "disabled_or_no_useful_route")
    decisive = next((r for r in active if r.route_id == snapshot.newly_decisive_route), None)
    if snapshot.prior_cross_examined and snapshot.disagreement and decisive is not None:
        return Recommendation(4, decisive, "new_decisive_route")
    cross = tuple(r for r in active if r.conflict or r.association or
                  (snapshot.resolved_clause and r.clauses))
    candidates = cross or active
    rank = lambda r: (not (r.iou or r.conflict), -len(set(r.clauses)), r.cost, r.route_id)
    selected = min(candidates, key=rank)
    if cross:
        return Recommendation(3, selected, "cross_examination")
    if len(active) > 1 or snapshot.predictive_alternatives:
        return Recommendation(2, selected, "compare")
    return Recommendation(1, selected, "targeted")


def context_digest(snapshot, route):
    # Revision alone cannot justify redispatch of unchanged work.
    packed = json.dumps((route.route_id, sorted(set(route.dependency_digests)), route.eligibility_epoch))
    return hashlib.sha256(packed.encode()).hexdigest()


class Ledger:
    """Reserve before dispatch; deliberately retain ambiguous in-flight charges."""
    def __init__(self, path, limits=Limits()):
        self.path = path
        self.limits = limits
        with self.transaction() as db:
            if any(type(n) is not int or n < 0 for n in asdict(limits).values()):
                raise ValueError("invalid case limits")
            db.execute("CREATE TABLE IF NOT EXISTS policy(id INTEGER PRIMARY KEY, limits TEXT)")
            db.execute("INSERT OR IGNORE INTO policy VALUES(1,?)",
                       (json.dumps(asdict(limits),sort_keys=True),))
            stored = db.execute("SELECT limits FROM policy WHERE id=1").fetchone()[0]
            if json.loads(stored) != asdict(limits):
                raise ValueError("persisted limits differ")
            db.execute("""CREATE TABLE IF NOT EXISTS receipt(
                id INTEGER PRIMARY KEY, case_id TEXT, revision INTEGER, route TEXT,
                fingerprint TEXT, phase TEXT, cpu INTEGER, wall INTEGER, peak INTEGER,
                providers INTEGER, execution TEXT UNIQUE, actual_cpu INTEGER, actual_wall INTEGER,
                actual_peak INTEGER, actual_providers INTEGER, detail TEXT)""")

    @contextmanager
    def transaction(self):
        db = sqlite3.connect(self.path, timeout=5)
        try:
            db.execute("PRAGMA synchronous=FULL")
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def attempted(self, case):
        with self.transaction() as db:
            return frozenset(r[0] for r in db.execute(
                "SELECT fingerprint FROM receipt WHERE case_id=? AND phase!='UNDISPATCHED'",(case,)))

    def _reserve_in_suit_callback(self, proposed, current, choice, *, enabled, execution):
        # Caller resolves Suit authorization and supplies the fresh immutable
        # native state while holding its dispatch fence.
        if not enabled or proposed != current:
            return None, "disabled_denied_or_stale"
        if choice.route is None:
            return None, "invalid_recommendation"
        route = choice.route
        bounds = (route.cpu_ns, route.wall_ns, route.peak_bytes, route.provider_calls)
        if any(type(n) is not int or n < 0 for n in bounds):
            return None, "invalid_resource_bound"
        fingerprint = context_digest(current, route)
        with self.transaction() as db:
            rows = db.execute("""SELECT revision,fingerprint,cpu,wall,peak,providers,
                actual_cpu,actual_wall,actual_peak,actual_providers,phase
                FROM receipt WHERE case_id=? AND phase!='UNDISPATCHED'""", (current.case,)).fetchall()
            if choice != recommend(current, True, frozenset(r[1] for r in rows)):
                return None, "stale_or_exhausted_recommendation"
            if any(row[1] == fingerprint for row in rows):
                return None, "unchanged_work"
            if (len(rows) >= self.limits.calls
                    or sum(row[0] == current.revision for row in rows) >= CAPS[choice.tier]):
                return None, "call_budget"
            effective = [tuple(max(estimate, actual or 0) for estimate, actual in zip(row[2:6], row[6:10]))
                         for row in rows]
            totals = tuple(sum(row[i] for row in effective) + bounds[i] for i in (0, 1, 3))
            if (totals[0] > self.limits.cpu_ns or totals[1] > self.limits.wall_ns
                    or totals[2] > self.limits.provider_calls
                    or bounds[2] + sum(row[4] for row in rows if row[10] in {"RESERVED","INDETERMINATE"})
                       > self.limits.peak_bytes
                    or any(row[2] > self.limits.peak_bytes for row in effective)):
                return None, "resource_budget"
            cursor = db.execute("""INSERT INTO receipt(case_id,revision,route,fingerprint,phase,
                cpu,wall,peak,providers,execution) VALUES(?,?,?,?,?,?,?,?,?,?)""",
                (current.case,current.revision,route.route_id,fingerprint,"RESERVED",*bounds,execution))
            return cursor.lastrowid, "reserved"

    def finish(self, receipt, execution, success, *, cpu_ns, wall_ns, peak_bytes, provider_calls):
        actual = (cpu_ns, wall_ns, peak_bytes, provider_calls)
        if any(type(n) is not int or n < 0 for n in actual):
            raise ValueError("invalid measurement")
        with self.transaction() as db:
            row = db.execute("SELECT cpu,wall,peak,providers FROM receipt WHERE id=? AND execution=? AND phase='RESERVED'",
                             (receipt,execution)).fetchone()
            if row is None:
                raise ValueError("unknown or settled receipt")
            exceeded = any(real > bound for real, bound in zip(actual, row))
            db.execute("""UPDATE receipt SET phase=?,actual_cpu=?,actual_wall=?,
                actual_peak=?,actual_providers=?,detail=? WHERE id=?""",
                ("DISPATCHED_OK" if success else "DISPATCHED_FAILED",*actual,
                 "RESOURCE_BOUND_EXCEEDED" if exceeded else "WITHIN_DECLARED_BOUNDS",receipt))
            return exceeded

    def quarantine_in_flight(self):
        # An unacknowledged reservation may already have dispatched. Preserve
        # its budget and repeat mask until authoritative execution evidence exists.
        with self.transaction() as db:
            return db.execute("UPDATE receipt SET phase='INDETERMINATE' WHERE phase='RESERVED'").rowcount

    def receipts(self):
        with self.transaction() as db:
            db.row_factory = sqlite3.Row
            return [dict(row) for row in db.execute("SELECT * FROM receipt ORDER BY id")]


def safe_recommend(snapshot, enabled, planner=recommend):
    """Return optional-only failure evidence to the caller's native path."""
    try:
        return planner(snapshot, enabled), None
    except Exception as exc:
        return Recommendation(0, None, "optional_planner_failed"), type(exc).__name__
