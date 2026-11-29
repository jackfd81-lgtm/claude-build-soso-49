import json, hashlib, re, copy, random, string

class GTMLError(Exception): pass
ID_CLASSES={'SID','OID','RID','LID','SRCID','VID','REPID'}
EPISTEMIC={'OBSERVED','ASSERTED','INTERPRETED','PREDICTED','INFERRED','HYPOTHESIZED','DISPUTED','CONTRADICTED','UNKNOWN','UNRESOLVED'}
REL_FAMILIES={'SEMANTIC','SPATIAL','TEMPORAL','CAUSAL','MEASUREMENT','EPISTEMIC','PROVENANCE','LINEAGE','CONSTRUCTION','REFERENCE','LIFECYCLE','VERIFICATION','INVESTIGATION','NAVIGATION'}
INFO={
'execution':{'PERFORMED','NOT_PERFORMED','NOT_APPLICABLE','UNKNOWN'},
'detection':{'DETECTED','NOT_DETECTED','INDETERMINATE','NOT_TESTED','NOT_APPLICABLE'},
'review':{'REVIEWED','UNREVIEWED','PARTIALLY_REVIEWED','NOT_APPLICABLE'},
'availability':{'PRESENT','MISSING','UNAVAILABLE','RESTRICTED','EXPECTED_MISSING','UNKNOWN'},
'disposition':{'PASS','DROP','HOLD','REJECT','NONE','UNKNOWN'},
'knowledge':{'KNOWN','UNKNOWN','UNRESOLVED','DISPUTED'}}
PAT=re.compile(r'^\s*(ASSERT|RELATE|GROUP|BIND|INVESTIGATE)\s*(\{.*\})\s*$',re.S)

def canonical(x): return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
def commitment(x): return hashlib.sha256(canonical(x).encode()).hexdigest()
def parse_id(x, expected=None):
    if not isinstance(x,str) or ':' not in x: raise GTMLError('INVALID_IDENTITY')
    c,v=x.split(':',1)
    if c not in ID_CLASSES: raise GTMLError('INVALID_IDENTITY_CLASS')
    if not v: raise GTMLError('EMPTY_IDENTITY')
    if expected and c!=expected: raise GTMLError(f'IDENTITY_CLASS_MISMATCH:{expected}:{c}')
    return c,v

def default_info(): return {'execution':'PERFORMED','detection':'NOT_APPLICABLE','review':'UNREVIEWED','availability':'PRESENT','disposition':'NONE','knowledge':'KNOWN'}
def make_obj(sid,cls,content,mode='ASSERTED',info=None,provenance=None,lineage=None,kt='2026-10-01T00:00:00Z'):
    return {'schema':'GTML-CORE','schema_version':'0.1','object_id':'SID:'+sid,'object_class':cls,'content':content,
    'epistemic':{'mode':mode,'information_state':copy.deepcopy(info or default_info())},
    'temporal':{'event_time':None,'knowledge_time':kt},'context':{'spatial':None,'semantic':None},
    'provenance':copy.deepcopy(provenance or []),'lineage':copy.deepcopy(lineage or []),
    'authority':{'class':'ZERO','basis':None},'uncertainty':{'state':'NONE_DECLARED','bounds':None,'unresolved_discriminators':[]}}

def validate(o):
    req={'schema','schema_version','object_id','object_class','content','epistemic','temporal','context','provenance','lineage','authority','uncertainty'}
    if set(o)!=req: raise GTMLError('SCHEMA_FIELDS_MISMATCH')
    parse_id(o['object_id'],'SID')
    if o['epistemic']['mode'] not in EPISTEMIC: raise GTMLError('INVALID_EPISTEMIC_MODE')
    ist=o['epistemic']['information_state']
    if set(ist)!=set(INFO): raise GTMLError('INFORMATION_AXES_MISMATCH')
    for k,v in ist.items():
        if v not in INFO[k]: raise GTMLError('INVALID_INFORMATION_STATE:'+k)
    if 'knowledge_time' not in o['temporal']: raise GTMLError('MISSING_KNOWLEDGE_TIME')
    if not isinstance(o['provenance'],list) or not isinstance(o['lineage'],list): raise GTMLError('INVALID_LIST_FIELD')
    for p in o['provenance']:
        if 'source_id' in p: parse_id(p['source_id'],'SRCID')
        if 'observation_id' in p and p['observation_id'] is not None: parse_id(p['observation_id'],'OID')
        if 'reference_id' in p and p['reference_id'] is not None: parse_id(p['reference_id'],'RID')
    for l in o['lineage']:
        parse_id(l['lineage_id'],'LID'); parse_id(l['parent_id'],'SID')
    return True

def parse(text):
    m=PAT.match(text)
    if not m: raise GTMLError('PARSE_ERROR')
    try: p=json.loads(m.group(2))
    except Exception as e: raise GTMLError('PARSE_ERROR_JSON') from e
    return {'constructor':m.group(1),'payload':p}
def render(ast): return ast['constructor']+canonical(ast['payload'])

def construct(c,a):
    if c=='GROUP': return make_obj(a['id'],'Collection',{'members':a['members']})
    if c=='BIND':
        lin=[{'lineage_id':f'LID:{a["id"]}:{i}','parent_id':p,'operation':'BIND','rule_id':'GTML-CC-001','rule_version':'0.1','inherited_scope':'DECLARED'} for i,p in enumerate(a['components'])]
        return make_obj(a['id'],'Composite',{'components':a['components']},lineage=lin)
    if c=='RELATE':
        if a['family'] not in REL_FAMILIES: raise GTMLError('UNKNOWN_RELATION_TYPE')
        return make_obj(a['id'],'Relation',{'family':a['family'],'type':a['type'],'participants':a['participants']},a.get('mode','ASSERTED'))
    if c=='ASSERT': return make_obj(a['id'],'Proposition',{'subject':a['subject'],'predicate':a['predicate'],'object':a['object']},a.get('mode','ASSERTED'),provenance=a.get('provenance'))
    if c=='INVESTIGATE': return make_obj(a['id'],'Investigation',{'question':a['question'],'scope':a.get('scope'),'candidate_set':a.get('candidate_set',[]),'unresolved_requirements':a.get('unresolved_requirements',[]),'status':a.get('status','OPEN')},'UNRESOLVED')
    raise GTMLError('UNKNOWN_CONSTRUCTOR')

def semantic_projection(o):
    return {k:o[k] for k in ('object_class','content','epistemic','temporal','context','provenance','lineage','authority','uncertainty')}
def semantic_equivalent(a,b): return canonical(semantic_projection(a))==canonical(semantic_projection(b))
def encode(o): validate(o); return canonical(o).encode('utf-8')
def decode(b):
    o=json.loads(b.decode('utf-8')); validate(o); return o
