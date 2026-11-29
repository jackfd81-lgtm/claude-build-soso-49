"""R003 end-to-end checks against the INSTALLED wheel (run with -E -s from a dir without source)."""
import copy, json, secrets, sys, tempfile
from pathlib import Path
from build040_runtime import version, b3_scheduler, dual_coin_fabric
from build040_runtime.investigation import Investigation, case_block_id
from build040_runtime.standalone import local_runtime
assert "site-packages" in dual_coin_fabric.__file__
ADMIN = secrets.token_hex(24); AGENT = "L01"
TOX_EARLY = {"med:early": {"discipline": "medical", "key": "tox_screen", "value": "negative", "event": "2026-01-01T02:00:00Z"}}
TOX = {**TOX_EARLY, "med:late": {"discipline": "medical", "key": "tox_screen", "value": "positive_opioid"}}
HYP = {"H1": {"tox_screen": "negative"}, "H2": {"tox_screen": "positive_opioid"}}
CONTRA = [{"source": "s1", "subject": "dog", "predicate": "state", "value": "awake", "scope": "default", "event": "2026-01-01T00:00:00Z"},
          {"source": "s2", "subject": "dog", "predicate": "state", "value": "asleep", "scope": "default", "event": "2026-01-01T00:00:00Z"}]
COHERENT = [dict(CONTRA[0])]
results = {"release": {k: getattr(version, k) for k in ("PRODUCTION_REVISION", "WHEEL_VERSION", "MANIFEST_IDENTITY", "AUTHORITY")}, "checks": []}
def check(name, ok, **detail):
    results["checks"].append({"check": name, "result": "PASS" if ok else "FAIL", **detail})
def inv_for(closet, agent=AGENT, n=4):
    for i in range(n): closet.suit.adapter.controller.register_block_owner(case_block_id(i), agent, ADMIN)
    closet.suit.authorize_agent(agent, {"memory.read", "memory.write", "task.run"}, allowed_block_ids={case_block_id(i) for i in range(n)}, max_payload_bytes=65536)
    return Investigation(closet, agent)
def summary(c):
    return {"status": c["status"], "decision": (c.get("decision") or {}).get("status"), "answer": (c.get("decision") or {}).get("answer"),
            "tiers": sorted({i["tier"] for i in c["invocations"]}), "invocations": [i["slot_id"] for i in c["invocations"]],
            "governance_checkpoints": [g["slot_id"] for g in c.get("governance_checkpoints") or []]}
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    with local_runtime(root, ADMIN) as (_c, closet, _l):
        inv = inv_for(closet)
        inv.start_case("lo", mode="lower_only", goal="order the dog state", evidence_snapshot={}, scope=["dog"])
        lo = inv.execute_mode("lo", observations=copy.deepcopy(CONTRA)); s = summary(lo)
        check("mode lower_only", s["status"] == "COMPLETED" and s["decision"] == "CONFLICT" and s["tiers"] == ["LOWER"] and s["governance_checkpoints"] == ["U42"], **s)
        lo_block = lo["durable"]["block_id"] - 1984; lo_inv = s["invocations"]
        inv.start_case("ho", mode="higher_only", goal="decide the tox explanation", evidence_snapshot=copy.deepcopy(TOX), scope=["tox_screen"])
        s = summary(inv.execute_mode("ho", hypotheses=copy.deepcopy(HYP), observed={"tox_screen": "positive_opioid"}))
        check("mode higher_only", s["status"] == "COMPLETED" and s["decision"] == "SUPPORTED" and s["answer"] == "H2" and s["tiers"] == ["HIGHER"] and sorted(s["governance_checkpoints"]) == ["L01", "L42"], **s)
        for cid, obs, want in (("jlf-a", COHERENT, "SUPPORTED"), ("jlf-b", CONTRA, "CONFLICT")):
            inv.start_case(cid, mode="joined_lower_first", goal="Lower result consumed by Higher", evidence_snapshot=copy.deepcopy(TOX), scope=["tox_screen"], hypotheses=copy.deepcopy(HYP), observed={})
            c = inv.execute_mode(cid, observations=copy.deepcopy(obs), hypotheses=copy.deepcopy(HYP), observed={}); s = summary(c)
            joins = [j["status"] for j in c["joins"] if j["direction"] == "LOWER_TO_HIGHER"]
            check(f"mode joined_lower_first {cid}", s["status"] == "COMPLETED" and s["decision"] == want and joins == ["CONSUMED"] and s["tiers"] == ["HIGHER", "LOWER"] and not s["governance_checkpoints"], joins=joins, **s)
    with local_runtime(root, ADMIN) as (_c, closet, _l):
        inv = inv_for(closet)
        reopened = inv.resume_after_restart("lo", lo_block); s = summary(reopened)
        check("restart persistence lower_only", s["invocations"] == lo_inv and s["tiers"] == ["LOWER"] and s["governance_checkpoints"] == ["U42"] and s["status"] == "COMPLETED", **s)
        inv.start_case("jhf", mode="joined_higher_first", goal="Decide which tox-screen explanation holds", evidence_snapshot=copy.deepcopy(TOX_EARLY), scope=["tox_screen"],
                       origin_specialty="Medical", target_specialty="Medical", acceptable_sources=["med:late"], hypotheses=copy.deepcopy(HYP), observed={})
        c = inv.execute_mode("jhf", hypotheses=copy.deepcopy(HYP), observed={}); held = c["status"]
        out = inv.receive_observation("jhf", {"observation_id": "obs-m", "feature": "tox_screen", "source_id": "med:late", "value": "positive_opioid", "case_revision": 0, "conclusive": True, "event": "2026-01-01T02:00:00Z"})
        s = summary(out["case"])
        check("mode joined_higher_first HOLD->RELEASED", held == "HOLD" and out["outcome"] == "RELEASED" and s["status"] == "COMPLETED" and out["higher"]["decision"]["status"] == "CONFLICT", held=held, outcome=out["outcome"], **s)
        try:
            closet.suit.authorize_agent("NOT_A_SLOT", {"memory.read"}); denied = False
        except Exception as e: denied, err = True, type(e).__name__
        check("authorization: invalid principal denied", denied, error=err if denied else None)
        rogue = Investigation(closet, "L07")
        try:
            rogue.start_case("rogue", mode="lower_only", goal="order the dog state", evidence_snapshot={}, scope=["dog"])
            r = rogue.execute_mode("rogue", observations=copy.deepcopy(COHERENT)); blocked = r.get("status") != "COMPLETED"; detail = r.get("status")
        except Exception as e: blocked, detail = True, type(e).__name__
        check("authorization: ungranted agent cannot complete a case", blocked, detail=detail)
        dci = dual_coin_fabric.DualCoinInvestigation(closet, AGENT)
        check("COIN default disabled (unconfigured)", getattr(dci, "coin_enabled", False) is False and getattr(dci, "higher_fabric", None) is None)
        import inspect
        check("b3_scheduler.recommend default enabled=False", inspect.signature(b3_scheduler.recommend).parameters["enabled"].default is False)
        check("configure_coin_fabric requires explicit coin_enabled", inspect.signature(dual_coin_fabric.DualCoinInvestigation.configure_coin_fabric).parameters["coin_enabled"].default is inspect.Parameter.empty)
results["summary"] = {"pass": sum(c["result"] == "PASS" for c in results["checks"]), "total": len(results["checks"])}
print(json.dumps(results, indent=1, default=str))
sys.exit(0 if results["summary"]["pass"] == results["summary"]["total"] else 1)
