"""GTML-TYPE-001 semantic type/operator/signature system, candidate v0.1."""
from dataclasses import dataclass, field
from typing import Optional
from .gtml_core import GTMLError
from .gtml_expr import Expr, Ref, Lit, Call

@dataclass(frozen=True)
class TypeSpec:
    name: str
    parent: Optional[str]=None
    dimension: Optional[str]=None

@dataclass(frozen=True)
class ArgSpec:
    role: str
    type_name: str
    variadic: bool=False
    optional: bool=False

@dataclass(frozen=True)
class Signature:
    operator: str
    args: tuple[ArgSpec,...]
    output: str
    ontology: str='GTML.CORE'
    overload: str=''

class TypeRegistry:
    def __init__(self):
        self.types={}
        self.signatures={}
        self.units={}
    def add_type(self,name,parent=None,dimension=None):
        if name in self.types: raise GTMLError('TYPE_DUPLICATE:'+name)
        if parent and parent not in self.types: raise GTMLError('TYPE_UNKNOWN_PARENT:'+parent)
        self.types[name]=TypeSpec(name,parent,dimension)
    def add_unit(self,symbol,dimension):
        if symbol in self.units and self.units[symbol]!=dimension: raise GTMLError('UNIT_CONFLICT:'+symbol)
        self.units[symbol]=dimension
    def add_signature(self,sig):
        if sig.output not in self.types: raise GTMLError('SIGNATURE_UNKNOWN_OUTPUT:'+sig.output)
        for a in sig.args:
            if a.type_name not in self.types: raise GTMLError('SIGNATURE_UNKNOWN_INPUT:'+a.type_name)
        self.signatures.setdefault(sig.operator,[]).append(sig)
    def compatible(self,actual,expected):
        if actual==expected: return True
        cur=self.types.get(actual)
        seen=set()
        while cur and cur.parent and cur.name not in seen:
            seen.add(cur.name)
            if cur.parent==expected: return True
            cur=self.types.get(cur.parent)
        return False

CORE=TypeRegistry()
for n,p,d in [
 ('ANY',None,None),('SEMANTIC','ANY',None),('ENTITY','SEMANTIC',None),('PROPOSITION','SEMANTIC',None),
 ('RELATION','SEMANTIC',None),('COLLECTION','SEMANTIC',None),('INVESTIGATION','SEMANTIC',None),
 ('REFERENCE','ANY',None),('SOURCE','ANY',None),('OBSERVATION','ANY',None),
 ('LITERAL','ANY',None),('STRING','LITERAL',None),('BOOLEAN','LITERAL',None),('NULL','LITERAL',None),
 ('NUMBER','LITERAL',None),('QUANTITY','LITERAL',None),('LENGTH','QUANTITY','length'),('TIME','QUANTITY','time'),
 ('SPEED','QUANTITY','speed'),('DIMENSIONLESS','QUANTITY','dimensionless')]: CORE.add_type(n,p,d)
for u,d in [('m','length'),('km','length'),('s','time'),('ms','time'),('m/s','speed'),('km/h','speed'),('1','dimensionless')]: CORE.add_unit(u,d)

# Reference identity classes have semantic types but are not coercible to each other.
REF_TYPES={'SID':'SEMANTIC','RID':'REFERENCE','SRCID':'SOURCE','OID':'OBSERVATION','LID':'SEMANTIC','VID':'SEMANTIC','REPID':'SEMANTIC'}

def expr_type(e, registry=CORE):
    if isinstance(e,Ref): return REF_TYPES.get(e.value.split(':',1)[0],'SEMANTIC')
    if isinstance(e,Lit):
        if e.unit:
            dim=registry.units.get(e.unit)
            if not dim: raise GTMLError('UNKNOWN_UNIT:'+e.unit)
            for t in registry.types.values():
                if t.dimension==dim and t.parent=='QUANTITY': return t.name
            return 'QUANTITY'
        return e.datatype
    if isinstance(e,Call): return validate_call(e,registry).output
    raise GTMLError('TYPE_UNKNOWN_EXPR')

def _arity_match(sig,n):
    fixed=sum(not a.variadic and not a.optional for a in sig.args)
    optional=sum(a.optional for a in sig.args)
    variadic=next((a for a in sig.args if a.variadic),None)
    if variadic: return n>=fixed+1
    return fixed <= n <= fixed+optional

