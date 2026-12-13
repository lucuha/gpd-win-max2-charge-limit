"""Focused 8051 interpreter. No hardware I/O; execute stock vs. overlay from ROM."""
import sys, itertools
from legacy_candidate import read, overlay, changes, digest

def run(code,pc,slave,command,fmt,src,word,mode,soc,carry,latch=0):
    r=[173,52,45,71,src>>8,src&255,69,slave if pc==0xb916 else command]
    if pc==0xb916:r[5]=1
    mem={0x0313:fmt,0x0314:command,0x0316:src>>8,0x0317:src&255,src:word>>8,src+1:word&255,
         0x06d8:latch,0x049b:mode,0x050e:soc>>8,0x050f:soc&255}
    iram={0xb7:4,0xb8:5}; stack=[]; a,p=17,0x1717; depth=0
    io=[]; n=0
    def take():
        nonlocal pc
        val=code[pc];pc+=1;return val
    def jump(cond):
        nonlocal pc
        rel=take()
        if cond:pc+=rel-256 if rel>=128 else rel
    if pc==0xc85f:a=0
    while pc not in (0x2160,0xc862):
        n+=1
        if n>240:raise AssertionError('instruction cap')
        op=take()
        if op==0x90:p=256*take()+take()
        elif op==0x02:pc=256*take()+take()
        elif op==0x12:
            addr=256*take()+take();stack.append(pc);depth=max(depth,len(stack));pc=addr
        elif op==0x22:
            if not stack:break
            pc=stack.pop()
        elif op==0xe0:a=mem.get(p,0)
        elif op==0xf0:
            mem[p]=a
            if 0x1c00<=p<=0x1cff:io.append((p,a))
        elif op==0xb4:
            v=take();carry=int(a<v);jump(a!=v)
        elif op==0xa3:p=(p+1)&65535
        elif op==0x06:iram[r[0]]=(iram[r[0]]+1)&255
        elif op==0xe6:a=iram[r[0]]
        elif op==0xf6:iram[r[0]]=a
        elif 0xe8<=op<=0xef:a=r[op&7]
        elif 0xf8<=op<=0xff:r[op&7]=a
        elif 0xc8<=op<=0xcf:r[op&7],a=a,r[op&7]
        elif 0x08<=op<=0x0f:r[op&7]=(r[op&7]+1)&255
        elif op==0x18:r[0]=(r[0]-1)&255
        elif op==0x14:a=(a-1)&255
        elif op in (0x20,0x30):
            bit=take();assert 0xe0<=bit<=0xe7
            jump(bool(a&(1<<(bit&7)))==(op==0x20))
        elif op in (0x60,0x70,0x80):jump(op==0x80 or ((a==0)==(op==0x60)))
        elif op==0x24:
            s=a+take();carry=int(s>255);a=s&255
        elif op==0x44:a|=take()
        elif op==0x54:a&=take()
        elif op==0x64:a^=take()
        elif op==0x74:a=take()
        elif 0x78<=op<=0x7f:r[op&7]=take()
        elif op==0xe4:a=0
        elif op==0xf5 or 0x88<=op<=0x8f:
            addr=take();x=a if op==0xf5 else r[op&7]
            assert addr in (0x82,0x83)
            p=((p&0xff00)|x) if addr==0x82 else ((p&255)|(x<<8))
        else:raise AssertionError((hex(pc-1),hex(op)))
    return (mem,iram,io,r,a,p,carry,stack,depth,pc),n

