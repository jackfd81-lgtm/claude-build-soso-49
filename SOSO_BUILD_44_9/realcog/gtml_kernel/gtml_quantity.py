from dataclasses import dataclass
from decimal import Decimal, getcontext
from typing import Optional
from .gtml_core import GTMLError
getcontext().prec=50
@dataclass(frozen=True)
class Dimension:
 L:int=0; M:int=0; T:int=0; I:int=0; Th:int=0; N:int=0; J:int=0
 def tup(self): return (self.L,self.M,self.T,self.I,self.Th,self.N,self.J)
 def __mul__(self,o): return Dimension(*(a+b for a,b in zip(self.tup(),o.tup())))
 def __truediv__(self,o): return Dimension(*(a-b for a,b in zip(self.tup(),o.tup())))
 def __pow__(self,p): return Dimension(*(a*p for a in self.tup()))
D0=Dimension(); LENGTH=Dimension(L=1); MASS=Dimension(M=1); TIME=Dimension(T=1); TEMP=Dimension(Th=1)
AREA=LENGTH**2; SPEED=LENGTH/TIME; ACCEL=LENGTH/(TIME**2); FORCE=MASS*ACCEL; PRESSURE=FORCE/AREA
@dataclass(frozen=True)
class Unit:
 symbol:str; dim:Dimension; scale:Decimal=Decimal('1'); offset:Decimal=Decimal('0'); affine:bool=False
UNITS={}
def unit(s,d,scale='1',offset='0',affine=False): UNITS[s]=Unit(s,d,Decimal(scale),Decimal(offset),affine)
for a in [('1',D0),('m',LENGTH),('km',LENGTH,'1000'),('cm',LENGTH,'.01'),('s',TIME),('ms',TIME,'.001'),('h',TIME,'3600'),('kg',MASS),('g',MASS,'.001'),('K',TEMP),('degC',TEMP,'1','273.15',True),('m/s',SPEED),('km/h',SPEED,str(Decimal(1000)/Decimal(3600))),('m/s^2',ACCEL),('N',FORCE),('Pa',PRESSURE)]: unit(*a)
def U(s):
 if s not in UNITS: raise GTMLError('UNKNOWN_UNIT:'+s)
 return UNITS[s]
def D(x): return x if isinstance(x,Decimal) else Decimal(str(x))
@dataclass(frozen=True)
class Uncertainty:
 kind:str='NONE'; value:Optional[Decimal]=None; unit:Optional[str]=None
 def __post_init__(self):
  if self.kind not in {'NONE','ABSOLUTE','RELATIVE'}: raise GTMLError('UNCERTAINTY_KIND')
  if self.kind=='NONE' and self.value is not None: raise GTMLError('UNCERTAINTY_NONE_VALUE')
  if self.kind!='NONE' and (self.value is None or self.value<0): raise GTMLError('UNCERTAINTY_VALUE')
  if self.kind=='RELATIVE' and self.unit: raise GTMLError('RELATIVE_UNCERTAINTY_UNIT')
@dataclass(frozen=True)
class Quantity:
 value:Decimal; unit:str; uncertainty:Uncertainty=Uncertainty()
 def __post_init__(self): U(self.unit)
 @property
 def dim(self): return U(self.unit).dim
@dataclass(frozen=True)
class Measurement:
 subject:str; quantity:Quantity; source_id:Optional[str]=None; observation_id:Optional[str]=None

def canonical(q):
 u=U(q.unit); return q.value*u.scale+u.offset
def compatible(a,b): return U(a).dim==U(b).dim
def convert(q,target):
 s,t=U(q.unit),U(target)
 if s.dim!=t.dim: raise GTMLError('DIMENSION_MISMATCH')
 v=(canonical(q)-t.offset)/t.scale; z=q.uncertainty
 if z.kind=='ABSOLUTE':
  zu=U(z.unit or q.unit)
  if zu.dim!=s.dim: raise GTMLError('UNCERTAINTY_DIMENSION_MISMATCH')
  z=Uncertainty('ABSOLUTE',z.value*zu.scale/t.scale,target)
 return Quantity(v,target,z)
def unc_add(a,b,target):
 total=D(0)
 for q in (a,b):
  z=q.uncertainty
  if z.kind=='ABSOLUTE': total+=convert(Quantity(z.value,z.unit or q.unit),target).value.copy_abs()
  elif z.kind=='RELATIVE': total+=(q.value*z.value).copy_abs()
 return Uncertainty() if total==0 else Uncertainty('ABSOLUTE',total,target)
def add(a,b,target=None):
 if a.dim!=b.dim: raise GTMLError('DIMENSION_MISMATCH')
 target=target or a.unit; x,y=convert(a,target),convert(b,target)
 return Quantity(x.value+y.value,target,unc_add(x,y,target))
def sub(a,b,target=None):
 if a.dim!=b.dim: raise GTMLError('DIMENSION_MISMATCH')
 target=target or a.unit; x,y=convert(a,target),convert(b,target)
 return Quantity(x.value-y.value,target,unc_add(x,y,target))
def reject_affine(q):
 if U(q.unit).affine: raise GTMLError('AFFINE_UNIT_MULTIPLICATION')
def symbol(dim):
 known={D0:'1',LENGTH:'m',TIME:'s',MASS:'kg',SPEED:'m/s',ACCEL:'m/s^2',FORCE:'N',PRESSURE:'Pa'}
 if dim in known:return known[dim]
 s='dim['+','.join(map(str,dim.tup()))+']'
 if s not in UNITS: unit(s,dim)
 return s
def rel_unc(a,b):
 r=D(0)
 for q in (a,b):
  z=q.uncertainty
  if z.kind=='RELATIVE':r+=z.value
  elif z.kind=='ABSOLUTE':
   if q.value==0: raise GTMLError('UNCERTAINTY_RELATIVE_UNDEFINED_AT_ZERO')
   r+=(convert(Quantity(z.value,z.unit or q.unit),q.unit).value/q.value).copy_abs()
 return Uncertainty() if r==0 else Uncertainty('RELATIVE',r)
def mul(a,b):
 reject_affine(a);reject_affine(b); return Quantity(canonical(a)*canonical(b),symbol(a.dim*b.dim),rel_unc(a,b))
def div(a,b):
 reject_affine(a);reject_affine(b)
 if canonical(b)==0: raise GTMLError('DIVIDE_BY_ZERO')
 return Quantity(canonical(a)/canonical(b),symbol(a.dim/b.dim),rel_unc(a,b))
def power(a,p):
 reject_affine(a)
 if not isinstance(p,int): raise GTMLError('POWER_REQUIRES_INTEGER')
 return Quantity(canonical(a)**p,symbol(a.dim**p))