def _arg_specs(sig,n):
    out=[]
    for a in sig.args:
        if a.variadic:
            out.extend([a]*(n-len(out)))
        elif len(out)<n: out.append(a)
    return out

def validate_call(call, registry=CORE):
    candidates=registry.signatures.get(call.name)
    if not candidates: raise GTMLError('UNKNOWN_OPERATOR:'+call.name)
    arity=[s for s in candidates if _arity_match(s,len(call.args))]
    if not arity: raise GTMLError('ARITY_MISMATCH:'+call.name)
    matches=[]; errors=[]
    for sig in arity:
        ok=True
        for i,(arg,spec) in enumerate(zip(call.args,_arg_specs(sig,len(call.args)))):
            actual=expr_type(arg,registry)
            if not registry.compatible(actual,spec.type_name):
                ok=False; errors.append(f'{i}:{spec.role}:{actual}!={spec.type_name}')
                break
        if ok: matches.append(sig)
    if not matches: raise GTMLError('TYPE_MISMATCH:'+call.name+':'+('|'.join(errors)))
    if len(matches)>1:
        # Exact-match specificity resolves overloads; no implicit coercion/ranking by conversions.
        scored=[]
        for sig in matches:
            score=sum(expr_type(a,registry)==sp.type_name for a,sp in zip(call.args,_arg_specs(sig,len(call.args))))
            scored.append((score,sig))
        best=max(x[0] for x in scored); winners=[s for sc,s in scored if sc==best]
        if len(winners)!=1: raise GTMLError('AMBIGUOUS_OVERLOAD:'+call.name)
        return winners[0]
    return matches[0]

def validate_expr(e, registry=CORE):
    if isinstance(e,Call):
        for a in e.args: validate_expr(a,registry)
        validate_call(e,registry)
    elif isinstance(e,Lit) and e.unit:
        if e.datatype!='NUMBER': raise GTMLError('UNIT_REQUIRES_NUMBER')
        if e.unit not in registry.units: raise GTMLError('UNKNOWN_UNIT:'+e.unit)
    elif not isinstance(e,(Ref,Lit)): raise GTMLError('TYPE_UNKNOWN_EXPR')
    return expr_type(e,registry)

def ontology_registry():
    r=TypeRegistry()
    for t in CORE.types.values(): r.add_type(t.name,t.parent,t.dimension)
    r.units.update(CORE.units)
    for op,sigs in CORE.signatures.items(): r.signatures[op]=list(sigs)
    return r

def register_operator(registry, operator, args, output, ontology):
    if ontology=='GTML.CORE': raise GTMLError('ONTOLOGY_NAMESPACE_REQUIRED')
    if not operator.startswith(ontology.replace('.','_')+'_'):
        raise GTMLError('ONTOLOGY_OPERATOR_NAMESPACE')
    registry.add_signature(Signature(operator,tuple(args),output,ontology))

# Core signatures. Overload is explicit and finite.
CORE.add_signature(Signature('PAIR',(ArgSpec('left','SEMANTIC'),ArgSpec('right','SEMANTIC')),'COLLECTION',overload='semantic-pair'))
CORE.add_signature(Signature('PAIR',(ArgSpec('left','NUMBER'),ArgSpec('right','NUMBER')),'COLLECTION',overload='numeric-pair'))
CORE.add_signature(Signature('CAUSES',(ArgSpec('cause','SEMANTIC'),ArgSpec('effect','SEMANTIC')),'RELATION'))
CORE.add_signature(Signature('ASSOCIATED_WITH',(ArgSpec('member','SEMANTIC',variadic=True),),'RELATION'))
CORE.add_signature(Signature('VALUE',(ArgSpec('value','NUMBER'),),'NUMBER'))
CORE.add_signature(Signature('UNIT',(ArgSpec('symbol','STRING'),),'STRING'))
CORE.add_signature(Signature('MEASURE',(ArgSpec('subject','SEMANTIC'),ArgSpec('value','NUMBER'),ArgSpec('unit','STRING')),'PROPOSITION'))
CORE.add_signature(Signature('NOT',(ArgSpec('value','BOOLEAN'),),'BOOLEAN'))
CORE.add_signature(Signature('IF',(ArgSpec('condition','BOOLEAN'),ArgSpec('then','SEMANTIC'),ArgSpec('else','SEMANTIC')),'SEMANTIC'))
