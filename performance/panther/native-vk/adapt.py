"""Adapt the pinned Panther HAL dynamic bindings for the native Vulkan experiment."""
import struct as st,hashlib,pathlib
P=pathlib.Path
a=bytearray(P('mali.so').read_bytes())
assert hashlib.sha256(a).hexdigest()=='4bb1d10720a01cdd6f3a623a7b8dbe7506cc34e0ace80cd35d56430f268a80d4'
def u(fmt,pos):return st.unpack_from('<'+fmt,a,pos)
def put(fmt,pos,*v):st.pack_into('<'+fmt,a,pos,*v)
ph=[64+56*i for i in range(u('H',56)[0])]
load=[p for p in ph if u('I',p)[0]==1]
d=next(p for p in ph if u('I',p)[0]==2)
dyn=u('Q',d+8)[0]
tags=[]
for p in range(dyn,dyn+u('Q',d+32)[0],16):
 k,v=u('QQ',p)
 if not k:break
 tags.append((k,v))
t=dict(tags)
base=t[5]
strings=a[base:base+t[10]]
def add(s):
 n=len(strings);strings.extend(s.encode()+b'\0');return n
def get(i):return strings[i:strings.index(0,i)].decode()
strings=strings[:45712]
deps=[(1,add(i)) for i in ['libpanther_abi.so','libc++.so','libz.so','libc.so']]
soname=add('libpanther_mali.so')
wrapper={'sem_post','sem_init','sem_wait','sem_destroy','sem_trywait','sem_timedwait','sysconf','__open_2'}
for j in range(1,490):
 pos=t[6]+24*j
 assert u('H',pos+6)==(0,)
 name=get(u('I',pos)[0])
 new=name.replace("I9mbstate_tEE","I11__mbstate_tEE")
 if name in wrapper:new='panther_'+name
 if name!=new:put('I',pos,add(new))
n=base
assert len(strings)<=t[10]
a[n:n+len(strings)]=strings.replace(b'St3__1',b'St3__h')

out=deps+[( {0x6fffe000:36,0x6fffe001:35,0x6fffe003:37}.get(k,k),{5:n,10:t[10],14:soname}.get(k,v)) for k,v in tags if k not in {1,0x6ffffff0,0x6ffffffc,0x6ffffffd,0x6ffffffe,0x6fffffff}]
for i in range(len(tags)):put('QQ',dyn+i*16,*(out[i] if i<len(out) else (0,0)))
P('libpanther_mali.so').write_bytes(a)
