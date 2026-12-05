import sys
import time
import unittest
from PySide6.QtWidgets import QApplication
from ultimate import backends
from ultimate.app import App

class TaskUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import os
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        cls.application = QApplication.instance() or QApplication([])

    def test_cancel_enables_starting_another_task(self):
        window=App()
        window.task(lambda: backends.run([sys.executable,'-u','-c','import time; print("ready", flush=True); time.sleep(60)'],window.log,job=window.job),'Test operation')
        deadline=time.monotonic()+10
        while time.monotonic()<deadline and 'ready' not in window.logview.toPlainText():
            self.application.processEvents(); time.sleep(.02)
        self.assertIn('ready',window.logview.toPlainText())
        window.cancel_task()
        deadline=time.monotonic()+10
        while window.busy and time.monotonic()<deadline:
            self.application.processEvents(); time.sleep(.02)
        self.assertFalse(window.busy)
        self.assertIn('Cancelled',window.status.text())
        window.task(lambda: None,'Next operation')
        deadline=time.monotonic()+5
        while window.busy and time.monotonic()<deadline:
            self.application.processEvents(); time.sleep(.02)
        self.assertEqual(window.status.text(),'Finished: Next operation')
        window.close()

if __name__ == '__main__': unittest.main()
