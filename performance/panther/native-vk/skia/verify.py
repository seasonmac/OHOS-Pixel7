import re,sys,subprocess as sp,pathlib
def symbols(lib):
 def r(*a):return sp.check_output(['readelf','--wide',*a,lib],text=True)
 assert 'AArch64' in r('-h')
 dynamic=set(re.findall(r'\((?:NEEDED|SONAME)\).*?\[(.*?)\]',r('-d')))
 table={}
 for l in r('--dyn-syms').splitlines():
  v=l.split()
  if len(v)<8 or v[4] not in ('GLOBAL','WEAK') or v[6]=='UND':continue
  table[v[7]]=(v[3],v[5],v[2] if v[3]=='OBJECT' else None)
 return dynamic,table
a,b=map(symbols,sys.argv[1:3])
print('deps',a[0]^b[0])
missing=a[1].keys()-b[1].keys()
added=b[1].keys()-a[1].keys()
changed=[k for k in a[1].keys()&b[1].keys() if a[1][k]!=b[1][k]]
print('exports',len(a[1]),len(b[1]),'missing',len(missing),'changed',len(changed),'added',len(added))
for k in list(missing)[:8]+changed[:8]: print(k,a[1][k],b[1].get(k))
for name in ['GrDirectContexts::MakeVulkan','GrBackendRenderTargets::MakeVk','GrBackendTextures::MakeVk','SkSurfaces::WrapBackendRenderTarget','GrDirectContexts::MakeGL']:
 funcs=sp.check_output(['c++filt'],input='\n'.join(b[1]),text=True).splitlines()
 matches=[x for x in funcs if x.startswith(name+'(')]
 print(name, len(matches))
 assert matches
assert not missing and not changed and a[0]==b[0]
