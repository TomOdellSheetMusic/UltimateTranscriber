import sys
from PySide6.QtWidgets import QApplication
from .app import App

if __name__ == '__main__':
    application = QApplication(sys.argv)
    window = App()
    window.show()
    sys.exit(application.exec())
