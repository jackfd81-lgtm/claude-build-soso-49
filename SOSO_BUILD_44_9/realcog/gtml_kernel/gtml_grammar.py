"""GTML-GRAMMAR-001 native surface grammar, v0.1 candidate.
Maps native GTML syntax to the existing GTML Core semantic authority.
"""
import re, shlex, json
from .gtml_core import construct, validate, semantic_equivalent, GTMLError, parse_id, INFO, EPISTEMIC, REL_FAMILIES

HEAD = re.compile(r'^@(ASSERT|RELATE|GROUP|BIND|INVESTIGATE)\s+SID:([^\s]+)(?:\s+(.*))?$')
QUAL = re.compile(r'^:([A-Z_]+)(?:\s+(.*))?$')

ALLOWED_QUALIFIERS = {
    'EPISTEMIC','SOURCE','OBSERVATION','REFERENCE','EVENT_TIME','KNOWLEDGE_TIME',
    'EXECUTION','DETECTION','REVIEW','AVAILABILITY','DISPOSITION','KNOWLEDGE',
    'SPATIAL','CONTEXT','AUTHORITY','UNCERTAINTY','STATUS','SCOPE','REQUIRES','CANDIDATE'
}

def _tokens(s):
    try: return shlex.split(s or '', posix=True)
    except ValueError as e: raise GTMLError('GRAMMAR_QUOTE_ERROR') from e

def _scalar(s):
    s=(s or '').strip()
    if not s: return None
    if s.startswith('"'):
        try: return json.loads(s)
        except Exception as e: raise GTMLError('GRAMMAR_LITERAL_ERROR') from e
    return s

def parse_native(text):
    lines=[]
    for raw in text.splitlines():
        stripped=raw.strip()
        if not stripped or stripped.startswith('#'): continue
        lines.append(stripped)
    if not lines: raise GTMLError('GRAMMAR_EMPTY')
    m=HEAD.match(lines[0])
    if not m: raise GTMLError('GRAMMAR_HEAD_ERROR')
    ctor, oid, tail=m.group(1),m.group(2),m.group(3) or ''
    q={}
    for line in lines[1:]:
        qm=QUAL.match(line)
        if not qm: raise GTMLError('GRAMMAR_QUALIFIER_ERROR')
        key,val=qm.group(1),qm.group(2) or ''
        if key not in ALLOWED_QUALIFIERS: raise GTMLError('GRAMMAR_UNKNOWN_QUALIFIER:'+key)
        if key in q and key not in {'REQUIRES','CANDIDATE'}: raise GTMLError('GRAMMAR_DUPLICATE_QUALIFIER:'+key)
        if key in {'REQUIRES','CANDIDATE'}: q.setdefault(key,[]).append(_scalar(val))
        else: q[key]=_scalar(val)
    ast={'constructor':ctor,'id':oid,'qualifiers':q}
    toks=_tokens(tail)
    if ctor=='ASSERT':
        if len(toks)!=3: raise GTMLError('GRAMMAR_ASSERT_ARITY')
        ast.update(subject=toks[0],predicate=toks[1],object=toks[2])
    elif ctor=='RELATE':
        if len(toks)<4: raise GTMLError('GRAMMAR_RELATE_ARITY')
        ast.update(family=toks[0],relation_type=toks[1],participants=toks[2:])
    elif ctor in {'GROUP','BIND'}:
        if len(toks)<1: raise GTMLError('GRAMMAR_MEMBER_ARITY')
        ast['members']=toks
    elif ctor=='INVESTIGATE':
        if not tail.strip(): raise GTMLError('GRAMMAR_INVESTIGATE_QUESTION')
        ast['question']=_scalar(tail)
    return ast

def _validate_ref(x, expected=None):
    if not isinstance(x,str): raise GTMLError('GRAMMAR_EXPECTED_ID')
    parse_id(x, expected)

