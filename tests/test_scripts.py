# SPDX-License-Identifier: Apache-2.0
"""Fast, non-building checks; run with python3 -m unittest discover -s tests."""
from pathlib import Path
import hashlib
import os
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class ScriptsTest(unittest.TestCase):
    def test_help(self):
        for script in ['build.sh', 'build-static-mc.sh', 'verify-static-mc.sh']:
            result = subprocess.run(['bash', str(ROOT / script), '--help'], capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_bad_arguments(self):
        for args in [[], ['--unknown'], ['--jobs'], ['--source-archive', 'missing',
                     '--work-dir', '/tmp/not-created-static-mc', '--jobs', '0']]:
            result = subprocess.run(['bash', str(ROOT / 'build-static-mc.sh'), *args], capture_output=True)
            self.assertNotEqual(result.returncode, 0)

    def test_quick_build_bad_arguments(self):
        for args in [['--unknown'], ['--jobs'], ['--jobs', '0'],
                     ['--jobs', '-1'], ['--work-dir'], ['--work-dir', '']]:
            result = subprocess.run(['bash', str(ROOT / 'build.sh'), *args], capture_output=True)
            self.assertNotEqual(result.returncode, 0)
        source = (ROOT / 'build.sh').read_text()
        self.assertNotIn('python', source.lower())
        self.assertIn('scripts/toolchain.sh" install', source)
        self.assertIn('--proto-redir', source)

    @unittest.skipIf(os.geteuid() == 0, 'Build entry point intentionally rejects root')
    def test_quick_build_orchestration(self):
        # No APT, network, or compilation: exercise the real entry point with
        # isolated helper/command doubles. Full VM build is a separate check.
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for name in ['scripts', 'checksums', 'bin', 'home']:
                (root / name).mkdir()
            shutil.copyfile(ROOT / 'build.sh', root / 'build.sh')
            payload = b'pinned test archive'
            (root / 'checksums/libiconv.sha256').write_text(
                hashlib.sha256(payload).hexdigest() + '  libiconv-1.18.tar.gz\n')

            def script(name, body):
                path = root / name
                path.write_text('#!/bin/bash\nset -eu\n' + body + '\n')
                path.chmod(0o755)

            script('scripts/source_tree.sh', 'echo "source:$*" >> "$TRACE"')
            script('scripts/toolchain.sh', 'echo "toolchain:$*" >> "$TRACE"')
            script('bin/dpkg', 'echo amd64')
            script('bin/sudo', 'echo "apt:$*" >> "$TRACE"')
            script('bin/curl', '''echo download >> "$TRACE"
if [[ ${FAIL_DOWNLOAD:-0} == 1 ]]; then exit 22; fi
while (($#)); do
    if [[ $1 == --output ]]; then printf 'pinned test archive' > "$2"; exit; fi
    shift
done
exit 1''')
            script('build-static-mc.sh', '''echo "build:$*" >> "$TRACE"
while (($#)); do
    if [[ $1 == --work-dir ]]; then work=$2; shift 2; else shift; fi
done
mkdir -p "$work/logs" "$work/verification"
echo 0 > "$work/logs/exit-code.txt"
echo 0 > "$work/verification/exit-code.txt"''')
            env = dict(os.environ, HOME=str(root / 'home'), TRACE=str(root / 'trace'),
                       PATH=str(root / 'bin') + ':' + os.environ['PATH'])

            def run(work, **extra):
                return subprocess.run(['bash', str(root / 'build.sh'), '--work-dir', str(work)],
                                      env=dict(env, **extra), capture_output=True, text=True)

            first = run(root / 'first')
            self.assertEqual(first.returncode, 0, first.stderr)
            self.assertIn('verification passed', first.stdout)
            cache = root / 'home/mc-inputs/libiconv-1.18.tar.gz'
            self.assertEqual(cache.read_bytes(), payload)
            second = run(root / 'second')
            self.assertEqual(second.returncode, 0, second.stderr)
            self.assertEqual((root / 'trace').read_text().count('download\n'), 1)
            trace = (root / 'trace').read_text()
            self.assertNotEqual(run(root / 'first').returncode, 0)
            self.assertEqual((root / 'trace').read_text(), trace)
            cache.write_bytes(b'corrupt')
            self.assertNotEqual(run(root / 'corrupt').returncode, 0)
            self.assertFalse((root / 'corrupt').exists())
            cache.unlink()
            self.assertNotEqual(run(root / 'failed', FAIL_DOWNLOAD='1').returncode, 0)
            self.assertFalse(cache.exists())
            self.assertEqual(list(cache.parent.glob('.libiconv-download.*')), [])

    def test_patch_and_linkage_modes_validated(self):
        for option in ['--patch-mode', '--linkage']:
            result = subprocess.run(['bash', str(ROOT / 'build-static-mc.sh'),
                                     '--source-archive', '/missing', '--work-dir', '/tmp/not-created-static-mc',
                                     option, 'invalid'], capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(b'Invalid', result.stderr)

    def test_series_and_license_boundary(self):
        names = (ROOT / 'patches/series').read_text().splitlines()
        self.assertEqual(names[:2], ['0001-preserve-incomplete-multibyte-at-eof.patch',
                                    '0002-correct-utf16-editor-io.patch'])
        self.assertEqual(len(names), len(set(names)))
        for name in names:
            patch = (ROOT / 'patches' / name).read_text()
            self.assertIn('GPL-2.0-or-later', patch)
            self.assertNotIn('SPDX-License-Identifier: Apache', patch)

    def test_build_documents_safe_default_and_baseline(self):
        result = subprocess.run(['bash', str(ROOT / 'build-static-mc.sh'), '--help'], capture_output=True)
        self.assertEqual(result.returncode, 0)
        self.assertIn(b'patched (default)', result.stdout)
        self.assertIn(b'unpatched', result.stdout)
        self.assertIn(b'dynamic', result.stdout)

    def test_static_codecs_are_pinned_and_cover_archive_callers(self):
        source = (ROOT / 'build-static-mc.sh').read_text()
        self.assertIn('--enable-extra-encodings', source)
        self.assertIn('--disable-shared', source)
        self.assertIn('--wrap=iconv_open,--wrap=iconv,--wrap=iconv_close', source)
        self.assertIn('--libiconv-archive', source)
        checksum = (ROOT / 'checksums/libiconv.sha256').read_text().split()[0]
        self.assertEqual(checksum, '3b08f5f4f9b4eb82f151a7040bfd6fe6c6fb922efe4b1659c66ea933276965e8')
        wrapper = (ROOT / 'scripts/iconv-wrap.c').read_text()
        for name in ['open', 'close']:
            self.assertIn('return libiconv_'+name, wrapper)
        self.assertNotIn('return __real_', wrapper)

    def test_vendored_source_manifest(self):
        subprocess.run(['bash', str(ROOT / 'scripts/source_tree.sh'), 'check'], check=True)
        self.assertTrue((ROOT / 'vendor/mc/COPYING').is_file())
        self.assertIn('GNU GENERAL PUBLIC LICENSE', (ROOT / 'vendor/mc/COPYING').read_text())
        source = (ROOT / 'build-static-mc.sh').read_text()
        self.assertIn('scripts/source_tree.sh" copy', source)
        self.assertIn('scripts/toolchain.sh" check', source)
        self.assertIn('$patch_mode == patched && -n $archive', source)

    def test_shell_source_and_toolchain_helpers(self):
        subprocess.run(['bash', str(ROOT / 'tests/test_build_helpers.sh')], check=True)
        source = (ROOT / 'build-static-mc.sh').read_text()
        self.assertNotIn('python3', source)
        lock = (ROOT / 'toolchain/debian13-amd64.lock').read_text()
        self.assertNotIn('python3', lock)
        self.assertNotIn('libglib2.0-dev=', lock)

    def test_dynamic_binary_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            result = subprocess.run(['bash', str(ROOT / 'verify-static-mc.sh'),
                                     '/bin/true', str(Path(temp) / 'report')], capture_output=True)
            self.assertNotEqual(result.returncode, 0)

    def test_checksum_mismatch_does_not_create_work(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            archive = root / 'wrong.tar.gz'
            archive.write_bytes(b'not the pinned archive')
            work = root / 'work'
            result = subprocess.run(['bash', str(ROOT / 'build-static-mc.sh'),
                                     '--source-archive', str(archive), '--work-dir', str(work)],
                                    capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(work.exists())

    def test_existing_report_not_overwritten(self):
        with tempfile.TemporaryDirectory() as temp:
            sentinel = Path(temp) / 'keep.txt'
            sentinel.write_text('keep')
            result = subprocess.run(['bash', str(ROOT / 'verify-static-mc.sh'),
                                     '/bin/true', temp], capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(sentinel.read_text(), 'keep')

    def test_fixture(self):
        text = (ROOT / 'tests/fixtures/input.txt').read_text()
        expected = (ROOT / 'tests/fixtures/expected-edit.txt').read_text()
        self.assertEqual(expected, 'Добавлено в редакторе: ё Ё, проверка UTF-8.\n' + text)


if __name__ == '__main__':
    unittest.main()