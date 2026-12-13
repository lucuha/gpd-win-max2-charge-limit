"""Read-only HII option inventory from an extracted Setup PE section."""
import json,struct,sys
from pathlib import Path
d=Path(sys.argv[1]).read_bytes()
lang=d.index(b'en-US\x00\x14'+ 'English'.encode('utf-16le'))
start=lang-46
size=int.from_bytes(d[start:start+3],'little')
assert d[start+3]==4 and d[start+4:start+8]==b'\x34\0\0\0'
p=lang+6; sid=1; names={}
while p<start+size:
  typ=d[p]; p+=1
  if typ==0: break
  if typ==0x14:
    q=p
    while d[q:q+2]!=b'\0\0': q+=2
    names[sid]=d[p:q].decode('utf-16le')
    sid+=1; p=q+2
  elif typ==0x21: names[sid]=names[int.from_bytes(d[p:p+2],'little')]; p+=2; sid+=1
  elif typ==0x22: sid+=int.from_bytes(d[p:p+2],'little'); p+=2
  elif typ==0x23: sid+=d[p];p+=1
  else: raise ValueError((hex(p),hex(typ),sid))
U=lambda p:int.from_bytes(d[p:p+2],'little')
targets={i:v for i,v in names.items() if v in ('Battery Charging Mode','Max charging Percentage','70% Mode','80% Mode','85% Mode','90% Mode')}
assert len(targets)==6,targets
prompt=next(i for i,v in targets.items() if v=='Battery Charging Mode')
print('Tokens',targets)
for pos in range(len(d)-14):
 if d[pos]==5 and d[pos+1]&0x80 and (d[pos+1]&127)>=14 and U(pos+2)==prompt:
  q=pos+(d[pos+1]&127)
  print('OneOf offset',hex(pos),'help',U(pos+4),'QID',hex(U(pos+6)),'varstore',hex(U(pos+8)),'offset',hex(U(pos+10)))
  while q+2<len(d):
   op,n=d[q:q+2]; n &=127
   if n < 2: break
   print(hex(q),hex(op), d[q:q+n].hex(' '), names.get(U(q+2),'') if op==9 else '')
   if op==0x29: break
   q+=n