def main(path):
    if not __debug__:raise RuntimeError('Tests require enabled assertions')
    old=read(path)
    new=overlay(old)
    assert new!=old
    for bad in (old[:-1],old+b'z',bytes([old[0]^1])+old[1:],new):
        try:overlay(bad)
        except ValueError:pass
        else:raise AssertionError('invalid image accepted')
    assert new[0xff00:]==old[0xff00:] and new[:0xb92a]==old[:0xb92a]
    back=bytearray(new)
    for off,pre,post in changes():
        assert back[off:off+len(post)]==post
        back[off:off+len(post)]=pre
    assert back==old
    assert run(old,0xc85f,0,0,0,0x584,0,4,80,1)[0][4:]==run(new,0xc85f,0,0,0,0x584,0,4,80,1)[0][4:]
    assert run(new,0xc85f,0,0,0,0x584,0,4,80,1)[0][0][0x06d8]==0xa5
    counts={};delta={};cost={}
    def compare(pc,slave,cmd,fmt,src,word,mode,soc,carry,latch=0,rom=new,resume=75):
        args=(pc,slave,cmd,fmt,src,word,mode,soc,carry,latch)
        orig,n=run(old,*args)
        got,m=run(rom,*args)
        expected=orig
        mem,iram,io,*_=expected
        tag=hex(pc)
        counts[tag]=counts.get(tag,0)+1
        active=(mode==4 and 0<=soc<=100 and cmd==0x14 and (pc==0xd2ae or (pc==0xb916 and slave==0x12 and fmt==0x4d and src==0x584)))
        cap=active and (80<=soc or (soc>resume and latch==0xa5))
        if active and soc<=resume: mem[0x06d8]=0
        if active and soc>=80: mem[0x06d8]=0xa5
        if pc==0xb916:
            if fmt==0x4d:
                assert mem[0x1c16]==word>>8 and mem[0x1c15]==word&255
                assert io[-1]==(0x1c12,0x4c)
            if cap:
                mem[0x1c16]=mem[0x1c15]=0
                io[:]=[(reg,0 if reg in (0x1c15,0x1c16) else v) for reg,v in io]
        elif pc==0xd2ae:
            assert mem[0x9401]==word&255 and mem[0x9402]==word>>8
            assert mem[0x9400]==cmd and orig[3][7]==0x12 and orig[3][3]==3
            if cap:mem[0x9401]=mem[0x9402]=0
        if cap and word:delta[tag]=delta.get(tag,0)+1
        assert got==expected,(args,expected,got)
        cost[tag]=max(cost.get(tag,0),m-n)
    for pc in (0xb916,0xd2ae):
        for mode,soc,word in itertools.product((0,1,2,4,8,6,255),(*range(256),0x150,0xff50,0xffff),(0,0x100,0xabc,0xffff)):
            compare(pc,0x12,0x14,0x4d,0x584,word,mode,soc,word&1)
        for cmd in range(256):
            compare(pc,0x12,cmd,0x4d,0x584,0x09c0,4,80,1)
        for word in range(65536):
            compare(pc,0x12,0x14,0x4d,0x584,word,4,80,word&1)
    for fmt,slave,src in itertools.product((0x4d,0x4c,0x49,0x54),(0x12,0x16,0x13),(0x584,0x586,0x580,0x518,0x684)):
        compare(0xb916,slave,0x14,fmt,src,0x09c0,4,80,1)
    for cmd in range(256):
        compare(0xd2f2,0x12,cmd,0x4c,0x584,0x09c0,4,80,1)
    # Exhaust every selectable threshold and both states, including paths
    # switching between normal execution and Modern Standby.
    for target in range(1,80):
        rom=overlay(old,target)
        for pc,soc,latch in itertools.product((0xb916,0xd2ae),(*range(256),0x150,0xffff),(0,0xa5)):
            compare(pc,0x12,0x14,0x4d,0x584,0x09c0,4,soc,soc&1,latch,rom,target)
    state=0
    for pc,soc,capped in [(0xb916,75,False),(0xd2ae,79,False),(0xb916,80,True),(0xd2ae,79,True),(0xb916,76,True),(0xd2ae,75,False),(0xb916,76,False)]:
        (m,_,io,*_),_=run(new,pc,0x12,0x14,0x4d,0x584,0x09c0,4,soc,0,state)
        val=m[0x1c15] if pc==0xb916 else m[0x9401]
        assert val==(0 if capped else 0xc0)
        state=m[0x06d8]
    print('OK cases',counts,'total',sum(counts.values()),'changed nonzero current frames',delta,'max extra instructions',cost)
    print('offline overlay digest:',digest(new))
if __name__=='__main__':main(sys.argv[1])
