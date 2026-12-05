import sys
from PySide6.QtWidgets import QApplication
from . import backends
backends.configure_portable_environment()
from .app import App

if __name__ == '__main__':
    application = QApplication(sys.argv)
    window = App()
    window.show()
    sys.exit(application.exec())
