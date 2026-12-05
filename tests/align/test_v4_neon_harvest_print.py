"""Neon N6-6 (RL-247 section 1.1): harvest_off pack and unpack print no byte totals."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import random
import shutil
import sys
import tempfile
import unittest

from joulewise.align.apple import harvest_offload
from scripts import align_v4_harvest_off as off
from tests.align import test_v4_next_arm_packet as packet_fixture


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value))


def cli(*args):
    with redirect_stdout(io.StringIO()) as stdout, redirect_stderr(io.StringIO()) as stderr:
        status = off.main(list(map(str, args)))
    if status:
        raise AssertionError(stderr.getvalue())
    return json.loads(stdout.getvalue())


class TransportOutputTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('zstd'), 'zstd CLI required')
    def test_pack_and_unpack_stdout_reveal_no_member_size(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / 'source'
            source.mkdir()
            fixture = packet_fixture.Scenario(source)
            (source / '.venv/bin').mkdir(parents=True)
            (source / '.venv/bin/python').symlink_to(sys.executable)
            fixture.write('.gitignore', b'.venv/\n')
            fixture.commit()
            staged, terminal, manifest = root / 'session', root / 'terminal', root / 'manifest.json'
            write(terminal / 'night/result.json', {'verdict': 'GO'})
            public = []
            real_sizes = []
            for sample_bytes in (10_123, 24_771):
                write(staged / 'session.json', {'session_id': 'align-v4-synthetic',
                      'measurement_root': str(staged), 'source_measurement_root': str(source),
                      'plan_path': str(staged / 'plan.json')})
                write(staged / 'plan.json', {'custody_root': str(terminal)})
                runs = staged / 'runs'
                for run_id, size in (('benign-10', 2024), ('sabotage-11', sample_bytes), ('benign-12', 2781)):
                    target = runs / run_id / 'raw' / 'synthetic-sample-stream'
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(random.Random(size).randbytes(size))
                result = cli('finalize-manifest', '--session-root', staged, '--out', manifest)
                pack = root / 'transport'
                packed = cli('pack', '--session-root', staged, '--out', pack, '--threads', 2,
                             '--finalized-manifest', manifest)
                transport = json.loads((pack / harvest_offload.MANIFEST).read_bytes())
                real_sizes.append((transport['bytes'], transport['payload']['size']))
                shutil.rmtree(staged)
                receipt = root / 'receipt.json'
                restored = cli('unpack', '--offload', pack, '--finalized-manifest', manifest,
                               '--finalized-sha256', result['sha256'], '--window-id', 'W1', '--receipt-out', receipt)
                self.assertEqual((runs / 'sabotage-11/raw/synthetic-sample-stream').stat().st_size, sample_bytes)
                self.assertEqual(set(json.loads(receipt.read_bytes())),
                                 {'schema', 'window', 'plan_id', 'finalized_manifest_sha256'})
                for printed in (packed, restored):
                    self.assertFalse({'bytes', 'payload_bytes'} & set(printed), printed)
                    self.assertEqual(printed['sizes'], off.SIZE_WITHHELD)
                # RL-247 section 1.3 leaves the printed wall time; the two digests name different payloads.
                public.append([{k: v for k, v in printed.items()
                                if k not in ('elapsed_s', 'payload_sha256', 'finalized_manifest_sha256')}
                               for printed in (packed, restored)])
                shutil.rmtree(pack)
                manifest.unlink()
                receipt.unlink()
            before, after = real_sizes
            self.assertEqual(after[0] - before[0], 24_771 - 10_123)
            self.assertNotEqual(before[1], after[1])
            self.assertEqual(*public)


if __name__ == '__main__':
    unittest.main()
