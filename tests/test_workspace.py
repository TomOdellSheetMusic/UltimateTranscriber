import os
import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtWidgets import QApplication
from ultimate.app import App
from ultimate import backends
from ultimate.score import Note

class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.TemporaryDirectory(); self.addCleanup(self.folder.cleanup)
        self.root_patch=patch.object(backends,'ROOT',Path(self.folder.name)); self.root_patch.start(); self.addCleanup(self.root_patch.stop)
    @classmethod
    def setUpClass(cls):
        cls.application = QApplication.instance() or QApplication([])

    def test_navigation_selection_and_score_preview(self):
        window = App()
        window.navigate(2)
        self.assertEqual(window.pages.currentIndex(), 2)
        window.model_checks['Basic Pitch'].setChecked(True)
        self.assertEqual(window.selected_models(), ['Basic Pitch'])
        window.notes = [Note(60, 0.1, 0.5, 80)]
        window.navigate(3)
        window.preview()
        self.assertEqual(window.notes_table.rowCount(), 1)
        self.assertEqual(window.notes_table.item(0, 0).text(), '60')
        window.close()

if __name__ == '__main__': unittest.main()
