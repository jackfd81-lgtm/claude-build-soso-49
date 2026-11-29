"""GTML-EXPR-001 recursive expression + literal system, candidate v0.1."""
from dataclasses import dataclass
import json, re, shlex
from .gtml_core import GTMLError, parse_id

@dataclass(frozen=True)
class Expr: pass
@dataclass(frozen=True)
class Ref(Expr): value:str
@dataclass(frozen=True)
class Lit(Expr): datatype:str; value:object; unit:str|None=None
@dataclass(frozen=True)
class Call(Expr): name:str; args:tuple

ID_RE=re.compile(r'^(SID|OID|RID|LID|SRCID|VID|REPID):[^\s(),]+$')
NUM_RE=re.compile(r'^[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?$')
NAME_RE=re.compile(r'^[A-Z][A-Z0-9_]*$')

# Tokenizer keeps quoted strings and punctuation. [] literals are JSON arrays/objects via JSON(...).
TOK=re.compile(r'\s*(?:("(?:\\.|[^"\\])*")|([(),])|([^\s(),]+))')
def tokenize(s):
    out=[]; pos=0
    while pos < len(s):
        m=TOK.match(s,pos)
        if not m: raise GTMLError('EXPR_TOKEN_ERROR')
        q,p,w=m.groups(); out.append(q or p or w); pos=m.end()
    return out

class Parser:
    def __init__(self,toks): self.t=toks; self.i=0
    def peek(self): return self.t[self.i] if self.i<len(self.t) else None
    def pop(self):
        x=self.peek()
        if x is None: raise GTMLError('EXPR_UNEXPECTED_EOF')
        self.i+=1; return x
    def expr(self,depth=0):
        if depth>64: raise GTMLError('EXPR_DEPTH_LIMIT')
        x=self.pop()
        if x.startswith('"'):
            try:return Lit('STRING',json.loads(x))
            except: raise GTMLError('EXPR_STRING_ERROR')
        if ID_RE.match(x): parse_id(x); return Ref(x)
        if x in ('true','false'): return Lit('BOOLEAN',x=='true')
        if x=='null': return Lit('NULL',None)
        if NUM_RE.match(x): return Lit('NUMBER',float(x) if any(c in x for c in '.eE') else int(x))
        if NAME_RE.match(x) and self.peek()=='(':
            self.pop(); args=[]
            if self.peek()!=')':
                while True:
                    args.append(self.expr(depth+1))
                    if self.peek()==',': self.pop(); continue
                    break
            if self.pop()!=')': raise GTMLError('EXPR_EXPECTED_RPAREN')
            return Call(x,tuple(args))
        raise GTMLError('EXPR_INVALID_ATOM:'+x)

def parse_expr(s):
    p=Parser(tokenize(s)); e=p.expr()
    if p.peek() is not None: raise GTMLError('EXPR_TRAILING_INPUT')
    return e

def render_expr(e):
    if isinstance(e,Ref): return e.value
    if isinstance(e,Lit):
        if e.datatype=='STRING': return json.dumps(e.value,ensure_ascii=False)
        if e.datatype=='BOOLEAN': return 'true' if e.value else 'false'
        if e.datatype=='NULL': return 'null'
        if e.datatype=='NUMBER': return str(e.value)
        raise GTMLError('EXPR_UNKNOWN_LITERAL')
    if isinstance(e,Call): return e.name+'('+','.join(render_expr(a) for a in e.args)+')'
    raise GTMLError('EXPR_UNKNOWN_NODE')

def to_canonical(e):
    if isinstance(e,Ref): return {'kind':'ref','id':e.value}
    if isinstance(e,Lit): return {'kind':'literal','datatype':e.datatype,'value':e.value,'unit':e.unit}
    if isinstance(e,Call): return {'kind':'call','operator':e.name,'args':[to_canonical(a) for a in e.args]}
    raise GTMLError('EXPR_UNKNOWN_NODE')

def semantic_equal(a,b): return to_canonical(a)==to_canonical(b)
