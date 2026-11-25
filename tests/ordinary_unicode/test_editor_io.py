#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Offline checks of the ordinary editor adapter and its valid fixtures."""
import unittest
import run_editor_io


class EditorIOTest(unittest.TestCase):
    def test_valid_unicode_fixtures(self):
        for text in run_editor_io.cases():
            self.assertEqual(text.encode('utf-8').decode('utf-8'), text)

    def test_actual_extracted_editor_roundtrips(self):
        self.assertEqual(run_editor_io.run(), 22)


if __name__ == '__main__':
    unittest.main()
