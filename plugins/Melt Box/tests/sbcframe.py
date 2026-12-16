# Minimal SBC frame writer (for probing / tests). Spec: Bluetooth A2DP, appendix B.
import numpy as np
OFF4=[[-1,0,0,0],[-2,0,0,1],[-2,0,0,1],[-2,0,0,1]]
OFF8=[[-2,0,0,0,0,0,0,1],[-3,0,0,0,0,0,1,2],[-4,0,0,0,0,0,1,2],[-4,0,0,0,0,0,1,2]]
def crc8(bits):
    crc=0x0F
    for b in bits:
        top=(crc>>7)&1; crc=((crc<<1)&0xFF)
        if top^b: crc^=0x1D
    return crc
def bits_of(val,n): return [(val>>(n-1-i))&1 for i in range(n)]
def allocate(sf, mode, alloc, fidx, M, bitpool):
    nch=len(sf); bits=[[0]*M for _ in range(nch)]
    def bitneed_of(ch):
        bn=[0]*M
        for sb in range(M):
            if alloc==1: bn[sb]=sf[ch][sb]
            else:
                if sf[ch][sb]==0: bn[sb]=-5
                else:
                    off=(OFF4 if M==4 else OFF8)[fidx][sb]; l=sf[ch][sb]-off
                    bn[sb]= l//2 if l>0 else l
        return bn
    def run(chs):
        bn={ch:bitneed_of(ch) for ch in chs}
        mx=max(max(bn[c]) for c in chs)
        bitcount=0; slicecount=0; bitslice=mx+1
        while True:
            bitslice-=1; bitcount+=slicecount; slicecount=0
            for c in chs:
                for sb in range(M):
                    if bn[c][sb]>bitslice+1 and bn[c][sb]<bitslice+16: slicecount+=1
                    elif bn[c][sb]==bitslice+1: slicecount+=2
            if bitcount+slicecount>=bitpool: break
        if bitcount+slicecount==bitpool: bitcount+=slicecount; bitslice-=1
        for c in chs:
            for sb in range(M):
                bits[c][sb]=0 if bn[c][sb]<bitslice+2 else min(bn[c][sb]-bitslice,16)
        order=[(c,sb) for sb in range(M) for c in chs]
        i=0
        while bitcount<bitpool and i<len(order):
            c,sb=order[i]
            if bits[c][sb]>=2 and bits[c][sb]<16: bits[c][sb]+=1; bitcount+=1
            elif bn[c][sb]==bitslice+1 and bitpool>bitcount+1: bits[c][sb]=2; bitcount+=2
            i+=1
        i=0
        while bitcount<bitpool and i<len(order):
            c,sb=order[i]
            if bits[c][sb]<16: bits[c][sb]+=1; bitcount+=1
            i+=1
    if mode in (0,1):
        for ch in range(nch): run([ch])
    else: run([0,1])
    return bits
def frame(samples_q_fn, sf, mode=0, alloc=1, fidx=2, blocks=16, M=8, bitpool=32, join=None):
    """samples_q_fn(blk,ch,sb,bits)->q code. Returns bytes."""
    nch=1 if mode==0 else 2
    hdr=[]
    hdr+=bits_of(0x9C,8)
    crcbits=[]
    b=bits_of(fidx,2)+bits_of({4:0,8:1,12:2,16:3}[blocks],2)+bits_of(mode,2)+bits_of(alloc,1)+bits_of(0 if M==4 else 1,1)
    crcbits+=b+bits_of(bitpool,8)
    body=[]
    if mode==3:
        jb=[]
        for sb in range(M): jb+= [ (join or [0]*M)[sb] if sb<M-1 else 0 ]
        body+=jb; crcbits+=jb
    sfb=[]
    for ch in range(nch):
        for sb in range(M): sfb+=bits_of(sf[ch][sb],4)
    body+=sfb; crcbits+=sfb
    bits=allocate(sf,mode,alloc,fidx,M,bitpool)
    samp=[]
    for blk in range(blocks):
        for ch in range(nch):
            for sb in range(M):
                nb=bits[ch][sb]
                if nb: samp+=bits_of(samples_q_fn(blk,ch,sb,nb),nb)
    allbits=hdr+b+bits_of(bitpool,8)+bits_of(crc8(crcbits),8)+body+samp
    while len(allbits)%8: allbits.append(0)
    return bytes(int(''.join(map(str,allbits[i:i+8])),2) for i in range(0,len(allbits),8)), bits
