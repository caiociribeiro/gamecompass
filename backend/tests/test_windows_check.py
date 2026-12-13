"""Grafias do sistema operacional publicadas na Steam que o motor precisa reconhecer."""

import unittest

from app.services.recommendation_engine import windows_check


class WindowsSpellingTests(unittest.TestCase):
    def test_abbreviated_or_misspelled_windows_is_recognized(self):
        # Textos reais do catálogo: Overcooked! 2 (mínimo e recomendado) e Dead Space.
        for text in ('WIN7-64 bit', 'Win7 -64 bit', 'Window 10 64-bit +', 'Windows7', 'WinXP'):
            with self.subTest(text=text):
                self.assertIs(windows_check(text, '10')['ok'], True)

    def test_recognized_spelling_still_rejects_an_older_windows(self):
        self.assertIs(windows_check('Win11 64-bit', '10')['ok'], False)
        self.assertIs(windows_check('Window 11', '10')['ok'], False)

    def test_words_that_only_start_with_win_are_not_versions(self):
        self.assertIsNone(windows_check('Winamp 5', '11')['ok'])

    def test_specific_build_on_the_same_version_stays_pending(self):
        self.assertIsNone(windows_check('Win10 version 1909', '10')['ok'])


if __name__ == '__main__':
    unittest.main()
