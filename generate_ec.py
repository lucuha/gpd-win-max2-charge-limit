"""Generate experimental AHN28S EC bytes from the exact stock input; never flash."""
import argparse
import hashlib
import sys
from pathlib import Path

from candidate import BASE, changes, digest, overlay, read

NAME = 'AHN28S_EC_V00.10'
DEFAULT = 75
MIN_RESUME = 40
MAX_RESUME = 79

def check(original, patched, value):
    """Verify exact allowlist, reversibility, and unchanged identification/trailer."""
    if digest(original) != BASE or len(patched) != len(original) or patched == original:
        raise ValueError("Invalid EC image or unchanged output")
    data = bytearray(patched)
    expected = bytearray(original)
    for start, old, new in changes(value):
        end = start + len(new)
        if original[start:end] != old or data[start:end] != new:
            raise ValueError(f"Incorrect change at {start:x}")
        if start < 0 or end > 0xff00:
            raise ValueError("Change outside the supported EC span")
        data[start:end] = old
        expected[start:end] = new
    if data != original or expected != patched:
        raise ValueError("Unexpected bytes changed")

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source', type=Path, help='Unmodified GPD BIOS ZIP v0.21 or the EC bin inside it')
    p.add_argument('--resume', type=int, default=DEFAULT, choices=range(MIN_RESUME, MAX_RESUME + 1),
                   metavar=f'{MIN_RESUME}..{MAX_RESUME}',
                   help='Restart charging at or below this percentage (default: %(default)s)')
    p.add_argument('--out', type=Path, help='New .bin file (never overwrites)')
    p.add_argument('--experimental', action='store_true', help='Acknowledge boot/recovery and on-device tests are unverified')
    a = p.parse_args()
    if not a.experimental:
        p.error('raw output is unverified on hardware; explicitly pass --experimental to generate it')
    dest=a.out or Path(f'{NAME}_LAB_80_{a.resume}.bin')
    if dest.suffix.lower() != '.bin' or dest.resolve() == a.source.resolve():
        p.error('output must be a new .bin file, distinct from the input')
    try:
        orig=read(a.source)
        modified=overlay(orig,a.resume)
        check(orig,modified,a.resume)
        with dest.open('xb') as f:
            n=f.write(modified)
            if n!=len(modified):
                raise OSError('short output write')
        if dest.read_bytes() != modified:
            raise OSError('output verification failed')
    except (OSError, ValueError, RuntimeError) as e:
        p.exit(2,f'Error: {e}\n')
    print(f'{dest} {len(modified)} bytes SHA-256 {hashlib.sha256(modified).hexdigest()}')
    print('EC-only, experimental. Stock updater acceptance, power behavior and recovery NOT verified.',file=sys.stderr)

if __name__=='__main__': main()
