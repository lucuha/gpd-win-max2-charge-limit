"""Generate an experimental EC-only image offline. Never run a flasher."""
import argparse
import hashlib
from pathlib import Path
from zipfile import ZipFile, BadZipFile

from legacy_candidate import read
from linked_policy import simulate_image, verify

ROM_HASH='f0f03a0e2a7843a3643adcddb474676989c35cc1fe4d203c091c3c2f5d87e3e6'
ALLOWED=((0xb92a,0xb92d),(0xc85f,0xc862),(0xd2d0,0xd2d3),
         (0xd800,0xdc00),(0xdc00,0xe000),(0xe000,0xe00d))

def digest(data):
    return hashlib.sha256(data).hexdigest()

def stock_from_zip(path):
    with ZipFile(path) as z:
        matches=[f for f in z.infolist() if f.filename.rsplit('/',1)[-1]=='Ahn2802100Rel.rom']
        if len(matches)!=1 or matches[0].file_size!=33554432:
            raise ValueError('Expected the original HX 370 BIOS v0.21 ZIP')
        h=hashlib.sha256()
        with z.open(matches[0]) as f:
            for data in iter(lambda:f.read(1<<20),b''):
                h.update(data)
        if h.hexdigest()!=ROM_HASH:
            raise ValueError('Unsupported BIOS ROM SHA-256')
    return read(path)

def check_image(stock,image):
    if len(stock)!=126976 or len(image)!=len(stock) or stock==image:
        raise ValueError('Invalid size or no changes')
    prev=0
    for lo,hi in ALLOWED:
        if stock[prev:lo]!=image[prev:lo] or stock[lo:hi]==image[lo:hi]:
            raise ValueError('Unexpected image layout')
        prev=hi
    if stock[prev:]!=image[prev:]:
        raise ValueError('Unexpected modification after the last region')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('stock_zip',type=Path)
    p.add_argument('--out',type=Path,default=Path('AHN28S_EC_V00.10_4MODE_LAB_UNVERIFIED.bin'))
    p.add_argument('--experimental',action='store_true',help='Require explicit opt-in to generate raw bytes, not approval to flash')
    a=p.parse_args()
    if not __debug__:p.error('Do not disable assertions: instruction tests are mandatory')
    if not a.experimental:p.error('Laboratory candidate only; explicitly pass --experimental')
    if a.out.suffix.lower()!='.bin' or a.out.resolve()==a.stock_zip.resolve():
        p.error('Use a distinct new .bin output')
    new_file=False
    try:
        stock=stock_from_zip(a.stock_zip)
        image,_=simulate_image(stock)
        check_image(stock,image)
        tests=verify(stock)
        with a.out.open('xb') as f:
            new_file=True
            if f.write(image)!=len(image):raise OSError('Incomplete output')
        if a.out.read_bytes()!=image:raise OSError('Output verification failed')
    except (ValueError, OSError, RuntimeError, BadZipFile, AssertionError) as e:
        if new_file:
            try:a.out.unlink()
            except OSError:pass
        p.exit(2,f'Error: {e}\n')
    print(f'{a.out}: {len(image)} bytes; SHA-256 {digest(image)}')
    print(f"{tests['instruction_cases']} offline mode tests; {tests['non_current_tests']} other-path tests; cold start hook tested in isolation.")
    print('Not validated for flashing: updater acceptance, actual charge stop and recovery unverified.')

if __name__=='__main__':main()
