# SPDX-License-Identifier: Apache-2.0
"""Fast, non-building checks; run with python3 -m unittest discover -s tests."""
import importlib.util
import io
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('source_archive', ROOT / 'scripts/source_archive.py')
archive_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(archive_module)
spec = importlib.util.spec_from_file_location('source_tree', ROOT / 'scripts/source_tree.py')
tree_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tree_module)
spec = importlib.util.spec_from_file_location('toolchain', ROOT / 'scripts/toolchain.py')
toolchain_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(toolchain_module)


class ScriptsTest(unittest.TestCase):
    def test_help(self):
        for script in ['build-static-mc.sh', 'verify-static-mc.sh']:
            result = subprocess.run(['bash', str(ROOT / script), '--help'], capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_bad_arguments(self):
        for args in [[], ['--unknown'], ['--jobs'], ['--source-archive', 'missing',
                     '--work-dir', '/tmp/not-created-static-mc', '--jobs', '0']]:
            result = subprocess.run(['bash', str(ROOT / 'build-static-mc.sh'), *args], capture_output=True)
            self.assertNotEqual(result.returncode, 0)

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
        self.assertEqual(tree_module.verify(), ROOT / 'vendor/mc')
        self.assertTrue((ROOT / 'vendor/mc/COPYING').is_file())
        self.assertIn('GNU GENERAL PUBLIC LICENSE', (ROOT / 'vendor/mc/COPYING').read_text())
        source = (ROOT / 'build-static-mc.sh').read_text()
        self.assertIn('scripts/source_tree.py" copy', source)
        self.assertIn('scripts/toolchain.py" check', source)
        self.assertIn('$patch_mode == patched && -n $archive', source)

    def test_source_tree_tampering_rejected(self):
        import hashlib
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'checksums').mkdir()
            (root / 'vendor/mc').mkdir(parents=True)
            source = root / 'vendor/mc/file'
            source.write_bytes(b'original')
            (root / 'checksums/mc-files.sha256').write_text(
                hashlib.sha256(b'original').hexdigest() + '  vendor/mc/file\n')
            tree_module.verify(root)
            source.write_bytes(b'changed')
            with self.assertRaises(ValueError):
                tree_module.verify(root)
            source.write_bytes(b'original')
            extra = root / 'vendor/mc/extra'
            extra.write_text('extra')
            with self.assertRaises(ValueError):
                tree_module.verify(root)
            extra.unlink()
            extra.symlink_to(source)
            with self.assertRaises(ValueError):
                tree_module.verify(root)

    def test_toolchain_lock_and_mismatch(self):
        entries = toolchain_module.load_lock(ROOT / 'toolchain/debian13-amd64.lock')
        self.assertEqual(dict(entries)['gcc-14'], '14.2.0-19')
        with patch.object(toolchain_module.subprocess, 'run') as run:
            run.return_value = subprocess.CompletedProcess([], 0, 'install ok installed\t1.2', '')
            self.assertEqual(toolchain_module.check([('example', '1.2')]), [])
            self.assertTrue(toolchain_module.check([('example', '1.3')]))
            run.return_value = subprocess.CompletedProcess([], 1, '', 'missing')
            self.assertTrue(toolchain_module.check([('example', '1.2')]))
        with tempfile.TemporaryDirectory() as temp:
            lock = Path(temp) / 'lock'
            for content in ['', 'pkg=1\npkg=2\n', 'pkg;bad=1\n']:
                lock.write_text(content)
                with self.assertRaises(ValueError):
                    toolchain_module.load_lock(lock)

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

    def test_archive_escape_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            archive = root / 'bad.tar.gz'
            with tarfile.open(archive, 'w:gz') as stream:
                member = tarfile.TarInfo('../escaped')
                member.size = 1
                stream.addfile(member, io.BytesIO(b'x'))
            destination = root / 'dest'
            destination.mkdir()
            with self.assertRaises(tarfile.FilterError):
                archive_module.extract(archive, destination)
            self.assertFalse((root / 'escaped').exists())

    def test_fixture(self):
        text = (ROOT / 'tests/fixtures/input.txt').read_text()
        expected = (ROOT / 'tests/fixtures/expected-edit.txt').read_text()
        self.assertEqual(expected, 'Добавлено в редакторе: ё Ё, проверка UTF-8.\n' + text)


if __name__ == '__main__':
    unittest.main()