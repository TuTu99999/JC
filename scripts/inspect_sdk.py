"""Read-only PE exports/options inspection for local SDK troubleshooting."""
from pathlib import Path
import struct,re,sys
for name in sys.argv[1:]:
    data=Path(name).read_bytes(); pe=struct.unpack_from('<I',data,0x3c)[0]; opt=pe+24
    sections=struct.unpack_from('<H',data,pe+6)[0]; opt_size=struct.unpack_from('<H',data,pe+20)[0]
    is64=struct.unpack_from('<H',data,opt)[0]==0x20b
    directory=opt+(112 if is64 else 96)
    table=opt+opt_size
    def offset(rva):
        for i in range(sections):
            at=table+i*40; vsize,va,size,raw=struct.unpack_from('<IIII',data,at+8)
            if va<=rva<va+max(size,vsize):return raw+rva-va
        return rva
    rva=struct.unpack_from('<I',data,directory)[0]
    print('\nFILE',name)
    if rva:
        at=offset(rva); count=struct.unpack_from('<I',data,at+24)[0]; names=offset(struct.unpack_from('<I',data,at+32)[0])
        for i in range(min(count,100)):
            p=offset(struct.unpack_from('<I',data,names+i*4)[0]); print('EXPORT',data[p:data.index(0,p)].decode(errors='replace'))
    for text in re.findall(rb'[\x20-\x7e]{4,}',data):
        if re.search(rb'(?i)(PCSC|VReader|VirtualReader|specify .*port|\.pipe.|\.eep|read.*eep|write.*eep)',text): print(text.decode())
