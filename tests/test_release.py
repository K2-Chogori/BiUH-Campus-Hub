import sys
import unittest
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory
from src import windows


class PackagedWindows(unittest.TestCase):
    def test_executable_startup(self):
        with patch.object(sys,'frozen',True,create=True):
            self.assertEqual(windows.target(),(Path(sys.executable),None))
            self.assertEqual(windows.startup_command(),f'"{sys.executable}" --autostart')

    def test_executable_shortcut(self):
        with TemporaryDirectory() as root, patch.object(sys,'frozen',True,create=True):
            link=Path(root)/'Test folder'/'Hub.lnk'
            with patch.object(windows,'shortcut_paths',return_value={'desktop':link}):
                self.assertTrue(windows.shortcut('desktop'))
                self.assertTrue(link.exists())
                self.assertFalse(windows.shortcut('desktop'))