def compile_native(ast):
    c=ast['constructor']; q=ast['qualifiers']; oid=ast['id']
    mode=q.get('EPISTEMIC', 'UNRESOLVED' if c=='INVESTIGATE' else 'ASSERTED')
    if mode not in EPISTEMIC: raise GTMLError('INVALID_EPISTEMIC_MODE')
    prov=[]
    if 'SOURCE' in q:
        _validate_ref(q['SOURCE'],'SRCID'); p={'source_id':q['SOURCE']}
        if 'OBSERVATION' in q: _validate_ref(q['OBSERVATION'],'OID'); p['observation_id']=q['OBSERVATION']
        if 'REFERENCE' in q: _validate_ref(q['REFERENCE'],'RID'); p['reference_id']=q['REFERENCE']
        prov=[p]
    elif 'OBSERVATION' in q or 'REFERENCE' in q:
        raise GTMLError('GRAMMAR_PROVENANCE_SOURCE_REQUIRED')
    if c=='ASSERT':
        _validate_ref(ast['subject']); _validate_ref(ast['object'])
        o=construct('ASSERT',{'id':oid,'subject':ast['subject'],'predicate':ast['predicate'],'object':ast['object'],'mode':mode,'provenance':prov})
    elif c=='RELATE':
        if ast['family'] not in REL_FAMILIES: raise GTMLError('UNKNOWN_RELATION_TYPE')
        for x in ast['participants']: _validate_ref(x)
        o=construct('RELATE',{'id':oid,'family':ast['family'],'type':ast['relation_type'],'participants':ast['participants'],'mode':mode})
        o['provenance']=prov
    elif c=='GROUP':
        for x in ast['members']: _validate_ref(x)
        o=construct('GROUP',{'id':oid,'members':ast['members']}); o['epistemic']['mode']=mode; o['provenance']=prov
    elif c=='BIND':
        for x in ast['members']: _validate_ref(x,'SID')
        o=construct('BIND',{'id':oid,'components':ast['members']}); o['epistemic']['mode']=mode; o['provenance']=prov
    elif c=='INVESTIGATE':
        o=construct('INVESTIGATE',{'id':oid,'question':ast['question'],'scope':q.get('SCOPE'),'candidate_set':q.get('CANDIDATE',[]),'unresolved_requirements':q.get('REQUIRES',[]),'status':q.get('STATUS','OPEN')}); o['epistemic']['mode']=mode; o['provenance']=prov
        o['provenance']=prov
    else: raise GTMLError('UNKNOWN_CONSTRUCTOR')

    # Orthogonal state overrides
    axismap={'EXECUTION':'execution','DETECTION':'detection','REVIEW':'review','AVAILABILITY':'availability','DISPOSITION':'disposition','KNOWLEDGE':'knowledge'}
    for surf,axis in axismap.items():
        if surf in q:
            if q[surf] not in INFO[axis]: raise GTMLError('INVALID_INFORMATION_STATE:'+axis)
            o['epistemic']['information_state'][axis]=q[surf]
    if 'EVENT_TIME' in q: o['temporal']['event_time']=q['EVENT_TIME']
    if 'KNOWLEDGE_TIME' in q: o['temporal']['knowledge_time']=q['KNOWLEDGE_TIME']
    if 'SPATIAL' in q: o['context']['spatial']=q['SPATIAL']
    if 'CONTEXT' in q: o['context']['semantic']=q['CONTEXT']
    if 'AUTHORITY' in q:
        # v0.1 native grammar cannot promote authority; only explicit ZERO accepted.
        if q['AUTHORITY']!='ZERO': raise GTMLError('AUTHORITY_PROMOTION')
        o['authority']['class']='ZERO'
    if 'UNCERTAINTY' in q: o['uncertainty']['state']=q['UNCERTAINTY']
    validate(o)
    return o

def parse_compile(text): return compile_native(parse_native(text))

def _quote(x):
    if isinstance(x, str):
        if x == '' or x.startswith(':') or any(ch.isspace() or ch in '"\\' for ch in x):
            return json.dumps(x, ensure_ascii=False)
        return x
    return str(x)

def render_native(ast):
    c=ast['constructor']; sid='SID:'+ast['id']
    if c=='ASSERT': head=f'@ASSERT {sid} {ast["subject"]} {ast["predicate"]} {ast["object"]}'
    elif c=='RELATE': head=f'@RELATE {sid} {ast["family"]} {ast["relation_type"]} '+' '.join(ast['participants'])
    elif c=='GROUP': head=f'@GROUP {sid} '+' '.join(ast['members'])
    elif c=='BIND': head=f'@BIND {sid} '+' '.join(ast['members'])
    else: head=f'@INVESTIGATE {sid} {_quote(ast["question"])}'
    order=['EPISTEMIC','SOURCE','OBSERVATION','REFERENCE','EVENT_TIME','KNOWLEDGE_TIME','EXECUTION','DETECTION','REVIEW','AVAILABILITY','DISPOSITION','KNOWLEDGE','SPATIAL','CONTEXT','AUTHORITY','UNCERTAINTY','STATUS','SCOPE']
    lines=[head]
    for k in order:
        if k in ast['qualifiers']: lines.append(f':{k} {_quote(ast["qualifiers"][k])}')
    for k in ('CANDIDATE','REQUIRES'):
        for v in ast['qualifiers'].get(k,[]): lines.append(f':{k} {_quote(v)}')
    return '\n'.join(lines)
