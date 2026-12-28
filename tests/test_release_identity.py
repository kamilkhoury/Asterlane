import unittest

from asterlane import __version__, __build__
from asterlane.desktop import check_identity, main


class DesktopIdentity(unittest.TestCase):
    def test_matching_desktop(self):
        info = dict(CFBundleIdentifier="local.asterlane.monitor",
                    CFBundleVersion=__build__, AsterlaneVersion=__version__)
        check_identity(info)
        for key in info:
            with self.subTest(key=key), self.assertRaises(ValueError):
                check_identity({**info, key: "different"})

    def test_reject_injection_and_unexpected_options(self):
        for args in ([], ["bundle", "--processes"], ["bundle", "--self-test", "--other"]):
            with self.assertRaises(SystemExit):
                main(args)
