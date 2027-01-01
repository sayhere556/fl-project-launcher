import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import app


class DesktopTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "Studio"
        self.settings = Path(tmp.name) / "local" / "settings.json"
        for key, val in [("LOCAL", Path(tmp.name)), ("HOME", self.settings.parent),
                         ("WORD_BANK", self.settings.parent / "WordBank.txt")]:
            override = patch.object(app, key, val)
            override.start()
            self.addCleanup(override.stop)
        target = patch.object(app, "SETTINGS", self.settings)
        target.start()
        self.addCleanup(target.stop)

    def test_settings_preserve_lists_and_counter(self):
        app.save_settings("demo", str(self.root), True)
        config = self.root / "Config"
        (config / "ProjectCounter.txt").write_text("0041")
        (config / "RecordingClients.txt").write_text("Guest")
        app.save_settings("New Alias", str(self.root), False)
        self.assertEqual((config / "ProjectCounter.txt").read_text(), "0041")
        self.assertEqual((config / "RecordingClients.txt").read_text(), "Guest")
        self.assertFalse(json.loads(self.settings.read_text())["keep_source"])

    def test_shortcuts(self):
        app.save_settings("demo", str(self.root), True)
        for mode in app.p.MODES:
            with patch.object(app.p, "run") as run:
                app.main([mode])
                args = run.call_args.args[0]
                self.assertEqual((args.mode, args.root, args.producer), (mode, self.root, "demo"))
                self.assertTrue(args.keep_source)

    def test_first_run_cancel(self):
        with patch.object(app, "menu", return_value=None):
            self.assertEqual(app.main([]), 0)
        self.assertFalse(self.settings.exists())

    def test_invalid_fields(self):
        for alias, folder in [("", str(self.root)), ("A + B", str(self.root)), ("demo","relative")]:
            with self.assertRaises(ValueError):
                app.save_settings(alias, folder, True)
        self.assertFalse(self.settings.exists())
