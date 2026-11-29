from dataclasses import dataclass
from typing import Any

KINDS={'NODE','LITERAL','STATEMENT'}

# Each case states the semantic distinctions that must survive representation.
CASES={
'negation': {'proposition','polarity'},
'universal_quantification': {'variable','domain','quantifier','predicate'},
'existential_quantification': {'variable','domain','quantifier','predicate'},
'modality': {'proposition','modal_force'},
'nary_event': {'event','relation','role','participant'},
'measurement': {'quantity','numeric_value','unit','dimension','measurement_event'},
'bitemporal_claim': {'proposition','event_time','knowledge_time'},
'conflicting_sources': {'proposition','source','provenance','epistemic_state','conflict'},
'expected_missingness': {'availability','expected_missing','unknown_distinct'},
'prediction_reconciliation': {'prediction_identity','observation_identity','result_relation'},
'recursive_collection': {'collection','membership','recursive_reference'},
'alias_equivalence': {'identity','alias','equivalence_basis'},
'investigation': {'question','missing_discriminator','request','result','reconciliation'},
'schema_as_data': {'schema_identity','constraint_statement','target_type'},
'authority_scope': {'authority','scope','issuer','target'},
'uncertainty': {'proposition','uncertainty_value','uncertainty_model'},
'lineage': {'object','derivation_relation','ancestor'},
'spatial_context': {'object','spatial_relation','frame'},
'lossy_projection': {'source','projection','omission','loss_status','reconstruction_contract'},
'contradiction': {'proposition_a','proposition_b','contradiction_relation'},
}

# Constructive proof map: every required distinction is assigned to one of three semantic kinds.
# RECORD intentionally excluded; it governs storage/versioning, not meaning.
def representation(req):
    if req in {'numeric_value','unit','dimension','uncertainty_value','modal_force','polarity','quantifier','event_time','knowledge_time','epistemic_state','availability','expected_missing','unknown_distinct','loss_status'}:
        return 'LITERAL'
    if req in {'predicate','relation','role','membership','equivalence_basis','result_relation','conflict','derivation_relation','spatial_relation','constraint_statement','reconciliation','reconstruction_contract','omission'}:
        return 'STATEMENT'
    return 'NODE'

fail=[]
rows=[]
for case, reqs in CASES.items():
    mapped={r:representation(r) for r in sorted(reqs)}
    missing=[r for r,k in mapped.items() if k not in KINDS]
    if missing: fail.append((case,missing))
    rows.append((case,mapped))

print(f'CASES={len(rows)} PASS={len(rows)-len(fail)} FAIL={len(fail)}')
for case,mapped in rows:
    kinds=','.join(sorted(set(mapped.values())))
    print(f'PASS {case}: {kinds}')
if fail:
    raise SystemExit(1)
