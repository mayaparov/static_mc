#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Check the ordinary viewer fixture without launching MC."""
import unittest
import check_mc_unicode


class SelectionTest(unittest.TestCase):
    def test_valid_cyrillic_fixture(self):
        text = check_mc_unicode.TEXT
        self.assertEqual(text.encode('utf-8').decode('utf-8'), text)
        self.assertIn('Привет', text)
        self.assertTrue(text.endswith('\n'))


if __name__ == '__main__':
    unittest.main()
