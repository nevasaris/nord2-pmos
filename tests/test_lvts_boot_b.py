"""Offline Boot B experiment: pinned kernel + r3 + boot-a.patch + boot-b.patch."""
from pathlib import Path
import json
import re
import struct
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_lvts import BASE, CC, DRIVER, PACKAGE, SANITIZE, SOURCES, file_patch, run  # noqa: E402

DIAG = SOURCES / 'diag'
PARSER = DIAG / 'parse_boot_b.py'
SETUP = [0x0300, 0x0420, 0x0500, 0x0ac4, 0x0c7c, 0x098d, 0x08f5, 0x08fc, 0x08f5, 0x07a6, 0x0e00]
COMMANDS = [0x8103ffff, 0x8502fc55] + [0x81030000 | w for w in SETUP]
for slot in range(2):
    COMMANDS.extend(0x81030000 | w for w in (0x0d00 + slot, 0x0678, 0x07a6, 0x08f5, 0x08fc, 0x08f5, 0x0302))
    COMMANDS.extend([0x81020000, 0x810308f1])
COMMANDS.extend([0x81030d10, 0x810306b8])


@unittest.skipUnless(CC, 'no C compiler')
class BootBTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.tmp = Path(temp.name)
        tree = cls.tmp / 'tree'
        driver = tree / DRIVER
        driver.parent.mkdir(parents=True)
        driver.write_bytes(BASE.read_bytes())
        for name, patch in [('r3', file_patch('denniz.patch', DRIVER)),
                            ('a', (DIAG / 'boot-a.patch').read_text()),
                            ('b', (DIAG / 'boot-b.patch').read_text())]:
            log = run('patch', '-p1', '--fuzz=0', '-d', tree, input=patch)
            if 'offset' in log or 'fuzz' in log:
                raise AssertionError(log)
            if name == 'r3':
                (cls.tmp / 'r3').mkdir()
                (cls.tmp / 'r3/lvts_thermal.c').write_bytes(driver.read_bytes())
        (cls.tmp / 'thermal_hwmon.h').touch()
        cls.source = {p.name: p.read_text() for p in driver.parent.glob('lvts*')}
        for name in re.findall(r'#include <(.+)>', '\n'.join(cls.source.values())):
            stub = cls.tmp / 'include' / name
            stub.parent.mkdir(parents=True, exist_ok=True)
            stub.write_text('#include "sim.h"\n#include "sim_boot_a.h"\n')
        ids = sorted(set(re.findall(r'\.dt_id = (\w+)', driver.read_text())))
        (cls.tmp / 'ids.h').write_text('enum { ' + ', '.join(ids) + ' };\n')
        cls.compile('r3', ['-DR3'])
        cls.compile('b')

    @classmethod
    def compile(cls, name, flags=(), mutation=None):
        folder = cls.tmp / name
        folder.mkdir(exist_ok=True)
        if name != 'r3':
            for f, source in cls.source.items():
                if mutation and mutation[0] in source:
                    source = source.replace(*mutation, 1)
                (folder / f).write_text(source)
        run(CC, '-std=gnu11', '-O1', '-g', '-w', *SANITIZE, *flags, '-I', cls.tmp / 'include',
            '-I', SOURCES, '-I', DIAG, f'-DDRIVER="{folder}/lvts_thermal.c"', f'-DDT_IDS="{cls.tmp}/ids.h"',
            DIAG / 'boot_b_test.c', '-o', folder / 'test')

    def test_isolated_writes_and_control_heat(self):
        for path in PACKAGE.iterdir():
            self.assertNotRegex(path.read_text(errors='replace'), 'boot[-_]b')
        traces = []
        for name, zones in [('r3', 17), ('b', 15)]:
            out = run(self.tmp / name / 'test', 'writes', '1')
            self.assertIn(f'zones {zones} restart 1 armed 1', out)
            writes = [(int(d), int(o, 16), int(v, 16)) for d, o, v in
                      re.findall(r'W (-?\d+) (\w+) (\w+)', out)]
            traces.append([w for w in writes if w[0] >= 0 and (w[0], w[1] >> 8) != (1, 1)])
        self.assertEqual(len({(d, o >> 8) for d, o, _ in traces[1]}), 6)
        # AP sanity scans two fewer zones, so it can finish before MCU instead of after.
        for domain in (0, 1):
            self.assertEqual(*[[w for w in trace if w[0] == domain] for trace in traces])
        self.assertEqual(writes[0][0:2], (-1, 0x30))
        gpu = [(o, v) for d, o, v in writes if d == 1 and o >> 8 == 1]
        self.assertEqual([v for o, v in gpu if o == 0x150], COMMANDS)
        self.assertFalse(any(v for o, v in gpu if o in (0x10c, 0x1cc)))
        self.assertEqual(gpu[-8:], [(0x140, 0x13121110), (0x148, 0x300), (0x150, 0x810306b8),
                                    (0x104, 0x10000c), (0x108, 0x10001), (0x138, 0x492),
                                    (0x110, 0), (0x100, 0x203)])

    def test_faults(self):
        for case in ('global', 'mapping', 'mode', 'threshold', 'irq_stuck', 'memory', 'sysfs', 'pm',
                     'tssel 12 33', 'mon1 12 33', 'mon2 12 33', 'filter 12 33',
                     'trap', 'stuck', 'fallback', 'boundary', 'rgu 1 0',
                     'idle 2 0', 'initial 2 0', 'ref 3 0', 'fuse 3 0', 'golden 3 0', 'id 4 2',
                     'count 6 20', 'range 7 30', 'back0 9 32', 'back1 10 32', 'scale 12 33', 'enable 12 33'):
            with self.subTest(case=case):
                subprocess.run([self.tmp / 'b/test', *case.split()], check=True, timeout=5)
        for n in range(1, len(COMMANDS) + 1):
            with self.subTest(timeout_at=n):
                subprocess.run([self.tmp / 'b/test', 'timeout', str(n)], check=True, timeout=5)

    def test_parser(self):
        data = self.tmp / 'data'
        rates = [51, 0, 73, 0, 64, 50, 12]
        run(self.tmp / 'b/test', 'data', data, *map(str, rates))
        result = json.loads(run(sys.executable, PARSER, '--json', data))
        self.assertEqual(len(result['warnings']), 2)
        self.assertTrue(all('at or above 117 C' in msg for msg in result['warnings']))
        self.assertIn('raw distribution and CSV', result['interpretation'])
        self.assertEqual(result['gpu']['chosen'], [2760, 2740])
        self.assertEqual(result['gpu']['back'], result['gpu']['edata'])
        for c, rate in zip(result['controllers'], rates):
            self.assertAlmostEqual(c['junk'] * 100, rate, delta=2.5)
        sensor = result['controllers'][4]['sensors'][0]
        self.assertGreater(sensor['edata_echo'], 1500)
        self.assertEqual(sensor['rdata_4000'], sensor['edata_echo'])
        self.assertEqual(sensor['above_trip'], sensor['edata_echo'])
        raw = bytearray(data.read_bytes())
        header = struct.unpack_from('<I', raw, 8)[0]
        struct.pack_into('<I', raw, header - 64, 7)
        struct.pack_into('<I', raw, header + 8 + 4 * 16, 0x10000 | result['gpu']['original'][0])
        struct.pack_into('<I', raw, header - 64 + 16, 0xab000000 | result['gpu']['original'][0])
        mixed = (result['gpu']['edata'][0] + 16384) // 2
        struct.pack_into('<I', raw, header + 312 + 8 + 4 * 16, 0x10000 | mixed)
        data.write_bytes(raw)
        report = run(sys.executable, PARSER, data)
        self.assertIn('aborted at step 7', report)
        self.assertIn('possible mixture range', report)
        self.assertIn('raw distribution and CSV', report)
        result = json.loads(run(sys.executable, PARSER, '--json', data))
        self.assertEqual(result['controllers'][4]['sensors'][0]['original_echo'], 1)
        with self.assertRaises(AssertionError):
            run(sys.executable, DIAG / 'parse_boot_a.py', data)

    def test_deliberate_defects(self):
        for old, new, case in [('e[47] << 8', 'e[7] << 8', 'trap'), ('!= 0x85', '!= 0x84', 'trap'),
                               ('> 1061', '>= 1061', 'boundary'), ('>> 14);', '>> 13);', 'trap'),
                               ('if (g->back[j] != g->edata[j])', 'if (0)', 'back0 9 32'),
                               ('if (lvts_ctrl->bb_gpu) {\n\t\tif (value)', 'if (0) {\n\t\tif (value)', 'trap')]:
            with self.subTest(defect=old):
                self.assertIn(old, self.source['lvts_boot_b.h'] + self.source['lvts_thermal.c'])
                self.compile('mutant', mutation=(old, new))
                p = subprocess.run([self.tmp / 'mutant/test', *case.split()], capture_output=True, timeout=5)
                self.assertIn(b'FAIL', p.stdout)
