"""Offline only. Simulate the existing BIOS modes with five-point hysteresis."""
import argparse
import hashlib
import itertools
from unittest.mock import patch
import json
from pathlib import Path

from emulate import run
from legacy_candidate import Block, make, changes, read

# OneOf Setup 0xA3 raw value -> stop SOC; matches EC's native mode bit map.
STOPS = {1: 90, 2: 85, 4: 80, 8: 70}
PCS = (0xb916, 0xd2ae)
LATCH = 0xa5

class ModeBlock(Block):
    def finalize(self, base):
        # Allocate larger isolated regions for the four-policy comparison;
        # the stock 0xff preconditions are validated separately.
        return super().finalize({0xd800:0xd800,0xda00:0xdc00}[base])

    def limit(self, _possibly_unused):
        # Read mode once. Partial XORs discriminate the original enumeration
        # without disturbing PSW carry or registers/scratch.
        self.emit('90 04 9b e0')
        previous = 0
        for mode in STOPS:
            self.emit(f'64 {previous^mode:02x}')
            self.emit('70 03') # JNZ over LJMP.
            self.br('80',f'mode{mode}')
            previous = mode
        self.br('80','original')
        for mode, stop in STOPS.items():
            self.label(f'mode{mode}')
            self.eq(0x050e,0)
            self.emit('90 05 0f e0')
            self.test_ge(101,f'valid{mode}','original')
            self.label(f'valid{mode}')
            self.test_ge(stop,f'below{mode}','hold')
            self.label(f'below{mode}')
            self.test_ge(stop-4,'release','band')
        self.label('band')
        self.eq(0x06d8,LATCH)
        self.br('80','zero')
        self.label('release')
        self.emit('90 06 d8 e4 f0')
        self.br('80','original')
        self.label('hold')
        self.emit(f'90 06 d8 74 {LATCH:02x} f0')

def make_mode_block(normal):
    # Reuse reviewed egress trampolines, not BIOS/installer changes.
    import legacy_candidate as old
    with patch.object(old,'Block',ModeBlock):
        result = make(normal,75)
    if len(result)>1024:
        raise ValueError(f'prototype exceeds reserved region: {len(result)}')
    return result

def simulate_image(stock):
    blocks=[make_mode_block(b) for b in (True,False)]
    out=bytearray(stock)
    for o,a,b in changes():
        if o==0xd2d0: b=bytes.fromhex('02 dc 00')
        if o==0xc85f: b=bytes.fromhex('02 e0 00')
        if o==0xdc00: o=0xe000
        elif o in (0xd800,0xda00):
            b=blocks[(o-0xd800)//512]
            if o==0xda00: o=0xdc00
            a=b'\xff'*len(b)
        if stock[o:o+len(a)]!=a:
            raise ValueError(f'anchor mismatch: {o:#x}')
        out[o:o+len(b)]=b
    return bytes(out),list(map(len,blocks))

def verify(stock):
    model, sizes=simulate_image(stock)
    count=0
    def check(pc, mode, soc, latch, word, carry):
        nonlocal count
        args = (pc,0x12,0x14,0x4d,0x0584,word,mode,soc,carry,latch)
        before,_=run(stock,*args)
        got,_=run(model,*args)
        mem,iram,io,*_ = before
        stop=STOPS.get(mode)
        if stop and 0<=soc<=100:
            blocked = soc>=stop or (soc>stop-5 and latch==LATCH)
            if soc>=stop: mem[0x6d8]=LATCH
            elif soc<=stop-5: mem[0x6d8]=0
            if blocked:
                if pc==0xb916:
                    mem[0x1c15]=mem[0x1c16]=0
                    io[:]=[(i,0 if i in (0x1c15,0x1c16) else b) for i,b in io]
                else: mem[0x9401]=mem[0x9402]=0
        assert before==got,(pc,mode,soc,latch,word,carry)
        count+=1
        return got[0][0x06d8]
    for pc, mode, soc, latch, word, carry in itertools.product(PCS,(0,1,2,4,8,3,7,255),(*range(256),256,0xffff),(0,LATCH),(0,0x09c0,0xffff),(0,1)):
        check(pc,mode,soc,latch,word,carry)
    for first,second in itertools.product(STOPS, repeat=2):
        latch=0
        for i,(mode,soc) in enumerate([(first,STOPS[first]-5),(first,STOPS[first]),(second,STOPS[second]-1),(second,STOPS[second]-5),(second,STOPS[second]-4),(second,STOPS[second])]):
            latch=check(PCS[i%2],mode,soc,latch,0x09c0,0)
    # Ensure the untouched paths are identical, including non-current charge
    # requests and battery SMBus traffic. Check the cold-init hook as well.
    untouched=0
    for pc, mode, cmd, slave, fmt, src in itertools.product(
        PCS,STOPS,(0x12,0x14,0x15),(0x12,0x16),(0x4c,0x4d),(0x0584,0x09c0)):
        if pc==0xd2ae and cmd==0x14: continue
        if pc==0xb916 and (cmd,slave,fmt,src)==(0x14,0x12,0x4d,0x0584): continue
        args=(pc,slave,cmd,fmt,src,0x09c0,mode,95,1,LATCH)
        assert run(stock,*args)[0]==run(model,*args)[0],args
        untouched+=1
    cold=(0xc85f,0,0,0,0x584,0,4,80,1)
    cold0,_=run(stock,*cold)
    cold1,_=run(model,*cold)
    cold0[0][0x06d8]=LATCH
    assert cold0==cold1
    assert model[0xff00:]==stock[0xff00:]
    return {'non_current_tests':untouched,'cold_start_test':True,'stock_sha256':hashlib.sha256(stock).hexdigest(),'mode_to_stop_resume':{m:[s,s-5] for m,s in STOPS.items()},'instruction_cases':count,'in_memory_region_sizes':sizes,'device_access':False,'builds_flash_artifact':False}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('stock_zip',type=Path)
    args=p.parse_args()
    print(json.dumps(verify(read(args.stock_zip)),indent=2))
