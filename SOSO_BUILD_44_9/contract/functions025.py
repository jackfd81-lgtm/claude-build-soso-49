# AI Identity: Gemini | Provider: Google | Model: MODEL VERSION UNVERIFIED
# Assigned Role: Primary implementation engineer | Project: PH6 / SoSo / Lower49 / Higher49
# Build: Build 44.9 Integration 008.1 | Date: 2026-11-27 | Document Type: Implementation | Authority: ZERO
"""Bounded advisory transformations for the Build 025 pathways (hardened in Build 44.9 Integration 008.1)."""
from collections import defaultdict
from datetime import datetime, timezone
from itertools import combinations
import math
import re
import unicodedata

from realcog.procedural_memory import canonical, identity

TEXT_RELATION = re.compile(r"(?:the )?([\w-]+) (bit|bites|contains|holds|is) (not )?(?:the )?([\w-]+)[.]?", re.I)

_PREDICATE_ALIASES = {"bit": "bite", "bites": "bite", "holds": "contains", "is": "state"}
_EXCLUSIVE_PREDICATES = frozenset({
    "state", "temperature", "pressure", "voltage", "current", "position", "level", "rpm", "flow", "humidity",
})
_MAX_ABS_DECIMAL = 1e12


def label(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 128:
        raise ValueError("expected a nonempty label of at most 128 characters")
    return unicodedata.normalize("NFC", value.strip()).casefold()


def scalar(value):
    if type(value) is float:
        if not math.isfinite(value) or abs(value) > _MAX_ABS_DECIMAL:
            raise ValueError("expected a bounded finite decimal")
        return 0.0 if value == 0.0 else value
    if type(value) not in (str, int, bool) or (isinstance(value, str) and len(value) > 128):
        raise ValueError("expected a bounded scalar")
    return value


def instant(value):
    if not isinstance(value, str) or "T" not in value:
        raise ValueError("event timestamp must include a time and timezone")
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if result.utcoffset() is None:
        raise ValueError("event timestamp must include a timezone")
    return result.astimezone(timezone.utc).isoformat()


def _canonical_event(value):
    if value is None:
        return None
    if isinstance(value, str):
        try:
            return instant(value)
        except ValueError:
            return value
    return value


def _norm_predicate(value):
    if isinstance(value, str) and value.strip():
        lbl = unicodedata.normalize("NFC", value.strip()).casefold()
        return _PREDICATE_ALIASES.get(lbl, lbl)
    return value


def parse(observations):
    parsed, rejected, event_identity_conflicts = [], [], []
    seen_event_meta = {}
    for item in observations:
        source_id = identity(item)
        try:
            if not isinstance(item, dict):
                raise ValueError("observation envelope required")
            label(item.get("source"))
            if "text" in item:
                text = item["text"]
                if not isinstance(text, str) or len(text) > 256:
                    raise ValueError("bounded relation text required")
                quantifier = re.fullmatch(r"(not )?all ([\w-]+) ([\w-]+)[.]?", text, re.I)
                relation = TEXT_RELATION.fullmatch(text)
                if quantifier:
                    negation, subject, predicate = quantifier.groups()
                    fields = (subject, predicate, "all", bool(negation))
                elif relation:
                    subject, predicate, negation, value = relation.groups()
                    fields = (subject, predicate, value, bool(negation))
                else:
                    raise ValueError("ambiguous or unsupported relation text")
            else:
                fields = (item.get("subject"), item.get("predicate"), item.get("value"), item.get("negated", False))
            subject, predicate, value, negated = fields
            value = scalar(value)
            if type(negated) is not bool or type(item.get("uncertain", False)) is not bool:
                raise ValueError("negation and uncertainty must be boolean")
            event_id = item.get("event_id")
            if event_id is not None and (not isinstance(event_id, str) or not event_id.strip()):
                raise ValueError("event_id must be a non-empty string when provided")
            scope_lbl = label(item.get("scope", "default"))
            if event_id is not None:
                norm_subj = label(subject) if isinstance(subject, str) and subject.strip() else subject
                norm_pred = _norm_predicate(predicate)
                norm_evt = _canonical_event(item.get("event"))
                meta = (norm_evt, norm_subj, norm_pred, scope_lbl)
                prev = seen_event_meta.get(event_id)
                if prev is not None:
                    prev_meta, prev_digest = prev
                    mismatched = [
                        fname for fname, a, b in zip(("event", "subject", "predicate", "scope"), prev_meta, meta)
                        if a != b
                    ]
                    if mismatched:
                        event_identity_conflicts.append({
                            "event_id": event_id,
                            "left": prev_digest,
                            "right": source_id,
                            "mismatched_fields": mismatched,
                            "reason": f"event_id_metadata_inconsistency: {event_id}",
                        })
                        raise ValueError(f"event_id_metadata_inconsistency: {event_id}")
                else:
                    seen_event_meta[event_id] = (meta, source_id)
            parsed.append({"subject": subject, "predicate": predicate, "value": value, "negated": negated,
                           "scope": scope_lbl, "event": item.get("event"), "event_id": event_id,
                           "arrival": item.get("arrival"), "source": item["source"], "digest": source_id,
                           "uncertain": item.get("uncertain", False)})
        except ValueError as exc:
            summary = {}
            if isinstance(item, dict):
                for k in ("subject", "predicate", "value", "event_id", "source"):
                    if k in item:
                        summary[k] = item.get(k)
            rejected.append({"digest": source_id, "reason": str(exc), "envelope": summary})
    out = {"accepted": parsed, "rejected": rejected}
    if event_identity_conflicts:
        out["event_identity_conflicts"] = event_identity_conflicts
    return out


def entities(rows):
    index, rejected = {}, []
    for row in rows:
        try:
            name = label(row["subject"])
            predicate = label(row["predicate"])
            value = label(row["value"]) if isinstance(row["value"], str) else row["value"]
        except ValueError as exc:
            rejected.append({"digest": row["digest"], "reason": str(exc)})
            continue
        entry = index.setdefault(name, {"spellings": [], "sources": []})
        if row["subject"] not in entry["spellings"]:
            entry["spellings"].append(row["subject"])
        entry["sources"].append(row["digest"])
        entry.setdefault("facts", []).append(dict(row, subject=name, predicate=predicate, value=value))
    return {"index": index, "rejected": rejected}


def relations(index):
    return [dict(row, predicate=_PREDICATE_ALIASES.get(row["predicate"], row["predicate"]))
            for entry in index.values() for row in entry["facts"]]


def compare(rows):
    def proposition(row):
        canon_ev = _canonical_event(row.get("canonical_event") or row.get("event"))
        return (row["subject"], row["predicate"], row["scope"], canon_ev, row.get("event_id"))
    return [{"left": a["digest"], "right": b["digest"], "same_scope": proposition(a) == proposition(b),
             "same_value": canonical(a["value"]) == canonical(b["value"]),
             "same_polarity": a["negated"] == b["negated"], "same_source": a["source"] == b["source"],
             "certain": not (a["uncertain"] or b["uncertain"]),
             "exclusive": a["predicate"] == b["predicate"] and a["predicate"] in _EXCLUSIVE_PREDICATES,
             "both_positive": not (a["negated"] or b["negated"])}
            for a, b in combinations(rows, 2)]


def temporal(rows):
    groups, missing = defaultdict(list), []
    for row in rows:
        try:
            key = instant(row["event"])
            norm_row = dict(row, canonical_event=key)
            groups[key].append(norm_row)
        except ValueError:
            missing.append(row["digest"])
    return {"groups": [{"instant": key, "rows": groups[key]} for key in sorted(groups)], "undated": missing}


def conflicts(pairs):
    return [row for row in pairs if row["certain"] and row["same_scope"] and
            ((row["same_value"] and not row["same_polarity"]) or
             (row["exclusive"] and row["both_positive"] and not row["same_value"]))]


def _evaluate_subgoal(sg, all_rows, all_contradictions, blocked):
    """Evaluate a single mandatory subgoal (Build 008.1 Repair 3)."""
    subj = sg.get("target_subject")
    pred = sg.get("target_predicate")
    scope = sg.get("target_scope")
    tval = sg.get("target_value")
    tts = sg.get("target_timestamp")
    expect_neg = bool(sg.get("expect_negated", False))
    req_type = sg.get("requested_result_type", "scalar_value")

    matched = list(all_rows or [])
    if subj:
        matched = [r for r in matched if isinstance(r.get("subject"), str) and r["subject"].casefold() == subj]
        if not matched:
            return {
                "subgoal_id": sg["subgoal_id"], "target_subject": subj, "target_predicate": pred,
                "target_scope": scope, "status": "ABSTAIN", "reason": "no_relevant_evidence_for_goal_subject",
                "support": [], "mandatory": bool(sg.get("mandatory", True)),
            }
    if pred:
        matched = [r for r in matched if _norm_predicate(r.get("predicate")) == pred]
        if not matched:
            return {
                "subgoal_id": sg["subgoal_id"], "target_subject": subj, "target_predicate": pred,
                "target_scope": scope, "status": "ABSTAIN", "reason": "no_relevant_evidence_for_goal_predicate",
                "support": [], "mandatory": bool(sg.get("mandatory", True)),
            }
    if scope:
        matched = [r for r in matched if str(r.get("scope", "default")).casefold() == scope]
        if not matched:
            return {
                "subgoal_id": sg["subgoal_id"], "target_subject": subj, "target_predicate": pred,
                "target_scope": scope, "status": "ABSTAIN", "reason": "no_relevant_evidence_for_goal_scope",
                "support": [], "mandatory": bool(sg.get("mandatory", True)),
            }

    if tts:
        canon_tts = _canonical_event(tts)
        matched = [r for r in matched if _canonical_event(r.get("canonical_event") or r.get("event")) == canon_tts]
        if not matched:
            return {
                "subgoal_id": sg["subgoal_id"], "target_subject": subj, "target_predicate": pred,
                "target_scope": scope, "status": "ABSTAIN", "reason": "no_relevant_evidence_for_goal_timestamp",
                "support": [], "mandatory": bool(sg.get("mandatory", True)),
            }
    if req_type == "boolean_polarity" and pred == "contains" and tval is not None:
        matched_val = [r for r in matched if isinstance(r.get("value"), str) and r["value"].casefold() == str(tval).casefold()]
        if matched_val:
            matched = matched_val
    matched_digests = {r["digest"] for r in matched}
    sg_conflicts = [
        c for c in (all_contradictions or [])
        if isinstance(c, dict) and (c.get("left") in matched_digests or c.get("right") in matched_digests)
    ]
    if sg_conflicts:
        return {
            "subgoal_id": sg["subgoal_id"], "target_subject": subj, "target_predicate": pred,
            "target_scope": scope, "status": "CONFLICT", "reason": "subgoal_conflict",
            "support": sg_conflicts, "mandatory": bool(sg.get("mandatory", True)),
        }
    if blocked or any(r.get("uncertain") for r in matched):
        return {
            "subgoal_id": sg["subgoal_id"], "target_subject": subj, "target_predicate": pred,
            "target_scope": scope, "status": "ABSTAIN", "reason": "unresolved evidence",
            "support": [], "mandatory": bool(sg.get("mandatory", True)),
        }

    values = {canonical([r["value"], r["negated"]]): [r["value"], r["negated"]] for r in matched}
    if len(values) != 1:
        return {
            "subgoal_id": sg["subgoal_id"], "target_subject": subj, "target_predicate": pred,
            "target_scope": scope, "status": "ABSTAIN", "reason": "multiple candidate conclusions",
            "support": [], "mandatory": bool(sg.get("mandatory", True)),
        }

    val, neg = next(iter(values.values()))
    res = {
        "subgoal_id": sg["subgoal_id"], "target_subject": subj, "target_predicate": pred,
        "target_scope": scope, "status": "SUPPORTED", "answer": val,
        "negated": neg, "polarity": "NEGATIVE" if neg else "POSITIVE",
        "support": [r["digest"] for r in matched], "mandatory": bool(sg.get("mandatory", True)),
    }
    if req_type == "boolean_polarity" and tval is not None:
        val_str = str(val).casefold()
        matches_tval = (val_str == str(tval).casefold())
        if expect_neg:
            res["truth_value"] = bool(neg) if matches_tval else True
        else:
            res["truth_value"] = (not neg) if matches_tval else False
        res["target_value"] = tval
        res["expect_negated"] = expect_neg
    return res


def sufficiency(rows, contradictions, blocked, goal_contract=None, rejected=None, event_identity_conflicts=None):
    if event_identity_conflicts:
        all_conflicts = list(contradictions or []) + list(event_identity_conflicts)
        return {
            "status": "CONFLICT",
            "support": all_conflicts,
            "reason": "event_id_metadata_inconsistency",
        }
    excluded_malformed = []
    if rejected:
        target_subjects = set()
        if isinstance(goal_contract, dict) and goal_contract.get("goal_bound"):
            if goal_contract.get("target_subject"):
                target_subjects.add(str(goal_contract["target_subject"]).casefold())
            for sg in (goal_contract.get("subgoals") or []):
                if sg.get("target_subject"):
                    target_subjects.add(str(sg["target_subject"]).casefold())
        relevant_rejected = []
        for rj in rejected:
            env_subj = (rj.get("envelope") or {}).get("subject") if isinstance(rj, dict) else None
            if target_subjects and isinstance(env_subj, str) and env_subj.strip() and env_subj.strip().casefold() not in target_subjects:
                excluded_malformed.append(rj)
            else:
                relevant_rejected.append(rj)
        if relevant_rejected:
            return {
                "status": "ABSTAIN",
                "support": [],
                "reason": "malformed_competing_evidence",
                "rejected_evidence": relevant_rejected,
            }

    # Repair 1: Never allow an unbound / ambiguous / unsupported goal to produce SUPPORTED
    if isinstance(goal_contract, dict) and goal_contract.get("goal_bound") is False:
        bstatus = goal_contract.get("binding_status", "UNSUPPORTED")
        if contradictions:
            return {"status": "CONFLICT", "support": contradictions}
        return {
            "status": "ABSTAIN",
            "support": [],
            "reason": f"unbound_goal:{bstatus.lower()}",
            "binding_status": bstatus,
            "missing_mandatory_fields": list(goal_contract.get("missing_mandatory_fields") or []),
        }

    # Repair 3: Compound Goals (explicit mandatory subgoals)
    if isinstance(goal_contract, dict) and goal_contract.get("subgoals"):
        subgoals = goal_contract["subgoals"]
        sg_results = [_evaluate_subgoal(sg, rows, contradictions, blocked) for sg in subgoals]
        conflicting = [r for r in sg_results if r["status"] == "CONFLICT"]
        if conflicting:
            all_sg_conflicts = [c for r in conflicting for c in r["support"]]
            return {
                "status": "CONFLICT",
                "support": all_sg_conflicts,
                "reason": "subgoal_conflict",
                "conflicting_subgoals": [r["subgoal_id"] for r in conflicting],
                "subgoal_results": sg_results,
            }
        missing_mandatory = [r for r in sg_results if r.get("mandatory") and r["status"] != "SUPPORTED"]
        if missing_mandatory:
            return {
                "status": "ABSTAIN",
                "support": [],
                "reason": "missing_mandatory_subgoal",
                "missing_subgoals": [r["subgoal_id"] for r in missing_mandatory],
                "subgoal_results": sg_results,
            }
        all_support = sorted({d for r in sg_results for d in r["support"]})
        if goal_contract.get("goal_type") == "compound_truth_query":
            op = goal_contract.get("compound_operator", "AND")
            truths = [bool(r.get("truth_value", False)) for r in sg_results]
            overall = all(truths) if op == "AND" else any(truths)
            return {
                "status": "SUPPORTED",
                "answer": overall,
                "truth_value": overall,
                "negated": not overall,
                "polarity": "POSITIVE" if overall else "NEGATIVE",
                "result_type": "compound_boolean",
                "subgoal_results": sg_results,
                "support": all_support,
            }
        # Compound attribute query: key by subject if distinct subjects, else by predicate
        subjects = [r["target_subject"] for r in sg_results]
        preds = [r["target_predicate"] for r in sg_results]
        if len(set(subjects)) == len(sg_results):
            ans_map = {r["target_subject"]: r["answer"] for r in sg_results}
        elif len(set(subjects)) == 1 and len(set(preds)) == len(sg_results):
            ans_map = {r["target_predicate"]: r["answer"] for r in sg_results}
        else:
            ans_map = {f"{r['target_subject']}.{r['target_predicate']}": r["answer"] for r in sg_results}
        return {
            "status": "SUPPORTED",
            "answer": ans_map,
            "negated": False,
            "polarity": "POSITIVE",
            "result_type": "compound_result",
            "subgoal_results": sg_results,
            "support": all_support,
        }

    scoped_rows = list(rows or [])
    excluded_evidence = []
    goal_type = None
    target_subject = None
    target_predicate = None
    target_scope = None
    target_value = None

    if isinstance(goal_contract, dict) and goal_contract.get("goal_bound"):
        goal_type = goal_contract.get("goal_type")
        target_subject = goal_contract.get("target_subject")
        target_predicate = goal_contract.get("target_predicate")
        target_scope = goal_contract.get("target_scope")
        target_value = goal_contract.get("target_value")

        if target_subject and scoped_rows:
            matched_subj, excl = [], []
            for r in scoped_rows:
                if isinstance(r.get("subject"), str) and r["subject"].casefold() == target_subject:
                    matched_subj.append(r)
                else:
                    excl.append({"digest": r["digest"], "reason": "subject_mismatch"})
            excluded_evidence.extend(excl)
            if not matched_subj:
                return {
                    "status": "ABSTAIN",
                    "support": [],
                    "reason": "no_relevant_evidence_for_goal_subject",
                    "goal_mismatch": {
                        "expected_subject": target_subject,
                        "observed_subjects": sorted({str(r.get("subject")) for r in scoped_rows}),
                    },
                    "excluded_evidence": excluded_evidence,
                }
            scoped_rows = matched_subj

        if target_predicate and scoped_rows:
            matched_pred, excl = [], []
            for r in scoped_rows:
                if _norm_predicate(r.get("predicate")) == target_predicate:
                    matched_pred.append(r)
                else:
                    excl.append({"digest": r["digest"], "reason": "predicate_mismatch"})
            excluded_evidence.extend(excl)
            if not matched_pred:
                return {
                    "status": "ABSTAIN",
                    "support": [],
                    "reason": "no_relevant_evidence_for_goal_predicate",
                    "goal_mismatch": {
                        "expected_predicate": target_predicate,
                        "observed_predicates": sorted({str(r.get("predicate")) for r in scoped_rows}),
                    },
                    "excluded_evidence": excluded_evidence,
                }
            scoped_rows = matched_pred

        # Repair 2: Scope Qualification
        if target_scope and scoped_rows:
            matched_scope, excl = [], []
            for r in scoped_rows:
                if str(r.get("scope", "default")).casefold() == target_scope:
                    matched_scope.append(r)
                else:
                    excl.append({"digest": r["digest"], "reason": "scope_mismatch"})
            excluded_evidence.extend(excl)
            if not matched_scope:
                return {
                    "status": "ABSTAIN",
                    "support": [],
                    "reason": "no_relevant_evidence_for_goal_scope",
                    "goal_mismatch": {
                        "expected_scope": target_scope,
                        "observed_scopes": sorted({str(r.get("scope", "default")) for r in scoped_rows}),
                    },
                    "excluded_evidence": excluded_evidence,
                }
            scoped_rows = matched_scope

        # Gemini's Build 44.9 (DEF-003): Explicit target_timestamp filtering
        target_timestamp = goal_contract.get("target_timestamp")
        if target_timestamp and scoped_rows:
            canon_tts = _canonical_event(target_timestamp)
            matched_ts, excl = [], []
            for r in scoped_rows:
                if _canonical_event(r.get("canonical_event") or r.get("event")) == canon_tts:
                    matched_ts.append(r)
                else:
                    excl.append({"digest": r["digest"], "reason": "timestamp_mismatch"})
            excluded_evidence.extend(excl)
            if not matched_ts:
                return {
                    "status": "ABSTAIN",
                    "support": [],
                    "reason": "no_relevant_evidence_for_goal_timestamp",
                    "goal_mismatch": {"expected_timestamp": canon_tts},
                    "excluded_evidence": excluded_evidence,
                }
            scoped_rows = matched_ts

        # Repair 4: Truth query on non-exclusive `contains` isolates target_value observations
        if goal_type == "truth_query" and target_predicate == "contains" and target_value and scoped_rows:
            matched_val, excl = [], []
            for r in scoped_rows:
                if isinstance(r.get("value"), str) and r["value"].casefold() == target_value:
                    matched_val.append(r)
                else:
                    excl.append({"digest": r["digest"], "reason": "non_target_value_in_truth_query"})
            if matched_val:
                excluded_evidence.extend(excl)
                scoped_rows = matched_val

    # Check contradictions scoped to the relevant rows (or all rows if unscoped)
    if contradictions:
        if target_subject or target_predicate or target_scope:
            scoped_digests = {r["digest"] for r in scoped_rows}
            relevant_contradictions = [
                c for c in contradictions
                if isinstance(c, dict) and (c.get("left") in scoped_digests or c.get("right") in scoped_digests)
            ]
        else:
            relevant_contradictions = contradictions
        if relevant_contradictions:
            return {"status": "CONFLICT", "support": relevant_contradictions}

    if blocked or not scoped_rows or any(row.get("uncertain") for row in scoped_rows):
        return {"status": "ABSTAIN", "support": [], "reason": "unresolved evidence"}

    if goal_type == "temporal_consistency":
        return {
            "status": "SUPPORTED",
            "answer": "temporally_consistent",
            "temporally_consistent": True,
            "contradiction": False,
            "negated": False,
            "polarity": "POSITIVE",
            "result_type": "temporal_consistency_assessment",
            "support": [row["digest"] for row in scoped_rows],
        }

    if goal_type == "contradiction_evaluation":
        return {
            "status": "SUPPORTED",
            "answer": False,
            "negated": False,
            "polarity": "POSITIVE",
            "contradiction": False,
            "result_type": "conflict_assessment",
            "support": [row["digest"] for row in scoped_rows],
        }

    if goal_type == "temporal_ordering":
        ordered_rows = sorted(
            scoped_rows,
            key=lambda r: (_canonical_event(r.get("canonical_event") or r.get("event")) or "", r.get("digest", "")),
        )
        ordered_items = [
            {
                "event": _canonical_event(r.get("canonical_event") or r.get("event")),
                "subject": r.get("subject"),
                "predicate": r.get("predicate"),
                "value": r.get("value"),
                "arrival": r.get("arrival"),
                "digest": r.get("digest"),
            }
            for r in ordered_rows
        ]
        return {
            "status": "SUPPORTED",
            "answer": [item["value"] for item in ordered_items],
            "negated": False,
            "polarity": "POSITIVE",
            "temporal_order": ordered_items,
            "result_type": "temporal_order",
            "support": [row["digest"] for row in ordered_rows],
        }

    values = {canonical([row["value"], row["negated"]]): [row["value"], row["negated"]] for row in scoped_rows}
    if len(values) != 1:
        grouped = defaultdict(list)
        for row in scoped_rows:
            gkey = (
                row.get("subject"),
                row.get("predicate"),
                row.get("scope", "default"),
                _canonical_event(row.get("canonical_event") or row.get("event")),
            )
            grouped[gkey].append(row)
        # R003 (D4/neg6): a case with candidate hypotheses asks which
        # candidate holds; a compound per-entity answer does not answer it,
        # so it falls through to "multiple candidate conclusions" (44.1.0).
        has_hypotheses = isinstance(goal_contract, dict) and bool(goal_contract.get("has_hypotheses"))
        if len(grouped) > 1 and goal_type in ("general_evaluation", "evidence_assessment") and not has_hypotheses:
            entity_results = []
            all_clean = True
            for (subj, pred, scp, ev), grows in sorted(grouped.items(), key=lambda x: str(x[0])):
                gvals = {canonical([r["value"], r["negated"]]): [r["value"], r["negated"]] for r in grows}
                if len(gvals) != 1:
                    all_clean = False
                    break
                val, neg = next(iter(gvals.values()))
                entity_results.append({
                    "subject": subj,
                    "predicate": pred,
                    "scope": scp,
                    "event": ev,
                    "value": val,
                    "negated": neg,
                    "polarity": "NEGATIVE" if neg else "POSITIVE",
                    "support": [r["digest"] for r in grows],
                })
            if all_clean and entity_results:
                return {
                    "status": "SUPPORTED",
                    "answer": {r["subject"]: r["value"] for r in entity_results},
                    "negated": False,
                    "polarity": "POSITIVE",
                    "entity_results": entity_results,
                    "result_type": "multi_entity_evaluation",
                    "support": [row["digest"] for row in scoped_rows],
                }
        return {"status": "ABSTAIN", "support": [], "reason": "multiple candidate conclusions"}

    value, negated = next(iter(values.values()))
    out = {
        "status": "SUPPORTED",
        "answer": value,
        "negated": negated,
        "polarity": "NEGATIVE" if negated else "POSITIVE",
        "support": [row["digest"] for row in scoped_rows],
    }
    if target_scope:
        out["scope"] = target_scope
    if excluded_evidence:
        out["excluded_evidence"] = excluded_evidence
    if goal_type == "truth_query":
        if target_value is not None and isinstance(value, str):
            out["truth_value"] = (not negated) if value.casefold() == target_value else False
        else:
            out["truth_value"] = not negated
        out["result_type"] = "boolean_polarity"
    return out


def infer(premises, rules):
    """Forward chaining over explicit positive and negative literals."""
    facts = set(premises)
    for _ in range(len(rules) + 1):
        derived = {rule["then"] for rule in rules if set(rule["if"]) <= facts}
        if derived <= facts:
            break
        facts.update(derived)
    contradiction = any(fact[1:] in facts for fact in facts if fact.startswith("!"))
    return {"facts": sorted(facts), "contradiction": contradiction}


def hypotheses(templates, facts):
    return {key: template["predicts"] for key, template in templates.items()
            if set(template.get("requires", [])) <= set(facts)}


def gaps(candidates, observed):
    partitions = {}
    if candidates:
        common = set.intersection(*(set(predictions) for predictions in candidates.values()))
        for feature in sorted(common - observed.keys()):
            counts = defaultdict(int)
            for predictions in candidates.values():
                counts[canonical(predictions[feature])] += 1
            if len(counts) > 1:
                partitions[feature] = sorted(counts.values())
    return partitions


def select(partitions, preference):
    if not partitions:
        return {"feature": None, "used_method": False}
    best = next((key for key, profile in partitions.items() if profile == preference), None)
    return {"feature": best if best is not None else min(partitions), "used_method": best is not None}


def evaluate_cause(candidates, observed):
    remaining = {key: predictions for key, predictions in candidates.items()
                 if all(feature not in predictions or canonical(predictions[feature]) == canonical(value)
                        for feature, value in observed.items())}
    return {"remaining": remaining, "basis": "prediction_consistency",
            "causation": "UNDETERMINED"}


def learn(history):
    improvements = [entry for entry in history if entry["after"] < entry["before"]]
    if not improvements:
        return None
    best = max(improvements, key=lambda entry: (entry["before"] - max(entry["profile"]),
                                                 entry["before"], entry["before"] - entry["after"]))
    return best["profile"]


def transfer(records, partitions):
    available = list(partitions.values())
    for record in records:
        if record["profile"] in available:
            return record
    return None


def request_clarification(rejections):
    """Turn rejection metadata into a deduplicated structured evidence request."""
    required = set()
    for result in rejections:
        reason = result["reason"]
        required.update(("subject", "predicate", "value") if "relation" in reason or "label" in reason
                        else ("source", "subject", "predicate", "value", "negated", "uncertain"))
    return {"request": "clarify_observation", "required_fields": sorted(required),
            "observation_ids": sorted({record["digest"] for record in rejections})}


def synthesize(decision, relevant, goal_contract=None, case_revision=None, uncertainty=None):
    """Group supporting or conflicting references by their presented source and preserve semantic payload."""
    if decision["status"] == "SUPPORTED":
        references = set(decision.get("support", []))
    elif decision["status"] == "CONFLICT":
        references = {
            pair[key]
            for pair in decision.get("support", [])
            if isinstance(pair, dict)
            for key in ("left", "right")
            if key in pair
        }
    else:
        references = set()
    groups = defaultdict(set)
    for row in relevant:
        if isinstance(row, dict) and row.get("digest") in references:
            groups[row["source"]].add(row["digest"])
    synthesized = {
        **decision,
        "presented_sources": {source: sorted(values) for source, values in sorted(groups.items())},
    }
    if "negated" in synthesized and "polarity" not in synthesized:
        synthesized["polarity"] = "NEGATIVE" if synthesized["negated"] else "POSITIVE"
    if case_revision is not None:
        synthesized["case_revision"] = case_revision
    if uncertainty is not None:
        synthesized["uncertainty"] = list(uncertainty)
    if references:
        synthesized["evidence_refs"] = sorted(references)
    if isinstance(goal_contract, dict):
        synthesized["goal_bound"] = bool(goal_contract.get("goal_bound"))
        synthesized["binding_status"] = goal_contract.get("binding_status")
        synthesized["goal_type"] = goal_contract.get("goal_type")
        synthesized["goal_digest"] = goal_contract.get("semantic_digest")
    return synthesized


OPERATIONS = {
    "L03": parse, "L04": entities, "L05": request_clarification, "L16": relations, "L17": compare,
    "L22": temporal, "L18": conflicts, "L31": sufficiency,
    "U06": infer, "U07": hypotheses, "U11": gaps, "U12": select,
    "U13": evaluate_cause, "U14": learn, "U15": transfer, "U16": synthesize,
}
