"""CLI regression test for the exact stock image; never touches a device."""
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from candidate import overlay, read
from generate_ec import DEFAULT, MAX_RESUME, MIN_RESUME, check
from test_candidate import run


def main(source):
    stock = read(Path(source))
    script = Path(__file__).with_name('generate_ec.py')
    count = 0
    with TemporaryDirectory() as d:
        output = Path(d) / 'test.bin'
        base = [sys.executable, str(script), source, '--out', str(output)]
        def invoke(ok, *extra):
            result = subprocess.run(base + list(extra), capture_output=True, text=True)
            assert (result.returncode == 0) is ok, (extra, result.stdout, result.stderr)

        for v in range(MIN_RESUME, MAX_RESUME + 1):
            invoke(True, '--experimental', '--resume', str(v))
            rom = output.read_bytes()
            assert rom == overlay(stock, v)
            check(stock, rom, v)
            invoke(False, '--experimental', '--resume', str(v))
            assert output.read_bytes() == rom
            # A complete charge/pause/resume sequence across both execution paths.
            # Duplicate values intentionally exercise both sides of the hysteresis.
            seq = [(v, False), (79, False), (80, True), (100, True),
                   (79, v < 79), (v+1, True), (v, False), (79, False), (80, True)]
            for start_path in (0, 1):
                latch = 0
                for i, (soc, inhibit) in enumerate(seq):
                    pc = (0xb916, 0xd2ae)[(i + start_path) % 2]
                    sim, _ = run(rom, pc, 0x12, 0x14, 0x4d, 0x0584, 0x09c0, 4, soc, 0, latch)
                    mem = sim[0]
                    addrs = (0x1c16, 0x1c15) if pc == 0xb916 else (0x9402, 0x9401)
                    expected = (0, 0) if inhibit else (0x09, 0xc0)
                    assert tuple(mem[a] for a in addrs) == expected, (v, soc, pc, latch)
                    assert mem[0x06d8] == (0xa5 if inhibit else 0)
                    latch = mem[0x06d8]
                    count += 1
            output.unlink()
        invoke(True, '--experimental')
        assert output.read_bytes() == overlay(stock, DEFAULT)
        output.unlink()
        for val in ('39', '80', '-1', '81', '40.5'):
            invoke(False, '--experimental', '--resume', val)
            assert not output.exists()
        invoke(False, '--resume', '40')
        assert not output.exists()
    print(f'OK: 40 CLI thresholds, default {DEFAULT}, 6 invalid invocations, 40 no-overwrite checks, {count} cross-path sequence steps')


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Test requires assertions')
    main(sys.argv[1])
