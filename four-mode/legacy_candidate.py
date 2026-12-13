"""Offline EC 0.10 analysis overlay; no hardware or firmware-file output."""
import argparse, hashlib, json, zipfile
from pathlib import Path
BASE = '3b7f907984b8e23cb455d4c85401fb946b52fa888e84a50861516363515f647b'
NAME = 'AHN28S_EC_V00.10.bin'
def digest(s): return hashlib.sha256(s).hexdigest()
def read(path):
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            files = [f for f in z.infolist() if f.filename.split('/')[-1]==NAME and f.file_size==126976]
            if len(files)!=1: raise ValueError('Expected one exact EC image')
            data=z.read(files[0])
    else: data=Path(path).read_bytes()
    if digest(data)!=BASE: raise ValueError('Unsupported EC: wrong SHA-256')
    return data
class Block:
    def __init__(self):
        self.code=bytearray()
        self.labels={}
        self.fixups=[]
    def emit(self,h): self.code.extend(bytes.fromhex(h))
    def label(self,x): self.labels[x]=len(self.code)
    def br(self,h,x):
        # Fixed-width branches avoid relative range limits when comparisons are generated.
        cc=bytes.fromhex(h)
        if cc==b'\x80': pass
        elif cc==b'\x70': self.emit('60 03')
        else: self.emit(f'{cc[0]^0x10:02x} {cc[1]:02x} 03')
        self.emit('02'); self.fixups.append((len(self.code),x)); self.emit('00 00')
    def eq(self,addr,val):
        self.emit(f'90 {addr>>8:02x} {addr&255:02x} e0 64 {val:02x}')
        self.br('70','original')
    def test_ge(self, value, less, yes):
        # Unsigned byte comparison on A without modifying PSW carry.
        for bit in range(7,-1,-1):
            if value & (1<<bit): self.br(f'30 {0xe0+bit:02x}',less)
            else: self.br(f'20 {0xe0+bit:02x}',yes)
        self.br('80',yes)
    def limit(self,resume):
        self.eq(0x049b,4)
        self.eq(0x050e,0)
        self.emit('90 05 0f e0')
        self.test_ge(101,'valid','original')
        self.label('valid')
        self.test_ge(80,'below','hold')
        self.label('below')
        self.test_ge(resume+1,'release','band')
        self.label('band')
        self.eq(0x06d8,0xa5)
        self.br('80','zero')
        self.label('release')
        self.emit('90 06 d8 e4 f0')
        self.br('80','original')
        self.label('hold')
        self.emit('90 06 d8 74 a5 f0')
    def finalize(self,base):
        for off,name in self.fixups:
            t=base+self.labels[name]
            self.code[off:off+2]=t.to_bytes(2,'big')
        return bytes(self.code)
def make(normal,resume):
    c=Block()
    if normal:
        # Original 4D (write word) handler only. R7 is the charger address.
        c.emit('ef 64 12'); c.br('70','original')
        c.eq(0x0314,0x14); c.eq(0x0316,0x05); c.eq(0x0317,0x84)
    else:
        # D2AE: dedicated charger write, after payload staging, before queue.
        c.eq(0x9400,0x14)
    c.limit(resume)
    c.label('zero')
    if normal:
        # Reproduce the original pointer/register effects and high/low IO
        # order. Each LCALL is at exactly the original call depth.
        c.emit('90 03 16 12 bc b4 e4 90 1c 16 f0 06 e6 18 70 01 06 78 b7 12 bc c0 e4 02 b9 4e')
        c.label('original'); c.emit('74 4d 90 03 16 02 b9 2d')
    else:
        c.emit('90 94 01 e4 f0 a3 f0')
        c.label('original'); c.emit('90 06 c9 e4 a3 f0 02 d2 d3')
    return c.finalize(0xd800 if normal else 0xda00)
def changes(resume=75):
    if type(resume) is not int or not 1<=resume<=79: raise ValueError('Resume threshold must be 1..79')
    a,b=make(True,resume),make(False,resume)
    init=bytes.fromhex('90 06 d8 74 a5 f0 e4 90 02 00 02 c8 62')
    assert len(a)<=512 and len(b)<=512
    return [(0xb92a,bytes.fromhex('90 03 16'),bytes.fromhex('02 d8 00')),
            (0xd2d0,bytes.fromhex('e4 a3 f0'),bytes.fromhex('02 da 00')),
            (0xc85f,bytes.fromhex('90 02 00'),bytes.fromhex('02 dc 00')),
            (0xd800,b'\xff'*len(a),a),(0xda00,b'\xff'*len(b),b),
            (0xdc00,b'\xff'*len(init),init)]
def overlay(data,resume=75):
    if digest(data)!=BASE: raise ValueError('Unsupported EC')
    out=bytearray(data)
    for off,old,new in changes(resume):
        if len(old)!=len(new) or out[off:off+len(old)]!=old: raise ValueError(f'Overlay precondition at {off:#x}')
        out[off:off+len(old)]=new
    return bytes(out)
if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('source')
    ap.add_argument('--resume',type=int,choices=range(1,80),default=75,metavar='1..79')
    args=ap.parse_args()
    data=read(args.source)
    result=overlay(data,args.resume)
    print(json.dumps({'status':'OFFLINE EXPERIMENT ONLY. NOT VALIDATED FOR FLASHING.',
                      'source_sha256':BASE,'stop_percent':80,'resume_percent':args.resume,
                      'overlay_ram_sha256':digest(result),
                      'changes':[{'file_offset':hex(i),'original':x.hex(),'simulation':y.hex()} for i,x,y in changes(args.resume)]},indent=2))
