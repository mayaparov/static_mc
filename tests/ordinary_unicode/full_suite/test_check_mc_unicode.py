#!/usr/bin/env python3
"""Offline harness regression tests. No MC, GUI or VM required."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).with_name('check_mc_unicode.py')
spec = importlib.util.spec_from_file_location('mc_check', SCRIPT)
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


class PlanTests(unittest.TestCase):
    def test_ids_unique_and_actions_covered(self):
        cases = audit.scenarios()
        self.assertGreaterEqual(len(cases), 100)
        self.assertEqual(len(cases), len({c['id'] for c in cases}))
        actions = {c['action'] for c in cases}
        for action in ['reopen', 'copy', 'rename', 'charset-save', 'fragmented', 'search']:
            self.assertIn(action, actions)

    def test_safe_fixture_bounds(self):
        for data in audit.fixtures().values():
            self.assertLess(len(data), 128 * 1024)
            self.assertNotIn(b'\x1b', data)
        self.assertTrue(audit.fixtures()['truncated'].endswith(b'\xd0'))
        with self.assertRaises(UnicodeDecodeError):
            audit.fixtures()['truncated'].decode()

    def test_historical_fixture_ids(self):
        cases = {c['id']: c for c in audit.scenarios()}
        self.assertEqual(cases['F16']['fixture'], 'truncated')
        self.assertEqual(cases['F17']['fixture'], 'nul')

    def test_locale_encoding_matrix_coverage(self):
        matrix = [c for c in audit.scenarios() if c['id'].startswith('M-')]
        self.assertEqual(len(matrix), 89)
        self.assertEqual(len([c for c in matrix if c['id'].startswith('M-U')]), 48)
        self.assertEqual(len([c for c in matrix if c['id'].startswith('M-L')]), 30)
        for c in matrix:
            self.assertTrue(c['required_locale'])
            self.assertIn(c['encoding'], audit.MATRIX_CHARSET)
            text = c.get('fixture_text', audit.RUSSIAN_ALPHABET)
            self.assertEqual(text.encode(c['encoding']).decode(c['encoding']), text)
            if c['id'].startswith(('M-L', 'M-W')):
                self.assertEqual(c['oracle'], 'observe')
                self.assertEqual(c['expected_charmap'], c['display_encoding'])

    def test_unavailable_legacy_locale_blocked_before_launch(self):
        c = next(c for c in audit.scenarios() if c['id'].startswith('M-L01'))
        with tempfile.TemporaryDirectory() as d:
            with patch.object(audit, 'locale_probe', return_value={'setlocale': None, 'charmap': 'ANSI_X3.4-1968'}), \
                 patch.object(audit, 'Session') as session:
                with self.assertRaises(audit.Blocked):
                    audit.execute(c, Path('/unused/mc'), Path(d), SimpleNamespace(trace=False))
                session.assert_not_called()

    def test_locale_matrix_english_messages_do_not_override_ctype(self):
        c = next(c for c in audit.scenarios() if c['id'].startswith('M-U01'))
        env = audit.environment('/tmp/test', c['env'])
        self.assertNotIn('LC_ALL', env)
        self.assertEqual(env['LANG'], 'en_US.UTF-8')
        self.assertEqual(env['LC_MESSAGES'], 'C')
        self.assertEqual(audit.MATRIX_CHARSET['CP866'], b'9')
        self.assertEqual(audit.MATRIX_CHARSET['ISO-8859-5'], b'3')

    def test_legacy_session_uses_explicit_decoder(self):
        try:
            import pyte
        except ImportError:
            self.skipTest('PTY decoder test requires optional pyte')
        audit.pyte = pyte
        with tempfile.TemporaryDirectory() as d:
            payload = audit.RUSSIAN_UPPER.encode('cp866')
            code = 'import os;os.write(1,' + repr(payload) + ')'
            s = audit.Session(Path(d), [sys.executable, '-c', code],
                              audit.environment(d), 24, 80, 3, 1, 'CP866')
            try:
                s.drain(.2)
                self.assertIn(audit.RUSSIAN_UPPER, s.snapshot('initial'))
            finally:
                result = s.close()
            self.assertEqual(result['exit'], 0)

    def test_utf8_session_decoder_preserves_fragmented_cyrillic(self):
        try:
            import pyte
        except ImportError:
            self.skipTest('PTY decoder test requires optional pyte')
        audit.pyte = pyte
        code = 'import os,time;os.write(1,b"\\xd0");time.sleep(.08);os.write(1,b"\\x81")'
        with tempfile.TemporaryDirectory() as d:
            s = audit.Session(Path(d), [sys.executable, '-c', code],
                              audit.environment(d), 24, 80, 3, 1)
            try:
                s.drain(.3)
                self.assertIn('Ё', s.snapshot('initial'))
                self.assertNotIn('\ufffd', s.snapshot('decoded'))
            finally:
                result = s.close()
            self.assertEqual(result['exit'], 0)

    def test_russian_alphabet_complete(self):
        self.assertEqual(len(audit.RUSSIAN_UPPER), 33)
        self.assertEqual(len(audit.RUSSIAN_LOWER), 33)
        self.assertEqual(audit.RUSSIAN_UPPER.lower(), audit.RUSSIAN_LOWER)
        self.assertEqual(set(audit.RUSSIAN_LOWER),
                         {chr(c) for c in range(0x430, 0x450)} | {'ё'})
        self.assertEqual(len(set(audit.RUSSIAN_UPPER + audit.RUSSIAN_LOWER)), 66)

    def test_alphabet_scenarios_cover_each_pair_and_encoding(self):
        cases = audit.scenarios()
        pairs = [c['alphabet_pair'] for c in cases if c['action'] == 'alphabet-pair']
        self.assertEqual(pairs, [u + l for u, l in zip(audit.RUSSIAN_UPPER, audit.RUSSIAN_LOWER)])
        alphabet = [c for c in cases if c['id'].startswith('A-')]
        self.assertEqual(len(alphabet), 45)
        for encoding in audit.CHARSET:
            data = audit.RUSSIAN_ALPHABET.encode(encoding)
            self.assertEqual(data.decode(encoding), audit.RUSSIAN_ALPHABET)
            for mode in ['viewer', 'editor']:
                c = next(c for c in alphabet if c['id'] == f'A-{encoding}-{mode}')
                self.assertEqual(c['fixture'], 'alphabet')
                self.assertEqual(c['required_lines'], [audit.RUSSIAN_UPPER, audit.RUSSIAN_LOWER])
        filename = next(c['filename'] for c in alphabet if c['id'] == 'A-path-copy')
        self.assertLessEqual(len(filename.encode()), 255)

    def test_pair_intermediate_corruption_cannot_be_hidden_by_final_restore(self):
        try:
            import pyte
        except ImportError:
            self.skipTest('execute oracle check requires optional pyte')
        case = next(c for c in audit.scenarios() if c['id'] == 'A-pair-07')
        class FakeSession:
            def __init__(self, directory, *args):
                self.directory = directory
                self.process = SimpleNamespace(poll=lambda: None)
                self.saves = 0
            def drain(self, *args):
                pass
            def send(self, *args):
                pass
            def snapshot(self, label):
                return 'editor'
            def close(self):
                return dict(exit=0, forced=False)
        def fake_save(session):
            # First operation is broken; later steps hide it by restoring the file.
            values = [b'broken', b'[]\n', '[Ёё]\n'.encode(), '[Ёё]\n'.encode()]
            (session.directory / 'текст с пробелом.txt').write_bytes(values[session.saves])
            session.saves += 1
        with tempfile.TemporaryDirectory() as d:
            args = SimpleNamespace(trace=False, timeout=20, pace=1)
            with patch.object(audit, 'Session', FakeSession), patch.object(audit, 'save', fake_save), \
                 patch.object(audit, 'locale_probe', return_value={'setlocale': 'C.UTF-8', 'charmap': 'UTF-8'}), \
                 patch.object(audit, 'pyte', pyte):
                result = audit.execute(case, Path('/unused/mc'), Path(d), args)
            self.assertTrue(result['exact_bytes'])
            self.assertEqual(result['status'], 'FAIL')
            self.assertFalse(result['checks']['alphabet_checkpoints'][0]['exact'])

    def test_model_requires_lowercase_yo_not_just_uppercase_line(self):
        try:
            import pyte
        except ImportError:
            self.skipTest('execute oracle check requires optional pyte')
        case = next(c for c in audit.scenarios() if c['id'] == 'A-UTF-8-viewer')
        class FakeSession:
            def __init__(self, *args):
                self.process = SimpleNamespace(poll=lambda: None)
            def drain(self, *args):
                pass
            def send(self, *args):
                pass
            def snapshot(self, label):
                return audit.RUSSIAN_ALPHABET.replace('ё', 'c')
            def close(self):
                return dict(exit=0, forced=False)
        with tempfile.TemporaryDirectory() as d:
            args = SimpleNamespace(trace=False, timeout=20, pace=1)
            with patch.object(audit, 'Session', FakeSession), \
                 patch.object(audit, 'select_charset', return_value=audit.RUSSIAN_ALPHABET.replace('ё', 'c')), \
                 patch.object(audit, 'locale_probe', return_value={'setlocale': 'C.UTF-8', 'charmap': 'UTF-8'}), \
                 patch.object(audit, 'pyte', pyte):
                result = audit.execute(case, Path('/unused/mc'), Path(d), args)
            self.assertTrue(result['exact_bytes'])
            self.assertEqual(result['status'], 'FAIL')
            self.assertTrue(result['checks']['required_lines_present'][audit.RUSSIAN_UPPER])
            self.assertFalse(result['checks']['required_lines_present'][audit.RUSSIAN_LOWER])

    def test_environment_does_not_inherit_user_settings(self):
        with patch.dict(os.environ, {'MC_HOME': '/secret', 'LC_ALL': 'invalid'}):
            env = audit.environment('/tmp/test', {'LANG': None, 'LC_CTYPE': 'C.UTF-8'})
        self.assertNotIn('MC_HOME', env)
        self.assertNotIn('LANG', env)
        self.assertEqual(env['LC_ALL'], 'C.UTF-8')

    def test_libc_locale_probe_not_python_coercion(self):
        probe = audit.locale_probe(audit.environment('/tmp/test', {'LANG': 'C', 'LC_ALL': 'C'}))
        self.assertEqual(probe['setlocale'], 'C')
        self.assertNotEqual(probe['charmap'], 'UTF-8')
        self.assertFalse(probe['mc_LANG_suffix'])

    def test_utf8_alias_probe(self):
        probe = audit.locale_probe(audit.environment('/tmp/test', {'LANG': 'C.utf8', 'LC_ALL': 'C.utf8'}))
        if not probe.get('setlocale'):
            self.skipTest('C.utf8 unavailable')
        self.assertEqual(probe['charmap'], 'UTF-8')
        self.assertFalse(probe['mc_LANG_suffix'])

    def test_list_no_dependency_or_binary_needed(self):
        p = subprocess.run([sys.executable, str(SCRIPT), '--list', '--only', 'Q-UTF'], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(len(p.stdout.splitlines()), 3)

    def test_bad_filter_rejected(self):
        p = subprocess.run([sys.executable, str(SCRIPT), '--list', '--only', 'not-a-case'], capture_output=True)
        self.assertEqual(p.returncode, 2)

    def test_hotkey_does_not_send_enter(self):
        class Fake:
            def __init__(self):
                self.inputs = []
            def send(self, data, wait):
                self.inputs.append(data)
            def snapshot(self, label):
                return 'Choose codepage' if label == 'charset-dialog' else 'CP: UTF-16LE'
        s = Fake()
        audit.select_charset(s, 'UTF-16LE')
        self.assertEqual(s.inputs, [b'\x14', b'e'])

    def test_wrong_dialog_is_driver_error(self):
        class Fake:
            def send(self, *args):
                pass
            def snapshot(self, *args):
                return 'editor without dialog'
        with self.assertRaises(audit.DriverError):
            audit.select_charset(Fake(), 'UTF-8')

    def test_clipped_save_confirmation_is_accepted(self):
        class Fake:
            def __init__(self):
                self.inputs = []
            def send(self, data, wait):
                self.inputs.append(data)
            def snapshot(self, label):
                return 'Save file\nsave file? : /long/path\n[ Save ]  [ Cancel ]' if label == 'save-dialog' else 'editor'
        session = Fake()
        audit.save(session)
        self.assertEqual(session.inputs, [audit.KEY['save'], b'\r'])

    def test_metadata_command_timeout(self):
        result = audit.command([sys.executable, '-c', 'import time;time.sleep(3)'], timeout=.1)
        self.assertIn('error', result)

    def test_json_roundtrip_escapes_terminal_sequences(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'result.json'
            audit.write_json(p, {'text': '\x1b[2JЯ'})
            self.assertNotIn('\x1b', p.read_text())
            self.assertEqual(json.loads(p.read_text())['text'], '\x1b[2JЯ')

    def test_session_records_and_reaps_process(self):
        try:
            import pyte
        except ImportError:
            self.skipTest('PTY lifecycle check requires optional pyte')
        audit.pyte = pyte
        with tempfile.TemporaryDirectory() as d:
            directory = Path(d)
            s = audit.Session(directory, [sys.executable, '-c',
                'import os,time;os.write(1,"Привет\\n".encode());time.sleep(10)'],
                audit.environment(d), 24, 80, 3, 1)
            try:
                s.drain(.15)
                self.assertIn('Привет', s.snapshot('initial'))
            finally:
                result = s.close()
            self.assertTrue(result['forced'])
            self.assertIsNotNone(s.process.poll())
            self.assertTrue((directory / 'terminal.raw').is_file())
            self.assertTrue((directory / 'events.json').is_file())


if __name__ == '__main__':
    unittest.main()