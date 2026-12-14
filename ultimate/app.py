"""Qt desktop workspace for UltimateTranscriber."""
import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
import traceback
from pathlib import Path
import mido

from PySide6.QtCore import QObject, Qt, Signal, QUrl, QTimer, QProcess
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout,
    QFrame, QGridLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMainWindow,
    QMessageBox, QPushButton, QScrollArea, QSpinBox, QStackedWidget, QTableWidget,
    QTableWidgetItem, QTextEdit, QTextBrowser, QVBoxLayout, QWidget, QTabWidget, QDialog, QInputDialog,
)
from . import backends, score, cleanup, model_catalog, youtube, updates, sheet_library

MODELS = {
    "Basic Pitch": ("basic-pitch", "A lightweight starting point for individual instruments."),
    "Transkun": ("transkun", "Specialized transcription for piano performances."),
    "MuScriptor small": ("muscriptor", "Multi-instrument transcription; best choice for CPU."),
    "MuScriptor medium": ("muscriptor", "Multi-instrument transcription with a larger model."),
    "MuScriptor large": ("muscriptor", "Largest MuScriptor model; a GPU is recommended."),
    "MR-MT3": ("mt3", "Multi-instrument transcription with MR-MT3."),
    "MT3 PyTorch": ("mt3", "Multi-instrument transcription with MT3 PyTorch."),
    "YourMT3": ("mt3", "Multi-track transcription with YourMT3."),
    "Music-to-MIDI - YourMT3+": ("music-to-midi", "Automatic setup: 26.71 GiB download plus extraction; Windows and NVIDIA GPU required. Some included components have restricted or unclear licenses."),
    "Music-to-MIDI - MIROS": ("music-to-midi", "Automatic setup: 26.71 GiB download plus extraction; Windows and NVIDIA GPU required. MIROS has no declared upstream license."),
}

STYLE = """
QMainWindow, QWidget { background: #f5f5f1; color: #242d34; font-family: 'Segoe UI'; font-size: 13px; }
QFrame#sidebar { background: #172d35; }
QFrame#sidebar QLabel { background: transparent; color: #d3e2e0; }
QLabel#brand { color: #ffffff; font-size: 19px; font-weight: 700; }
QLabel#sidebarHint { color: #95b0ad; font-size: 12px; }
QPushButton#nav { color: #c3d5d3; background: transparent; text-align: left; border: 0; border-radius: 8px; padding: 12px 14px; font-weight: 600; }
QPushButton#nav:checked { color: white; background: #345960; }
QPushButton#nav:hover { background: #284950; }
QLabel#eyebrow { color: #567b75; font-size: 11px; font-weight: 700; letter-spacing: 1px; }
QLabel#title { font-size: 30px; font-weight: 700; color: #172d35; }
QLabel#subtitle { color: #647278; font-size: 14px; }
QLabel#section { font-size: 17px; font-weight: 700; color: #20363a; }
QLabel#muted { color: #69797c; }
QFrame#card { background: #ffffff; border: 1px solid #e0e7e4; border-radius: 12px; }
QFrame#card QLabel, QFrame#card QCheckBox { background: transparent; }
QPushButton { background: #ffffff; border: 1px solid #cbd9d5; border-radius: 7px; padding: 9px 14px; font-weight: 600; }
QPushButton:hover { background: #ecf4f1; }
QPushButton:disabled { color: #9aa8a6; background: #edf1ef; border-color: #dce5e2; }
QPushButton#primary { background: #176f63; color: white; border: 0; padding: 10px 18px; }
QPushButton#primary:hover { background: #12594f; }
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox { background: white; border: 1px solid #cbd9d5; border-radius: 6px; padding: 7px; }
QTableWidget, QTextEdit { background: white; border: 1px solid #e0e7e4; border-radius: 8px; gridline-color: #edf1ef; selection-background-color: #cce4dd; selection-color: #173a35; }
QHeaderView::section { background: #f2f6f4; border: 0; padding: 8px; color: #58706d; font-weight: 600; }
QTableWidget#catalogTable QHeaderView::section { border-right: 1px solid #b5c9c2; }
QTabWidget#catalogTabs::pane { border: 0; background: transparent; }
QTabWidget#catalogTabs QTabBar { background: transparent; border: 0; }
QTabWidget#catalogTabs QTabBar::tab { background: #edf3f0; color: #58706d; border: 1px solid #d5e2dd; padding: 9px 20px; margin-right: 4px; border-top-left-radius: 7px; border-top-right-radius: 7px; font-weight: 600; }
QTabWidget#catalogTabs QTabBar::tab:selected { background: #d3eee4; color: #12594f; border-color: #86b9aa; }
QTabWidget#catalogTabs QTabBar::tab:hover:!selected { background: #dfece7; }
QCheckBox { spacing: 9px; font-weight: 600; }
QCheckBox::indicator { width: 16px; height: 16px; border: 1px solid #8da7a0; border-radius: 4px; background: white; }
QCheckBox::indicator:checked { background: #176f63; border: 1px solid #176f63; image: none; }
QCheckBox::indicator:hover { border: 1px solid #176f63; }
QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button { width: 0px; border: 0; }
"""

DARK_STYLE = STYLE + """
QMainWindow, QWidget { background: #182327; color: #e3eeeb; }
QFrame#sidebar { background: #10191d; }
QLabel#title, QLabel#section { color: #eff8f5; }
QLabel#subtitle, QLabel#muted { color: #a9bfba; }
QLabel#eyebrow { color: #8acbbc; }
QFrame#card { background: #233338; border: 1px solid #3c5051; }
QPushButton { background: #2a3d40; color: #e5f1ee; border: 1px solid #506764; }
QPushButton:hover { background: #3a5555; }
QPushButton:disabled { color: #718986; background: #253438; border-color: #3d504e; }
QPushButton#primary { background: #278a78; color: white; }
QPushButton#primary:hover { background: #37a08c; }
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QComboBox QAbstractItemView { background: #1c2b2f; color: #eef7f4; border: 1px solid #4d6561; selection-background-color: #376e62; }
QTableWidget, QTextEdit { background: #1c2b2f; color: #eef7f4; border: 1px solid #405752; gridline-color: #354845; selection-background-color: #386e62; selection-color: white; }
QHeaderView::section { background: #293d3d; color: #c1d9d2; }
QTableWidget#catalogTable QHeaderView::section { border-right: 1px solid #6b8981; }
QTabWidget#catalogTabs::pane { background: transparent; }
QTabWidget#catalogTabs QTabBar::tab { background: #293d3d; color: #b6ccc6; border-color: #405752; }
QTabWidget#catalogTabs QTabBar::tab:selected { background: #75c4ad; color: #102e27; border-color: #75c4ad; }
QTabWidget#catalogTabs QTabBar::tab:hover:!selected { background: #38514e; }
QCheckBox::indicator { background: #1c2b2f; border: 1px solid #83a29a; }
QCheckBox::indicator:checked { background: #4ab39a; border: 1px solid #4ab39a; }
QScrollArea { border: 0; }
"""

class Events(QObject):
    log = Signal(str)
    done = Signal(str)
    failed = Signal(str)
    catalog = Signal(object)
    progress = Signal(float, float, str)
    gpu_report = Signal(str)
    activity = Signal(str)
    audio_ready = Signal(str)
    alignment_ready = Signal(object)
    transcription_results = Signal(object)
    neural_hands_ready = Signal(object)
    update_status = Signal(str)
    update_ready = Signal(str, str)
    style_report = Signal(str)


def label(text, name=None, wrap=False):
    widget = QLabel(text)
    if name: widget.setObjectName(name)
    widget.setWordWrap(wrap)
    return widget


def button(text, action, primary=False):
    widget = QPushButton(text)
    if primary: widget.setObjectName('primary')
    widget.clicked.connect(action)
    return widget


def card():
    frame = QFrame(); frame.setObjectName('card')
    layout = QVBoxLayout(frame); layout.setContentsMargins(20, 18, 20, 18); layout.setSpacing(10)
    return frame, layout


class CatalogTable(QTableWidget):
    def __init__(self):
        super().__init__(0, 3)
        self.setObjectName('catalogTable')
        self.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self._viewport_width = 0

    def showEvent(self, event):
        super().showEvent(event)
        QTimer.singleShot(0, self.fit_columns)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        QTimer.singleShot(0, self.fit_columns)

    def fit_columns(self):
        width = self.viewport().width()
        if width <= 0 or width == self._viewport_width:
            return
        if not self._viewport_width:
            self.setColumnWidth(0, int(width * 0.45))
            self.setColumnWidth(1, int(width * 0.35))
            self.setColumnWidth(2, width - self.columnWidth(0) - self.columnWidth(1))
        else:
            self.setColumnWidth(2, max(self.horizontalHeader().minimumSectionSize(), self.columnWidth(2) + width - self._viewport_width))
        self._viewport_width = width


class App(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('UltimateTranscriber'); self.resize(1240, 850); self.setMinimumSize(900, 650)
        self.events = Events(); self.events.log.connect(self.append_log); self.events.done.connect(self.task_done)
        self.events.failed.connect(self.task_failed); self.events.catalog.connect(self.show_catalog); self.events.progress.connect(self.update_progress)
        self.events.gpu_report.connect(lambda report: QMessageBox.information(self, 'pymss device check', report))
        self.events.activity.connect(self.add_activity)
        self.events.audio_ready.connect(self.use_downloaded_audio)
        self.events.alignment_ready.connect(self.apply_alignment)
        self.events.transcription_results.connect(self.show_transcription_results)
        self.events.neural_hands_ready.connect(self.apply_neural_hands)
        self.events.update_status.connect(self.update_status_changed)
        self.events.update_ready.connect(self.update_downloaded)
        self.events.style_report.connect(self.add_activity)
        self.update_cancel = threading.Event(); self.update_running = False; self.update_path = ''; self.update_digest = ''
        self.busy = False; self.job = None; self.task_label = ''; self.started_at = 0; self.progress_label = ''; self.last_activity_progress = -1; self.catalog = []; self.catalog_root = ''; self.catalog_requested = False; self._updating_catalog = False; self.stem_checks = []; self.notes = []
        self.task_log = []; self.last_error = ''
        self.audio_path = ''; self.output_path = str(backends.ROOT / 'outputs'); self.device = 'cpu'; self.theme = 'Light'; self.music_to_midi_cli = ''; self.locations = {}; self.model_stems = {}
        self.midi_path = ''; self.midi_loaded_path = ''; self.midi_tempos = [(0.0,500000)]; self.midi_meter = (4,4); self.alignment = None; self.alignment_dirty = False; self.pre_alignment_bpm = 120; self.preview_tempos = None; self.preview_meter = (4,4)
        self.midi_events=[]; self.vocal_tracks=set(); self.preview_events=[]; self.preview_channels=[]; self.midi_key=None; self.midi_instruments={}; self.preview_instruments={}; self.cleanup_dirty=False; self.hands_assigned=False
        self.settings_path = backends.ROOT / 'data' / 'settings.json'
        self.catalog_cache_path = backends.ROOT / 'data' / 'pymss-catalog.json'
        try:
            settings = json.loads(self.settings_path.read_text(encoding='utf-8'))
            self.output_path = settings.get('output_path') or self.output_path
            self.audio_path = settings.get('audio_path', '') if isinstance(settings.get('audio_path', ''), str) else ''
            self.midi_path = settings.get('midi_path', '') if isinstance(settings.get('midi_path', ''), str) else ''
            self.device = settings.get('device', 'cpu')
            self.theme = settings.get('theme', 'Light')
            self.music_to_midi_cli = settings.get('music_to_midi_cli', '')
            self.locations = settings.get('locations', {}) if isinstance(settings.get('locations', {}), dict) else {}
            self.model_stems = {k: v for k, v in settings.get('model_stems', {}).items() if isinstance(k, str) and isinstance(v, list) and all(isinstance(s, str) for s in v)} if isinstance(settings.get('model_stems'), dict) else {}
        except (OSError, ValueError, TypeError):
            pass
        self.setStyleSheet(DARK_STYLE if self.theme == 'Dark' else STYLE)
        root = QWidget(); self.setCentralWidget(root); outer = QHBoxLayout(root); outer.setContentsMargins(0,0,0,0); outer.setSpacing(0)
        sidebar = QFrame(); sidebar.setObjectName('sidebar'); sidebar.setFixedWidth(225)
        side = QVBoxLayout(sidebar); side.setContentsMargins(20,28,20,20); side.setSpacing(8)
        side.addWidget(label('ULTIMATE', 'brand')); side.addWidget(label('TRANSCRIBER', 'sidebarHint')); side.addSpacing(38)
        self.nav = []
        for index, text in enumerate(['Overview', 'Separate audio', 'Transcribe', 'Refine score', 'Organize sheets']):
            nav = QPushButton(f'{index + 1:02}   {text}'); nav.setObjectName('nav'); nav.setCheckable(True)
            nav.clicked.connect(lambda checked=False, i=index: self.navigate(i)); side.addWidget(nav); self.nav.append(nav)
        side.addStretch(); side.addWidget(label('YOUR WORKSPACE', 'sidebarHint'))
        side.addWidget(label('Audio stays on your computer.\nModels download when needed.', 'sidebarHint', True))
        outer.addWidget(sidebar)
        right = QWidget(); right_layout = QVBoxLayout(right); right_layout.setContentsMargins(32,26,32,20); right_layout.setSpacing(12); outer.addWidget(right,1)
        top = QHBoxLayout(); self.source_label = label('No audio selected', 'muted'); self.source_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        top.addWidget(self.source_label,1); top.addWidget(button('YouTube link', self.youtube_dialog)); top.addWidget(button('Choose audio', self.choose_audio)); top.addWidget(button('Open output', self.open_output)); top.addWidget(button('Updates', self.show_updates)); top.addWidget(button('Settings', self.show_settings)); right_layout.addLayout(top)
        self.pages = QStackedWidget(); right_layout.addWidget(self.pages,1)
        self.build_overview(); self.build_separation(); self.build_transcription(); self.build_score(); self.build_sheet_library()
        if self.audio_path:
            self.source_label.setText('Audio: '+Path(self.audio_path).name); self.overview_source.setText(self.audio_path)
        cached = model_catalog.load_cache(self.catalog_cache_path)
        if cached: self.show_catalog(cached, persist=False); self.catalog_requested = True
        activity = QHBoxLayout(); status_text = QVBoxLayout(); status_text.setSpacing(2)
        self.status = label('Ready', 'section', True); self.activity_detail = label('', 'muted', True)
        status_text.addWidget(self.status); status_text.addWidget(self.activity_detail); activity.addLayout(status_text,1)
        self.cancel_button = button('Cancel task', self.cancel_task); self.cancel_button.setEnabled(False); activity.addWidget(self.cancel_button)
        self.copy_error_button = button('Copy error details', self.copy_error); self.copy_error_button.setEnabled(False); activity.addWidget(self.copy_error_button)
        activity.addWidget(button('Open detailed log', self.open_log)); right_layout.addLayout(activity)
        self.log_window = QDialog(self, Qt.WindowType.Window | Qt.WindowType.WindowMinMaxButtonsHint | Qt.WindowType.WindowCloseButtonHint)
        self.log_window.setWindowTitle('UltimateTranscriber - Detailed log'); self.log_window.resize(900,600)
        log_layout=QVBoxLayout(self.log_window); log_layout.addWidget(label('Detailed diagnostic log','section'))
        self.logview=QTextEdit(); self.logview.setReadOnly(True); self.logview.document().setMaximumBlockCount(20000); log_layout.addWidget(self.logview)
        log_actions=QHBoxLayout(); log_actions.addStretch(); log_actions.addWidget(button('Save log...',self.save_log)); log_layout.addLayout(log_actions)
        self.build_updates_window()
        self.timer=QTimer(self); self.timer.timeout.connect(self.update_elapsed); self.timer.start(1000)
        self.add_activity('Ready. Dependencies and models are prepared automatically when needed.')
        self.navigate(0)
        if self.midi_path:
            self.midi_label.setText(self.midi_path); self.overview_midi.setText(self.midi_path)
        if backends.FROZEN and os.name == 'nt': QTimer.singleShot(4000, self.check_updates)

    def build_updates_window(self):
        self.updates_window=QDialog(self, Qt.WindowType.Window | Qt.WindowType.WindowCloseButtonHint)
        self.updates_window.setWindowTitle('Application updates'); self.updates_window.resize(520,260)
        layout=QVBoxLayout(self.updates_window); layout.addWidget(label('Application updates','section'))
        self.update_channel=QComboBox(); self.update_channel.addItems(['Nightly', 'Stable (not available yet)'])
        self.update_channel.model().item(1).setEnabled(False)
        layout.addWidget(label('Update channel','muted')); layout.addWidget(self.update_channel)
        self.update_message=label('Checks for nightly updates and downloads them automatically.','muted',True); layout.addWidget(self.update_message)
        layout.addWidget(label('Nightly builds may change frequently. Downloads are verified against GitHub’s SHA-256 digest.','muted',True))
        row=QHBoxLayout(); self.update_check_button=button('Check now',self.check_updates); row.addWidget(self.update_check_button)
        self.update_install_button=button('Install update',self.open_update,True); self.update_install_button.setEnabled(False); row.addWidget(self.update_install_button); layout.addLayout(row)
    def show_updates(self):
        self.updates_window.setStyleSheet(DARK_STYLE if self.theme == 'Dark' else STYLE)
        self.updates_window.show(); self.updates_window.raise_(); self.updates_window.activateWindow()
    def update_status_changed(self, message):
        if message: self.update_message.setText(message)
        if not self.update_running: self.update_check_button.setEnabled(True)
    def update_downloaded(self, path, digest):
        self.update_path=path; self.update_digest=digest; self.update_install_button.setEnabled(True)
        installed=(backends.APP_DIR/'installed.flag').is_file()
        self.update_install_button.setText('Install update' if installed else 'Open download folder')
        self.update_message.setText('Update downloaded and verified. '+('Install it when you are ready.' if installed else 'Extract the ZIP to update your portable copy.'))
        self.add_activity('A nightly update is ready. Open Updates to continue.')
    def check_updates(self):
        if self.update_running: return
        if os.name != 'nt': self.update_message.setText('Automatic updates are available for Windows builds.'); return
        self.update_running=True; self.update_check_button.setEnabled(False); self.update_message.setText('Checking GitHub for a nightly update...')
        self.update_install_button.setEnabled(False); self.update_path=''; self.update_digest=''
        installed=(backends.APP_DIR/'installed.flag').is_file()
        def work():
            try:
                asset=updates.find_nightly(installed, updates.current_commit(backends.RESOURCES))
                if not asset:
                    message='You are using the latest nightly build.'
                else:
                    self.events.update_status.emit('Downloading the nightly update...')
                    last=[0.0]
                    def progress(done,total):
                        now=time.monotonic()
                        if now-last[0] >= 1 or done == total:
                            self.events.update_status.emit(f'Downloading update: {done / total * 100:.0f}%'); last[0]=now
                    path=updates.download_update(asset,backends.ROOT/'data'/'updates',progress,self.update_cancel)
                    self.events.update_ready.emit(str(path),asset['digest']); message=''
            except Exception as exc:
                message='Update check failed: '+str(exc)
            finally:
                self.update_running=False
                self.events.update_status.emit(message)
        threading.Thread(target=work,daemon=True).start()
    def open_update(self):
        if not self.update_path: return
        path=Path(self.update_path)
        try:
            if not path.is_file() or updates.file_hash(path) != self.update_digest: raise ValueError('The downloaded update is missing or has changed. Check for updates again.')
            if not (backends.APP_DIR/'installed.flag').is_file():
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent))); return
            if self.busy: raise ValueError('Finish or cancel the current task before installing an update.')
            started, _ = QProcess.startDetached(str(path), [])
            if not started: raise RuntimeError('Windows could not start the installer.')
            self.close()
        except (OSError, ValueError, RuntimeError) as exc: QMessageBox.warning(self,'Unable to open update',str(exc))

    def page(self, eyebrow, title, description, scroll=False):
        page = QWidget(); layout = QVBoxLayout(page); layout.setContentsMargins(0,12,0,0); layout.setSpacing(13)
        layout.addWidget(label(eyebrow, 'eyebrow')); layout.addWidget(label(title, 'title')); layout.addWidget(label(description, 'subtitle', True)); layout.addSpacing(8)
        if scroll:
            container=QScrollArea(); container.setWidgetResizable(True); container.setFrameShape(QFrame.Shape.NoFrame)
            page.setMinimumHeight(570); container.setWidget(page); self.pages.addWidget(container)
        else:
            self.pages.addWidget(page)
        return layout

    def navigate(self, index):
        self.pages.setCurrentIndex(index)
        for i, item in enumerate(self.nav): item.setChecked(i == index)
        if index == 3 and self.midi_path and self.midi_loaded_path != self.midi_path:
            self.load_midi(self.midi_path, notify=False)
        if index == 1 and not self.catalog_requested:
            if backends.executable('pymss','pymss').exists(): self.load_catalog()
            elif not self.busy: self.install('pymss')

    def build_sheet_library(self):
        layout = self.page('SHEET MUSIC', 'Organize your sheets', 'Create a verified library copy and inspect page margins and possible duplicates. Originals stay in place.')
        frame, box = card()
        box.addWidget(label('Source folder', 'section'))
        self.sheet_source = QLineEdit(); self.sheet_source.setReadOnly(True)
        row = QHBoxLayout(); row.addWidget(self.sheet_source, 1); row.addWidget(button('Choose folder', self.choose_sheet_source)); box.addLayout(row)
        box.addWidget(label('The new library preserves folder names and file contents. The report flags possible issues for review. Suitable PNG scans with marks near an edge also get a separate padded copy. Notation is not interpreted.', 'muted', True))
        self.sheet_reflow = QCheckBox('Create MuseScore layout candidates by removing forced system breaks (review required)'); box.addWidget(self.sheet_reflow)
        box.addWidget(button('Create library and report', self.create_sheet_library, True))
        box.addWidget(button('Engrave a MusicXML score to PDF', self.engrave_existing_score))
        layout.addWidget(frame); layout.addStretch()

    def engrave_existing_score(self):
        source, _ = QFileDialog.getOpenFileName(self, 'Choose a MusicXML score', '', 'MusicXML (*.musicxml *.xml)')
        if not source: return
        destination, _ = QFileDialog.getSaveFileName(self, 'Save engraved PDF', str(Path(source).with_suffix('.pdf')), 'PDF (*.pdf)')
        if not destination: return
        if not Path(destination).suffix: destination += '.pdf'
        def work():
            self.prepare_backend('score-pdf')
            backends.run([str(backends.python_for('score-pdf')), str(backends.RESOURCES/'ultimate'/'browser_engrave_worker.py'), source, destination], self.log, job=self.job, progress=self.events.progress.emit)
        self.task(work, 'Engraving sheet music')

    def choose_sheet_source(self):
        folder = QFileDialog.getExistingDirectory(self, 'Choose sheet music folder')
        if folder: self.sheet_source.setText(folder)

    def create_sheet_library(self):
        source = self.sheet_source.text()
        if not source:
            QMessageBox.warning(self, 'Choose a folder', 'Choose the folder containing your sheet music first.'); return
        parent = QFileDialog.getExistingDirectory(self, 'Choose where to create the new library')
        if not parent: return
        name, accepted = QInputDialog.getText(self, 'New library', 'Name for the new library folder:', text='Sheet Music Library')
        if not accepted: return
        if not name or Path(name).name != name or name in ('.', '..'):
            QMessageBox.warning(self, 'Invalid name', 'Enter a single folder name.'); return
        destination = Path(parent) / name
        reflow = self.sheet_reflow.isChecked()
        def work():
            try:
                report = sheet_library.organize(source, destination, lambda: self.job.cancelled.is_set(), reflow=reflow)
            except InterruptedError:
                raise backends.JobCancelled()
            self.log(f"Library created: {destination}\n{len(report['files'])} files. Open report.md for findings.\n")
            self.events.activity.emit(f"Library created: {destination}. Open report.md for findings.")
        self.task(work, 'Organizing sheet music')

    def build_overview(self):
        layout = self.page('YOUR PROJECT', 'From audio to an editable score', 'Choose a song, then follow the steps that fit your music. You can also start with an existing MIDI file.', scroll=True)
        source, box = card(); box.addWidget(label('1  Choose your audio', 'section'))
        self.overview_source = label('No file selected yet', 'muted'); box.addWidget(self.overview_source)
        row=QHBoxLayout(); row.addWidget(button('Choose an audio file', self.choose_audio, True)); row.addWidget(button('Import YouTube link',self.youtube_dialog)); row.addWidget(button('Update YouTube downloader',self.update_youtube)); row.addStretch(); box.addLayout(row); layout.addWidget(source)
        midi_row=QHBoxLayout(); self.overview_midi=label('No MIDI selected for cleanup','muted',True); midi_row.addWidget(self.overview_midi,1); midi_row.addWidget(button('Choose MIDI',self.open_midi)); box.addLayout(midi_row)
        steps = QHBoxLayout()
        for title, description, action, target in [
            ('2  Separate', 'Isolate vocals, drums, bass or other parts before transcription.', 'Explore separation', 1),
            ('3  Transcribe', 'Turn audio into MIDI with one or more transcription models.', 'Choose models', 2),
            ('4  Refine', 'Clean up notes, adjust timing and export an editable score.', 'Open score tools', 3)]:
            frame, inner = card(); inner.addWidget(label(title, 'section')); inner.addWidget(label(description, 'muted', True)); inner.addStretch()
            inner.addWidget(button(action, lambda checked=False, i=target: self.navigate(i))); steps.addWidget(frame)
        layout.addLayout(steps,1)
        layout.addWidget(label('Tip: skip separation when your recording already contains one instrument.', 'muted', True))

    def build_separation(self):
        layout = self.page('STEP 02 / OPTIONAL', 'Separate your audio', 'Choose a model and the parts you want to keep. Model weights download automatically on first use.')
        frame, box = card(); row=QHBoxLayout(); row.addWidget(label('Find a separation model', 'section')); row.addStretch()
        row.addWidget(button('Prepare engine', lambda: self.install('pymss'))); row.addWidget(button('Refresh model lists', self.load_catalog)); box.addLayout(row)
        gpu_row=QHBoxLayout(); gpu_row.addWidget(label('NVIDIA GPU: install CUDA support once, then use Auto or CUDA in Settings.', 'muted', True),1)
        gpu_row.addWidget(button('Check GPU', self.check_pymss_gpu)); gpu_row.addWidget(button('Set up NVIDIA GPU', self.setup_pymss_gpu)); box.addLayout(gpu_row)
        self.search = QLineEdit(); self.search.setPlaceholderText('Search by name, instrument or architecture…'); self.search.textChanged.connect(self.filter_catalog); box.addWidget(self.search)
        self.catalog_tabs=QTabWidget(); self.catalog_tabs.setObjectName('catalogTabs'); self.catalog_tabs.tabBar().setDrawBase(False); self.catalog_tables=[]
        for name in ('Downloaded', 'Available'):
            table=CatalogTable(); table.setHorizontalHeaderLabels(['Model','Available parts','Architecture'])
            table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows); table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
            table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers); table.verticalHeader().hide(); table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
            table.setShowGrid(False); table.verticalHeader().setDefaultSectionSize(38); table.setAlternatingRowColors(True)
            table.itemSelectionChanged.connect(self.select_catalog_model)
            self.catalog_tables.append(table); self.catalog_tabs.addTab(table,name)
        self.catalog_tabs.currentChanged.connect(self.select_catalog_model)
        box.addWidget(self.catalog_tabs,1); layout.addWidget(frame,1)
        self.stems_frame, self.stems_box=card(); self.selected_model = label('Select a model above', 'section'); self.stems_box.addWidget(self.selected_model)
        self.stems_box.addWidget(label('The catalog does not specify model weight licenses. Check the original model publisher before use.', 'muted', True))
        self.stems_row = QHBoxLayout(); self.stems_box.addLayout(self.stems_row)
        actions=QHBoxLayout(); self.download_button=button('Download model',self.download_model); self.download_button.setEnabled(False); actions.addWidget(self.download_button); actions.addStretch(); self.separate_button=button('Separate audio',self.run_separation,True); self.separate_button.setEnabled(False); actions.addWidget(self.separate_button); self.stems_box.addLayout(actions)
        layout.addWidget(self.stems_frame)

    def build_transcription(self):
        layout = self.page('STEP 03', 'Choose how to transcribe', 'Selected models each transcribe the same audio, one at a time. Compare their separate results in the output folder.')
        scroll=QScrollArea(); scroll.setWidgetResizable(True); scroll.setFrameShape(QFrame.Shape.NoFrame); contents=QWidget(); grid=QGridLayout(contents); grid.setContentsMargins(0,0,0,0); grid.setSpacing(10)
        self.model_checks = {}; self.model_status = {}
        for index,(name,(backend,description)) in enumerate(MODELS.items()):
            frame, box = card(); check=QCheckBox(name); self.model_checks[name]=check; box.addWidget(check); box.addWidget(label(description,'muted',True))
            state='Available' if self.backend_available(backend) else 'Install before use'
            self.model_status[name] = label(state.replace('Install before use','Prepared automatically on first use'),'eyebrow'); box.addWidget(self.model_status[name]); grid.addWidget(frame,index//2,index%2)
        scroll.setWidget(contents); layout.addWidget(scroll,1)
        row=QHBoxLayout(); row.addWidget(label('MuScriptor requires Hugging Face access; its weights are non-commercial.','muted',True),1)
        row.addWidget(button('Model licenses',self.show_model_licenses)); row.addWidget(button('Prepare selected',self.install_selected)); row.addWidget(button('Transcribe audio',self.run_transcription,True)); layout.addLayout(row)

    def show_model_licenses(self):
        dialog=QDialog(self); dialog.setWindowTitle('Model and project licenses'); dialog.resize(780,600)
        layout=QVBoxLayout(dialog); view=QTextBrowser(); view.setOpenExternalLinks(True)
        view.setMarkdown((backends.RESOURCES/'MODEL_LICENSES.md').read_text(encoding='utf-8'))
        layout.addWidget(view); dialog.exec()

    def build_score(self):
        layout = self.page('STEP 04', 'Refine your score', 'Open a MIDI, adjust the cleanup controls, and export a file you can edit in notation software.')
        frame, box=card(); row=QHBoxLayout(); self.midi_label=label('No MIDI selected','muted'); row.addWidget(self.midi_label,1); row.addWidget(button('Open MIDI',self.open_midi)); box.addLayout(row)
        self.result_row=QHBoxLayout(); self.result_picker=QComboBox(); self.result_picker.setVisible(False); self.result_picker.activated.connect(self.use_transcription_result); self.result_row.addWidget(self.result_picker,1); box.addLayout(self.result_row)
        form=QGridLayout(); self.settings={}
        controls=[('Minimum note length (beats)', 'minimum', 0, 0, 16, 2),('Minimum velocity','velocity',0,0,127,0),('Timing grid (beats)','grid',0.25,0,16,2),('Quantize strength','strength',1,0,1,2),('Hand split (MIDI pitch)','split',60,0,127,0),('Maximum voices (0 = all)','poly',0,0,128,0),('Export tempo (BPM)','bpm',120,1,400,0)]
        for index,(title,key,value,minimum,maximum,decimals) in enumerate(controls):
            spin=QDoubleSpinBox() if decimals else QSpinBox(); spin.setRange(minimum,maximum); spin.setValue(value)
            if decimals: spin.setDecimals(decimals); spin.setSingleStep(.05)
            self.settings[key]=spin; form.addWidget(label(title,'muted'),(index//4)*2,index%4); form.addWidget(spin,(index//4)*2+1,index%4)
        box.addLayout(form); self.split_check=QCheckBox('Assign piano hands using the split pitch'); box.addWidget(self.split_check)
        title_row=QHBoxLayout(); title_row.addWidget(label('Score title','muted')); self.score_title=QLineEdit(); self.score_title.setPlaceholderText('Uses the MIDI filename'); title_row.addWidget(self.score_title,1); box.addLayout(title_row)
        align_row=QHBoxLayout(); self.alignment_meter=QComboBox(); self.alignment_meter.addItems(['Auto meter','4/4','3/4']); align_row.addWidget(self.alignment_meter)
        self.alignment_downbeat=QDoubleSpinBox(); self.alignment_downbeat.setRange(-1,36000); self.alignment_downbeat.setSpecialValueText('Auto downbeat'); self.alignment_downbeat.setValue(-1); self.alignment_downbeat.setSuffix(' s'); self.alignment_downbeat.setDecimals(2); self.alignment_downbeat.setToolTip('Optional time in seconds of a known downbeat in the selected audio.'); align_row.addWidget(self.alignment_downbeat)
        self.alignment_meter.currentIndexChanged.connect(self.alignment_settings_changed); self.alignment_downbeat.valueChanged.connect(self.alignment_settings_changed)
        align_row.addWidget(button('Align bars to selected audio',self.align_bars)); align_row.addWidget(button('Clear alignment',self.clear_alignment)); align_row.addStretch(); box.addLayout(align_row)
        self.alignment_label=label('Bar alignment is off. Select the matching original audio and a MIDI to detect beats and downbeats.','muted',True); box.addWidget(self.alignment_label)
        self.build_cleanup_options()
        for control in self.settings.values(): control.valueChanged.connect(self.cleanup_settings_changed)
        self.split_check.toggled.connect(self.cleanup_settings_changed)
        row=QHBoxLayout(); row.addWidget(button('More cleanup options',self.show_cleanup_options)); row.addWidget(button('Preview cleanup',self.preview)); row.addStretch(); row.addWidget(button('Export MIDI',lambda:self.export(False))); row.addWidget(button('Export MusicXML',lambda:self.export(True),True)); box.addLayout(row); layout.addWidget(frame)
        self.notes_table=QTableWidget(0,5); self.notes_table.setHorizontalHeaderLabels(['Pitch','Start (beats)','Length (beats)','Velocity','Part'])
        self.notes_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch); self.notes_table.verticalHeader().hide(); layout.addWidget(self.notes_table,1)
        layout.addWidget(label('Edit cells after previewing; export uses the edited values. Keep your original MIDI.', 'muted'))

    def build_cleanup_options(self):
        from PySide6.QtWidgets import QDialogButtonBox
        self.cleanup_window=QDialog(self); self.cleanup_window.setWindowTitle('More cleanup options'); self.cleanup_window.resize(620,700)
        outer=QVBoxLayout(self.cleanup_window); scroll=QScrollArea(); scroll.setWidgetResizable(True); content=QWidget(); form=QFormLayout(content)
        self.smooth_check=QCheckBox('Join nearby short fragments of the same pitch'); self.smooth_gap=QSpinBox(); self.smooth_gap.setRange(0,200); self.smooth_gap.setValue(30); self.smooth_gap.setSuffix(' ms')
        self.smooth_check.setToolTip('Skips drums, vocal tracks and channels with sustain or pitch bends. May merge intentional repeats.')
        form.addRow(self.smooth_check,self.smooth_gap)
        self.minimum_ms=QSpinBox(); self.minimum_ms.setRange(0,200); self.minimum_ms.setSuffix(' ms'); self.minimum_ms.setSpecialValueText('Off'); form.addRow('Remove notes shorter than',self.minimum_ms)
        self.quiet_check=QCheckBox('Remove very quiet notes; preserve close repeats'); self.quiet_velocity=QSpinBox(); self.quiet_velocity.setRange(1,127); self.quiet_velocity.setValue(15); form.addRow(self.quiet_check,self.quiet_velocity)
        self.triplet_check=QCheckBox('Detect triplet rhythms when quantizing'); form.addRow(self.triplet_check)
        self.pedal_check=QCheckBox('Shorten likely pedal-held tails'); self.pedal_check.setToolTip('Requires sustain-pedal events. Key-release times are estimates.'); form.addRow(self.pedal_check)
        self.pedal_melody_check=QCheckBox('Also clarify pedal-sustained melody (experimental)'); form.addRow(self.pedal_melody_check)
        self.pedal_extend_check=QCheckBox('Estimate sounding lengths for left-hand notes using pedal'); self.pedal_extend_check.setToolTip('Opt-in: extends notation to pedal release or the next repeated pitch. This estimates sounding duration, not how long a key was held; review changes against the original. Requires hand assignment and sustain events.'); form.addRow(self.pedal_extend_check)
        self.auto_hands_check=QCheckBox('Estimate piano hands using pitch and hand reach'); self.auto_hands_check.setToolTip('Estimates hand assignment; review the result. Takes precedence over a fixed split.'); form.addRow(self.auto_hands_check)
        form.addRow(button('Assign hands with Piano SVSep (experimental)',self.neural_hands))
        form.addRow(label('The neural option downloads a large CPU runtime and model on first use (several GB of disk space). Checkpoint terms were not independently confirmed; see Model licenses. Review the assigned hands.','muted',True))
        self.prefer_right_check=QCheckBox('Prefer right hand for nearby simultaneous notes'); form.addRow(self.prefer_right_check)
        self.move_left_chords_check=QCheckBox('Also consider notes in left-hand chords'); form.addRow(self.move_left_chords_check)
        self.prefer_right_check.setToolTip('Used with automatic or neural hand assignment.'); self.move_left_chords_check.setToolTip('Used with the nearby right-hand preference.')
        self.simplify_hands_check=QCheckBox('Simplify hand reach (may remove notes)'); form.addRow(self.simplify_hands_check)
        self.keep_tempos_check=QCheckBox('Preserve MIDI performance tempo changes'); self.keep_tempos_check.setChecked(True); self.keep_tempos_check.toggled.connect(self.update_tempo_control); form.addRow(self.keep_tempos_check)
        form.addRow(button('Estimate constant tempo from note attacks',self.estimate_score_tempo))
        self.xml_tempos_check=QCheckBox('Keep performance tempo changes in MusicXML playback'); self.xml_tempos_check.setChecked(True); form.addRow(self.xml_tempos_check)
        self.show_tempos_check=QCheckBox('Show performance tempo changes in the score'); form.addRow(self.show_tempos_check)
        self.freely_check=QCheckBox('Mark the score “Freely”'); form.addRow(self.freely_check)
        self.pedal_marks_check=QCheckBox('Show sustain-pedal markings in MusicXML'); form.addRow(self.pedal_marks_check)
        self.hide_short_pedal_check=QCheckBox('Hide pedal presses shorter than 3/8 beat in the score'); self.hide_short_pedal_check.setToolTip('The pedal directions remain in MusicXML but do not print. Very short presses can be musically meaningful; turn this off to display every detected transition.'); form.addRow(self.hide_short_pedal_check)
        self.hide_empty_voice_rests_check=QCheckBox('Hide filler rests in otherwise empty voices'); self.hide_empty_voice_rests_check.setChecked(True); self.hide_empty_voice_rests_check.setToolTip('Keeps the rests and their timing in MusicXML but hides rests for an inactive voice when another voice is playing on the same staff.'); form.addRow(self.hide_empty_voice_rests_check)
        self.hide_covered_voice_rests_check=QCheckBox('Hide secondary rests covered by another voice'); self.hide_covered_voice_rests_check.setChecked(True); self.hide_covered_voice_rests_check.setToolTip('Keeps timing and note values. Hides a secondary voice rest only while another voice sounds throughout it; review voice clarity.'); form.addRow(self.hide_covered_voice_rests_check)
        self.hide_all_secondary_rests_check=QCheckBox('Hide all rests outside the first voice on each staff'); self.hide_all_secondary_rests_check.setToolTip('Overrides the two rest options above. Hides every rest outside the lowest-numbered voice of each staff; timing remains in MusicXML. This may conceal meaningful voice rests.'); form.addRow(self.hide_all_secondary_rests_check)
        self.trim_opening_bars_check=QCheckBox('Remove complete empty bars before the first note'); self.trim_opening_bars_check.setToolTip('Opt-in: shifts the score and exported MIDI earlier by whole bars and adjusts controller and tempo events. The source MIDI is preserved.'); form.addRow(self.trim_opening_bars_check)
        self.clarify_meter_check=QCheckBox('Clarify 4/4 midpoint ties and avoid multiple dots'); self.clarify_meter_check.setChecked(True); self.clarify_meter_check.setToolTip('Splits supported notes with ties after voices are assigned. Unsupported notation is left for review.'); form.addRow(self.clarify_meter_check)
        self.key_picker=QComboBox(); self.key_picker.addItems(['From MIDI','Auto estimate','None','C','G','D','A','E','B','F#','C#','F','Bb','Eb','Ab','Db','Gb','Cb','Am','Em','Bm','F#m','C#m','G#m','D#m','A#m','Dm','Gm','Cm','Fm','Bbm','Ebm','Abm']); form.addRow('Score key',self.key_picker)
        self.pdf_picker=QComboBox(); self.pdf_picker.addItems(['Automatic renderer (Chrome or Edge)','MuseScore 4']); form.addRow('PDF renderer',self.pdf_picker)
        form.addRow(label('The automatic PDF renderer downloads its own dependencies on first use. MuseScore is optional.','muted',True))
        form.addRow(label('These options are estimates. Preview and review changes; the original MIDI is preserved.','muted',True))
        form.addRow(button('Learn duration style from a finished score', lambda: self.reference_style(False)))
        form.addRow(button('Test a style profile on another finished score', lambda: self.reference_style(True)))
        self.style_allow_experimental_check=QCheckBox('Allow experimental style drafts when validation has not passed'); self.style_allow_experimental_check.setToolTip('The candidate can be worse than the baseline. Original MIDI and the current preview are preserved; a change report is saved beside the draft.'); form.addRow(self.style_allow_experimental_check)
        form.addRow(button('Create a reference-style draft from the preview', self.reference_style_draft))
        form.addRow(label('DuET code: MIT. DuET model weights: CC BY-NC 4.0 (attribution required; noncommercial use only). The first setup downloads about 409 MiB of weights plus the CPU runtime and dependencies. See Model licenses for links.','muted',True))
        form.addRow(button('Download and prepare DuET model', self.download_duet_model))
        form.addRow(button('Generate DuET predictions for the open MIDI', self.generate_duet_predictions))
        form.addRow(button('Create AI duration review draft from DuET predictions', self.duet_duration_draft))
        form.addRow(label('Experimental DuET draft: generate predictions for the open MIDI first, then select that prediction folder.','muted',True))
        form.addRow(label('Experimental: select the matching audio and its transcription first. The tool learns or tests duration proposals; it does not change your notes. A separate-song test is needed to assess generalization.','muted',True))
        tools_row=QHBoxLayout(); tools_row.addWidget(button('Save note review',self.save_note_review)); tools_row.addWidget(button('Compare MIDI',self.compare_midi)); tools_row.addWidget(button('Export PDF',self.export_pdf)); form.addRow(tools_row)
        scroll.setWidget(content); outer.addWidget(scroll); buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Close); buttons.rejected.connect(self.cleanup_window.close); outer.addWidget(buttons)
        self.settings['bpm'].setEnabled(False)
        for control in (self.smooth_check,self.quiet_check,self.triplet_check,self.pedal_check,self.pedal_melody_check,self.pedal_extend_check,self.trim_opening_bars_check,self.auto_hands_check,self.prefer_right_check,self.move_left_chords_check,self.simplify_hands_check,self.keep_tempos_check):
            control.toggled.connect(self.cleanup_settings_changed)
        for control in (self.smooth_gap,self.minimum_ms,self.quiet_velocity): control.valueChanged.connect(self.cleanup_settings_changed)
    def reference_style(self, validate):
        if not self.midi_path or not Path(self.midi_path).is_file() or not self.audio_path or not Path(self.audio_path).is_file():
            QMessageBox.warning(self,'Reference style','Select the matching audio and open its transcription MIDI first.'); return
        profile_path=''
        if validate:
            profile_path,_=QFileDialog.getOpenFileName(self.cleanup_window,'Choose a trained style profile','','JSON files (*.json)')
            if not profile_path: return
        reference,_=QFileDialog.getOpenFileName(self.cleanup_window,'Choose the finished score for this recording','','MuseScore files (*.mscz *.mscx)')
        if not reference: return
        destination,_=QFileDialog.getSaveFileName(self.cleanup_window,'Save style evaluation' if validate else 'Save trained style profile','','JSON files (*.json)')
        if not destination: return
        if not Path(destination).suffix: destination += '.json'
        protected=[self.audio_path,self.midi_path,reference]+([profile_path] if profile_path else [])
        if any(Path(destination).resolve()==Path(p).resolve() for p in protected):
            QMessageBox.warning(self,'Choose another file','Save the result to a new file to preserve the inputs.'); return
        audio=self.audio_path; midi=self.midi_path; device=self.device
        def work():
            from . import style_profile
            self.prepare_backend('beat-this')
            result=[]; self.events.activity.emit('Detecting beats for reference style analysis...')
            model=backends.ROOT/'data'/'models'/'beat-this'/'final0.ckpt'
            backends.run([str(backends.python_for('beat-this')),str(backends.RESOURCES/'ultimate'/'beat_worker.py'),audio,str(model),device],self.log,job=self.job,progress=self.events.progress.emit,result=result.append)
            if len(result)!=1 or not isinstance(result[0],dict): raise ValueError('Beat detection returned no usable result.')
            if validate:
                profile=json.loads(Path(profile_path).read_text(encoding='utf-8-sig'))
                report=style_profile.validate(profile,reference,midi,result[0].get('beats',[]))
                output=dict(profile); output['independent_validation']=report
                metrics=report['metrics']; summary=f"Style test: {metrics['suggestions']} suggestions; quality gate {'passed' if report['gate_passed'] else 'not passed'}."
            else:
                output=style_profile.calibrate(reference,midi,result[0].get('beats',[]))
                metrics=output['cross_validation']; summary=f"Style profile: {output['alignment']['matched_notes']} matched notes, {metrics['suggestions']} held-out-section suggestions. Separate-song validation needed."
            if self.job.cancelled.is_set(): raise backends.JobCancelled()
            style_profile.write_profile(destination,output)
            self.log(summary+'\nSaved: '+destination+'\n')
            self.events.style_report.emit(summary+' Saved: '+destination)
        self.task(work,'Testing reference style' if validate else 'Learning reference style')

    def reference_style_draft(self):
        try:
            if not self.alignment or self.alignment_dirty or self.alignment.get('warning'):
                raise ValueError('Align bars to the matching audio with a reliable detected beat grid first.')
            if not self.hands_assigned: raise ValueError('Preview with contextual automatic piano hands first.')
            baseline=self.collect_preview_notes()
            if {n.track for n in baseline}!={0,1} or len({n.channel for n in baseline})!=1:
                raise ValueError('This experimental draft requires a two-hand, single-channel piano preview.')
            profile_path,_=QFileDialog.getOpenFileName(self.cleanup_window,'Choose a trained style profile','','JSON files (*.json)')
            if not profile_path: return
            from . import style_profile
            profile=json.loads(Path(profile_path).read_text(encoding='utf-8-sig')); style_profile.check_profile(profile)
            experimental=self.style_allow_experimental_check.isChecked()
            if not experimental and not (profile.get('independent_validation') or {}).get('gate_passed'):
                raise ValueError('The profile has not passed independent validation. To make a clearly labeled review draft, enable the experimental option.')
            destination,_=QFileDialog.getSaveFileName(self.cleanup_window,'Save style review draft','','MusicXML (*.musicxml)')
            if not destination: return
            if not Path(destination).suffix: destination += '.musicxml'
            target=Path(destination); report=target.with_name(target.stem+' - changes.json')
            if report.exists(): raise ValueError('The accompanying change report already exists; choose a different filename.')
            if any(target.resolve()==Path(p).resolve() for p in (self.midi_path,self.audio_path,profile_path)):
                raise ValueError('Save the draft to a new file to preserve the inputs.')
            raw=list(self.notes); raw_tempos=list(self.midi_tempos); raw_events=list(self.midi_events); source_midi=self.midi_path
            beats=list(self.alignment['beats']); preview_events=list(self.preview_events)
            tempos=list(self.preview_tempos) if self.preview_tempos and self.xml_tempos_check.isChecked() else None
            meter=self.preview_meter; bpm=self.settings['bpm'].value(); title=self.score_title.text() or target.stem
            key=self.selected_score_key(baseline); pedal=self.pedal_marks_check.isChecked(); clarify=self.clarify_meter_check.isChecked(); short_pedal=self.hide_short_pedal_check.isChecked()
            all_rests=self.hide_all_secondary_rests_check.isChecked(); empty=self.hide_empty_voice_rests_check.isChecked() and not all_rests; covered=self.hide_covered_voice_rests_check.isChecked() and not all_rests
            show_tempos=self.show_tempos_check.isChecked(); freely=self.freely_check.isChecked()
            def work():
                from .style_candidates import candidate_from_preview
                from .notation_cleanup import hide_empty_voice_rests, hide_redundant_secondary_rests, hide_all_secondary_voice_rests
                from .pedal_notation import add_pedal_directions
                from .rhythm_readability import clarify_rhythm
                candidate,changes,origin=candidate_from_preview(raw,raw_tempos,raw_events,beats,baseline,profile,experimental)
                if not changes: raise ValueError('The profile found no sufficiently supported duration changes for this preview.')
                with tempfile.TemporaryDirectory(prefix='.style-draft-',dir=target.parent) as folder:
                    folder=Path(folder); current=folder/'score.musicxml'
                    score.save_musicxml(candidate,current,bpm,title=title,tempo_map=tempos,meter=meter,key_signature=key,freely=freely,hide_performance_tempos=not show_tempos,piano_hands=True,clarify_meter=clarify)
                    operations=([clarify_rhythm] if clarify and meter==(4,4) else []) + ([lambda a,b: add_pedal_directions(a,b,preview_events,meter,minimum_visible_press=.375 if short_pedal else 0)] if pedal else []) + ([hide_all_secondary_voice_rests] if all_rests else []) + ([hide_empty_voice_rests] if empty else []) + ([hide_redundant_secondary_rests] if covered else [])
                    pedal_detail=None
                    for i,operation in enumerate(operations):
                        nxt=folder/f'stage-{i}.musicxml'; outcome=operation(current,nxt)
                        if isinstance(outcome,dict) and outcome.get('outside_score'): raise ValueError('Some pedal events are outside the score; review the alignment.')
                        if isinstance(outcome,dict) and 'hidden_short_presses' in outcome: pedal_detail=outcome
                        current=nxt
                    detail={'experimental':experimental,'gate_passed':bool((profile.get('independent_validation') or {}).get('gate_passed')),'source_midi_sha256':style_profile.sha256(source_midi),'beat_origin_index':origin,'changes':changes,'pedal_notation':pedal_detail,'warning':'Duration suggestions are estimates, not verified key holds. The original MIDI and preview were not changed.'}
                    staged_report=folder/'changes.json'; style_profile.write_profile(staged_report,detail)
                    if self.job.cancelled.is_set(): raise backends.JobCancelled()
                    if report.exists(): raise FileExistsError('The accompanying change report already exists.')
                    os.replace(staged_report,report)
                    try: os.replace(current,target)
                    except Exception:
                        report.unlink(missing_ok=True); raise
                self.events.style_report.emit(f'Reference-style draft saved: {target}. {len(changes)} duration changes; review the accompanying report.')
            self.task(work,'Creating reference-style review draft')
        except (OSError,ValueError,TypeError,KeyError) as exc:
            QMessageBox.warning(self.cleanup_window,'Unable to create style draft',str(exc))

    def download_duet_model(self):
        self.task(self.prepare_duet,'Downloading and preparing DuET')

    def prepare_duet(self):
        self.prepare_backend('duet')
        if not backends.duet_model_ready():
            self.events.activity.emit('Downloading the noncommercial DuET weights and verifying checksums...')
            worker=backends.RESOURCES/'ultimate'/'duet_download_worker.py'
            backends.run([str(backends.python_for('duet')),str(worker),str(backends.duet_model_dir()),backends.DUET_REVISION,json.dumps(backends.DUET_FILES)],self.log,job=self.job,progress=self.events.progress.emit)
        if not backends.duet_model_ready(): raise ValueError('DuET model files are missing or failed checksum verification.')
        self.events.activity.emit('DuET model is ready for noncommercial use.')

    def generate_duet_predictions(self):
        if not self.midi_path or not Path(self.midi_path).is_file():
            QMessageBox.warning(self.cleanup_window,'DuET predictions','Open the source MIDI first.'); return
        parent=QFileDialog.getExistingDirectory(self.cleanup_window,'Choose a folder for the new DuET prediction folder')
        if not parent: return
        midi=Path(self.midi_path); destination=Path(parent)/(midi.stem+' - DuET predictions')
        if destination.exists():
            QMessageBox.warning(self.cleanup_window,'DuET predictions','The prediction folder already exists. Choose a different parent folder to avoid overwriting it.'); return
        def work():
            self.prepare_duet()
            backends.run([str(backends.executable('duet','duet')),str(midi),'--model',str(backends.duet_model_dir()),'--offline','--device','cpu','-o',str(destination)],self.log,job=self.job,progress=self.events.progress.emit)
            if not (destination/'score.npz').is_file() or not (destination/'notes.json').is_file() or not (destination/'report.json').is_file():
                raise ValueError('DuET did not produce the required prediction files.')
            self.events.style_report.emit(f'DuET predictions saved in {destination}. Select that folder when creating the review draft.')
        self.task(work,'Generating DuET predictions on CPU')

    def duet_duration_draft(self):
        try:
            if not self.midi_path or not self.notes or not self.hands_assigned:
                raise ValueError('Open a MIDI and preview with automatic piano hands first.')
            baseline=self.collect_preview_notes()
            if {n.track for n in baseline}!={0,1} or len({n.channel for n in baseline})!=1:
                raise ValueError('A two-hand, single-channel piano preview is required.')
            folder=QFileDialog.getExistingDirectory(self.cleanup_window,'Select DuET prediction folder')
            if not folder: return
            destination,_=QFileDialog.getSaveFileName(self.cleanup_window,'Save AI duration review draft','','MusicXML (*.musicxml)')
            if not destination: return
            if not Path(destination).suffix: destination+='.musicxml'
            target=Path(destination); report=target.with_name(target.stem+' - changes.json')
            if target.exists() or report.exists(): raise ValueError('Choose a new filename; draft and report must not overwrite existing files.')
            raw=list(self.notes); source=self.midi_path; preview_events=list(self.preview_events)
            tempos=list(self.preview_tempos) if self.preview_tempos and self.xml_tempos_check.isChecked() else None
            meter=self.preview_meter; bpm=self.settings['bpm'].value(); title=self.score_title.text() or target.stem
            key=self.selected_score_key(baseline); pedal=self.pedal_marks_check.isChecked(); clarify=self.clarify_meter_check.isChecked(); short_pedal=self.hide_short_pedal_check.isChecked()
            all_rests=self.hide_all_secondary_rests_check.isChecked(); empty=self.hide_empty_voice_rests_check.isChecked() and not all_rests; covered=self.hide_covered_voice_rests_check.isChecked() and not all_rests
            show_tempos=self.show_tempos_check.isChecked(); freely=self.freely_check.isChecked()
            def work():
                from .duet_proposals import load_predictions, order_preview, apply_local_right_hand_durations
                from .notation_cleanup import hide_empty_voice_rests, hide_redundant_secondary_rests, hide_all_secondary_voice_rests
                from .pedal_notation import add_pedal_directions
                from .rhythm_readability import clarify_rhythm
                from .style_profile import sha256, write_profile
                ordered=order_preview(raw,baseline)
                candidate,detail=apply_local_right_hand_durations(raw,ordered,load_predictions(source,raw,folder))
                if not detail['changes']: raise ValueError('No sufficiently supported duration changes were found.')
                detail.update({'experimental':True,'source_midi_sha256':sha256(source),'warning':'Estimated note durations need musical review; the original MIDI and preview are unchanged.'})
                with tempfile.TemporaryDirectory(prefix='.duet-draft-',dir=target.parent) as temp:
                    temp=Path(temp); current=temp/'score.musicxml'
                    score.save_musicxml(candidate,current,bpm,title=title,tempo_map=tempos,meter=meter,key_signature=key,freely=freely,hide_performance_tempos=not show_tempos,piano_hands=True,clarify_meter=clarify)
                    operations=([clarify_rhythm] if clarify and meter==(4,4) else []) + ([lambda a,b: add_pedal_directions(a,b,preview_events,meter,minimum_visible_press=.375 if short_pedal else 0)] if pedal else []) + ([hide_all_secondary_voice_rests] if all_rests else []) + ([hide_empty_voice_rests] if empty else []) + ([hide_redundant_secondary_rests] if covered else [])
                    for i,operation in enumerate(operations):
                        nxt=temp/f'stage-{i}.musicxml'; outcome=operation(current,nxt)
                        if isinstance(outcome,dict) and outcome.get('outside_score'): raise ValueError('Some pedal events are outside the score; review the alignment.')
                        if isinstance(outcome,dict) and 'hidden_short_presses' in outcome: detail['pedal_notation']=outcome
                        current=nxt
                    staged_report=temp/'changes.json'; write_profile(staged_report,detail)
                    if self.job.cancelled.is_set(): raise backends.JobCancelled()
                    if target.exists() or report.exists(): raise FileExistsError('The destination already exists.')
                    os.replace(staged_report,report)
                    try: os.replace(current,target)
                    except Exception:
                        report.unlink(missing_ok=True); raise
                self.events.style_report.emit(f'AI duration review draft saved: {target}. {len(detail["changes"])} changes; review the accompanying report.')
            self.task(work,'Creating AI duration review draft')
        except (OSError,ValueError,TypeError,KeyError) as exc:
            QMessageBox.warning(self.cleanup_window,'Unable to create AI duration draft',str(exc))

    def show_cleanup_options(self):
        self.cleanup_window.setStyleSheet(DARK_STYLE if self.theme=='Dark' else STYLE); self.cleanup_window.exec()
    def update_tempo_control(self, *_):
        self.settings['bpm'].setEnabled(not self.keep_tempos_check.isChecked() and not bool(self.alignment))
    def cleanup_settings_changed(self, *_):
        if self.notes:
            self.cleanup_dirty=True
            self.status.setText('Cleanup settings changed; preview before exporting.')
    def estimate_score_tempo(self):
        try:
            if not self.notes: raise ValueError('Open a MIDI first.')
            if self.alignment: raise ValueError('Clear audio bar alignment before choosing a constant tempo.')
            bpm=cleanup.estimate_tempo(self.notes,self.midi_tempos)
            self.keep_tempos_check.setChecked(False); self.settings['bpm'].setValue(bpm)
            self.status.setText(f'Estimated {bpm} BPM. Preview cleanup before exporting.')
        except Exception as exc: QMessageBox.warning(self.cleanup_window,'Unable to estimate tempo',str(exc))

    def save_preferences(self):
        self.settings_path.parent.mkdir(parents=True,exist_ok=True)
        default_output = str(backends.ROOT / 'outputs')
        data = {'output_path': self.output_path if self.output_path != default_output else '',
                'device': self.device, 'theme': self.theme, 'locations': self.locations,
                'music_to_midi_cli': self.music_to_midi_cli, 'audio_path': self.audio_path, 'midi_path': self.midi_path, 'model_stems': self.model_stems}
        self.settings_path.write_text(json.dumps(data, indent=2), encoding='utf-8')

    def remember_location(self, key, path):
        self.locations[key] = str(Path(path).parent)
        self.save_preferences()

    def choose_audio(self):
        path,_=QFileDialog.getOpenFileName(self,'Choose audio',self.locations.get('audio', ''),'Audio files (*.wav *.mp3 *.flac *.ogg *.m4a);;All files (*)')
        if path:
            if path != self.audio_path and self.alignment: self.clear_alignment()
            self.audio_path=path; self.remember_location('audio', path); self.source_label.setText('Audio: '+Path(path).name); self.overview_source.setText(path)

    def use_downloaded_audio(self, path):
        if path != self.audio_path and self.alignment: self.clear_alignment()
        self.audio_path=path; self.source_label.setText('Audio: '+Path(path).name); self.overview_source.setText(path)
        self.save_preferences()
        self.add_activity('YouTube audio is selected and ready to use.')
    def youtube_dialog(self):
        dialog=QDialog(self); dialog.setWindowTitle('Import YouTube audio'); form=QFormLayout(dialog)
        link=QLineEdit(); link.setPlaceholderText('https://www.youtube.com/watch?v=...'); form.addRow('Video link',link)
        default_dir=self.locations.get('youtube_output') or str(backends.ROOT/'outputs'/'YouTube')
        output=QLineEdit(default_dir)
        def browse():
            path=QFileDialog.getExistingDirectory(dialog,'YouTube audio folder',output.text())
            if path: output.setText(path)
        line=QHBoxLayout(); line.addWidget(output); line.addWidget(button('Browse',browse)); form.addRow('Save audio in',line)
        form.addRow(label('Downloads one video and saves its audio as WAV. The downloader can be updated separately from the app.','muted',True))
        from PySide6.QtWidgets import QDialogButtonBox
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        download=buttons.addButton('Download audio',QDialogButtonBox.ButtonRole.AcceptRole); download.setObjectName('primary')
        buttons.accepted.connect(dialog.accept); buttons.rejected.connect(dialog.reject); form.addRow(buttons)
        if not dialog.exec(): return
        try:
            url=youtube.normalize_video_url(link.text())
            if not output.text().strip(): raise ValueError('Choose a folder for the audio.')
            folder=Path(output.text()).expanduser().resolve()
            folder.mkdir(parents=True,exist_ok=True)
        except (ValueError,OSError) as exc: QMessageBox.warning(self,'Unable to import',str(exc)); return
        self.locations['youtube_output']=str(folder); self.save_preferences()
        self.download_youtube(url,folder)
    def update_youtube(self):
        def work():
            self.prepare_backend('youtube')
            self.events.activity.emit('Updating yt-dlp and its JavaScript runtime...')
            backends.run(backends.youtube_update_command(),self.log,job=self.job)
            version=self.job.run([str(backends.python_for('youtube')),'-m','yt_dlp','--version'],self.log,capture=True).strip()
            self.events.activity.emit('YouTube downloader version: '+version)
        self.task(work,'Updating YouTube downloader')
    def download_youtube(self, url, folder):
        def work():
            self.prepare_backend('youtube')
            self.events.activity.emit('Downloading audio from YouTube...')
            results=[]
            cache=backends.ROOT/'data'/'cache'/'youtube-downloads'
            command=[str(backends.python_for('youtube')),str(backends.RESOURCES/'ultimate'/'youtube_worker.py'),url,str(folder),str(cache)]
            try:
                backends.run(command,self.log,job=self.job,progress=self.events.progress.emit,result=results.append)
            except backends.JobCancelled: raise
            except Exception as exc:
                raise RuntimeError(str(exc)+'\n\nIf YouTube has changed, use Update YouTube downloader and try again.') from exc
            if len(results)!=1 or not isinstance(results[0],dict) or not isinstance(results[0].get('audio'),str):
                raise RuntimeError('The downloader did not return an audio file. See the detailed log.')
            path=Path(results[0]['audio']).resolve()
            if path.parent != folder.resolve() or not path.is_file():
                raise RuntimeError('The downloader returned an invalid output path.')
            self.events.activity.emit('Audio saved in '+str(folder))
            self.events.audio_ready.emit(str(path))
        self.task(work,'Downloading YouTube audio')
    def open_output(self):
        folder=Path(self.output_path); folder.mkdir(parents=True,exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder.resolve())))

    def show_settings(self):
        from PySide6.QtWidgets import QDialog, QDialogButtonBox
        dialog=QDialog(self); dialog.setWindowTitle('Workspace settings'); form=QFormLayout(dialog)
        output=QLineEdit(self.output_path); pick=button('Browse',lambda: output.setText(QFileDialog.getExistingDirectory(dialog,'Output folder',output.text()) or output.text()))
        line=QHBoxLayout(); line.addWidget(output); line.addWidget(pick); form.addRow('Output folder',line)
        device=QComboBox(); device.addItems(['cpu','auto','cuda','mps','xpu']); device.setCurrentText(getattr(self,'device','cpu')); form.addRow('Device',device)
        theme=QComboBox(); theme.addItems(['Light','Dark']); theme.setCurrentText(self.theme); form.addRow('Appearance',theme)
        cli=QLineEdit(self.music_to_midi_cli); cli.setPlaceholderText('MusicToMidiCLI.exe from the linked project')
        def browse_cli():
            path,_=QFileDialog.getOpenFileName(dialog,'Choose MusicToMidiCLI.exe', self.locations.get('music_to_midi_cli',''), 'Executable (*.exe)')
            if path: cli.setText(path)
        cli_row=QHBoxLayout(); cli_row.addWidget(cli); cli_row.addWidget(button('Browse',browse_cli)); form.addRow('Music-to-MIDI CLI',cli_row)
        form.addRow('',button('Get Music-to-MIDI release',lambda: QDesktopServices.openUrl(QUrl('https://github.com/mason369/music-to-midi/releases'))))
        form.addRow(label('Optional override. Otherwise the Windows NVIDIA release is downloaded automatically into the app data folder.','muted',True))
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Save|QDialogButtonBox.StandardButton.Cancel); buttons.accepted.connect(dialog.accept); buttons.rejected.connect(dialog.reject); form.addRow(buttons)
        if dialog.exec():
            self.output_path=output.text(); self.device=device.currentText(); self.theme=theme.currentText()
            self.music_to_midi_cli=cli.text().strip()
            if self.music_to_midi_cli: self.locations['music_to_midi_cli']=str(Path(self.music_to_midi_cli).parent)
            self.save_preferences()
            self.setStyleSheet(DARK_STYLE if self.theme == 'Dark' else STYLE)
            self.log_window.setStyleSheet(DARK_STYLE if self.theme == 'Dark' else STYLE)
            self.refresh_model_status()

    def add_activity(self, text):
        summary = ' '.join(text.split())
        self.activity_detail.setText(summary if len(summary) <= 200 else summary[:197]+'...')
        self.activity_detail.setToolTip(text)
    def copy_error(self):
        if self.last_error:
            QApplication.clipboard().setText(self.last_error)
            self.add_activity('Error details copied to the clipboard.')
    def open_log(self):
        self.log_window.setStyleSheet(DARK_STYLE if self.theme == 'Dark' else STYLE)
        self.log_window.show(); self.log_window.raise_(); self.log_window.activateWindow()
    def save_log(self):
        path,_=QFileDialog.getSaveFileName(self.log_window,'Save diagnostic log',self.locations.get('log_export',''),'Text files (*.txt)')
        if path:
            try:
                if not Path(path).suffix: path += '.txt'
                Path(path).write_text(self.logview.toPlainText(),encoding='utf-8'); self.remember_location('log_export',path)
                self.add_activity('Diagnostic log saved.')
            except OSError as exc: QMessageBox.warning(self.log_window,'Unable to save log',str(exc))
    def append_log(self, text):
        if self.busy: self.task_log.append(text)
        self.logview.moveCursor(self.logview.textCursor().MoveOperation.End); self.logview.insertPlainText(text); self.logview.ensureCursorVisible()
    def backend_available(self, backend):
        if backend == 'music-to-midi': return bool((self.music_to_midi_cli and Path(self.music_to_midi_cli).is_file()) or backends.managed_music_to_midi_cli())
        if backend == 'duet':
            site=backends.python_for(backend).parent.parent / ('Lib/site-packages' if os.name=='nt' else 'lib/python3.11/site-packages')
            return backends.python_for(backend).is_file() and backends.executable(backend,'duet').is_file() and all((site/name).is_dir() for name in ('duet','torch','numpy','mido','safetensors','huggingface_hub','pandas','scipy'))
        if backend == 'piano-svsep':
            site=backends.python_for(backend).parent.parent / ('Lib/site-packages' if os.name=='nt' else 'lib/python3.11/site-packages')
            return backends.python_for(backend).is_file() and all((site/name).is_dir() for name in ('piano_svsep','torch','torch_scatter','torch_geometric','pytorch_lightning','partitura','pandas','sklearn','verovio'))
        if backend == 'score-pdf':
            site=backends.python_for(backend).parent.parent / ('Lib/site-packages' if os.name=='nt' else 'lib/python3.11/site-packages')
            return backends.python_for(backend).is_file() and all((site/name).is_dir() for name in ('verovio','svglib','reportlab'))
        commands={'basic-pitch':'basic-pitch','transkun':'transkun','muscriptor':'muscriptor','mt3':'mt3-infer','pymss':'pymss','youtube':'yt-dlp','beat-this':'beat_this','duet':'duet'}
        if not backends.executable(backend, commands[backend]).exists(): return False
        if backend in ('transkun', 'youtube'):
            site = backends.python_for(backend).parent.parent / ('Lib/site-packages' if os.name == 'nt' else 'lib/python3.11/site-packages')
            if backend == 'transkun': return (site/'imageio_ffmpeg').is_dir() and (site/'torchaudio').is_dir()
            deno = backends.executable('youtube', 'deno')
            return (site/'imageio_ffmpeg').is_dir() and (site/'yt_dlp_ejs').is_dir() and deno.is_file()
        return True
    def refresh_model_status(self):
        for name,(backend,_) in MODELS.items():
            self.model_status[name].setText('Available' if self.backend_available(backend) else 'Prepared automatically on first use')
    def update_progress(self, done, total, message):
        if not self.busy or not self.job or self.job.cancelled.is_set(): return
        self.progress_label = f'{message}: {min(100, max(0, done / total * 100)):.0f}%' if total > 0 else message
        if total > 0:
            milestone = int(min(100, max(0, done / total * 100)) // 20)
            if milestone > self.last_activity_progress:
                self.last_activity_progress = milestone; self.add_activity(self.progress_label)
        elif self.progress_label: self.add_activity(self.progress_label)
        self.update_elapsed()
    def update_elapsed(self):
        if self.busy:
            elapsed = int(time.monotonic() - self.started_at)
            detail = self.progress_label or 'Preparing or processing; CPU models may take several minutes'
            text = detail if self.progress_label and self.task_label.startswith('Downloading ') else f'{self.task_label} - {detail}'
            self.status.setText(f'{text} ({elapsed // 60}:{elapsed % 60:02})')
    def cancel_task(self):
        if self.job and self.busy and not self.job.cancelled.is_set():
            self.cancel_button.setEnabled(False)
            self.progress_label = 'Stopping the process...'
            self.add_activity('Stopping the current task...')
            self.update_elapsed()
            threading.Thread(target=self.job.cancel, daemon=True).start()
    def task_done(self, message):
        self.busy=False; self.job=None; self.cancel_button.setEnabled(False); self.status.setText(message); self.add_activity(message); self.refresh_model_status()
        if message.startswith('Cancelled:') and not self.catalog: self.catalog_requested=False
        if message.startswith('Finished: Downloading '):
            name=message.removeprefix('Finished: Downloading '); self.filter_catalog(); self.select_downloaded_model(name)
        if message == 'Finished: Processing audio':
            name=self.selected_model_name(); self.filter_catalog()
            if name: self.select_downloaded_model(name)
        if message == 'Finished: Preparing pymss': self.load_catalog()
    def task_failed(self, message):
        self.append_log('\nERROR: '+message+'\n')
        self.last_error=''.join(self.task_log); self.copy_error_button.setEnabled(True)
        self.busy=False; self.job=None; self.cancel_button.setEnabled(False); self.catalog_requested = bool(self.catalog); self.status.setText('Task failed')
        self.add_activity(message.splitlines()[0] if message else 'Something went wrong. Copy error details for more information.')
    def task(self, action, description):
        if self.busy: QMessageBox.information(self,'Working','Cancel the current task or wait for it to finish.'); return
        self.busy=True; self.job=backends.Job(); self.started_at=time.monotonic(); self.task_label=description; self.progress_label=''; self.last_activity_progress=-1; self.task_log=[]
        self.add_activity(description+'...')
        self.cancel_button.setEnabled(True); self.update_elapsed()
        def work():
            try:
                action()
                if self.job.cancelled.is_set(): raise backends.JobCancelled()
                self.events.done.emit('Finished: '+description)
            except backends.JobCancelled:
                self.log('\nTask cancelled.\n'); self.events.done.emit('Cancelled: '+description)
            except Exception as exc:
                self.log('\n'+traceback.format_exc()); self.events.failed.emit(str(exc))
        threading.Thread(target=work,daemon=True).start()
    def closeEvent(self, event):
        self.update_cancel.set()
        if self.job and self.busy:
            self.job.cancel()
        super().closeEvent(event)
    def log(self, text): self.events.log.emit(text)

    def prepare_backend(self, name):
        if self.backend_available(name): return
        self.events.activity.emit('Preparing '+name+' for first use. This may take a few minutes...')
        for cmd in backends.setup_commands(name): backends.run(cmd,self.log,job=self.job)
        self.events.activity.emit(name+' is ready.')
    def prepare_music_to_midi(self):
        if self.music_to_midi_cli and Path(self.music_to_midi_cli).is_file(): return self.music_to_midi_cli
        existing=backends.managed_music_to_midi_cli()
        if existing: return str(existing)
        if os.name != 'nt': raise RuntimeError('Automatic Music-to-MIDI setup requires Windows and an NVIDIA GPU.')
        self.events.activity.emit('Music-to-MIDI: downloading 26.71 GiB plus extraction. NVIDIA GPU required; see Model licenses for restrictions.')
        for cmd in backends.setup_commands('music-to-midi-installer'): backends.run(cmd,self.log,job=self.job)
        root=backends.ROOT/'data'/'music-to-midi'/'v1.11.0'
        backends.run([str(backends.python_for('music-to-midi-installer')),str(backends.RESOURCES/'ultimate'/'music_to_midi_setup.py'),str(root)],self.log,job=self.job,progress=self.events.progress.emit)
        cli=backends.managed_music_to_midi_cli()
        if not cli: raise RuntimeError('Music-to-MIDI setup did not produce the expected executable.')
        self.events.activity.emit('Music-to-MIDI is ready.')
        return str(cli)
    def install(self, name):
        def work():
            self.events.activity.emit('Preparing '+name+'...')
            for cmd in backends.setup_commands(name): backends.run(cmd,self.log,job=self.job)
        self.task(work,'Preparing '+name)
    def check_pymss_gpu(self):
        def work():
            self.prepare_backend('pymss')
            report = self.job.run(backends.gpu_check_command(), self.log, capture=True).strip()
            self.log(report + '\n'); self.events.gpu_report.emit(report)
        self.task(work, 'Checking pymss GPU support')
    def setup_pymss_gpu(self):
        def work():
            self.prepare_backend('pymss')
            self.events.activity.emit('Downloading NVIDIA GPU support for pymss...')
            backends.run(backends.nvidia_setup_command(), self.log, job=self.job)
            report = self.job.run(backends.gpu_check_command(), self.log, capture=True).strip()
            self.log(report + '\n')
            if 'GPU: not available' in report:
                raise RuntimeError('CUDA PyTorch was installed, but the GPU is not available. Check the NVIDIA driver.\n\n' + report)
            self.events.gpu_report.emit(report + '\n\nSet the device to Auto or CUDA in Settings.')
        self.task(work, 'Preparing NVIDIA GPU support for pymss')
    def require_audio(self):
        if not self.audio_path: raise ValueError('Choose an audio file first.')
        if not Path(self.audio_path).is_file(): raise ValueError('The selected audio file is unavailable. Check that the file and any network share are accessible, or choose another file.\n\n'+self.audio_path)
        if not self.output_path.strip(): raise ValueError('Choose an output folder in Settings.')
        out=Path(self.output_path); out.mkdir(parents=True,exist_ok=True); return Path(self.audio_path),out
    def load_catalog(self):
        if self.busy: return
        self.catalog_requested = True
        def work():
            self.prepare_backend('pymss')
            script = ("import json; from pymss.model_registry import list_models, model_root; "
                      "print(json.dumps({'model_root': str(model_root()), "
                      "'models': [e.__dict__ for e in list_models(supported=True, include_user=True)]}, ensure_ascii=False))")
            output=self.job.run([str(backends.python_for('pymss')), '-c', script],self.log,capture=True)
            self.events.catalog.emit(json.loads(output))
        self.task(work,'Refreshing local pymss model lists')
    def show_catalog(self, data, persist=True):
        if not isinstance(data, dict) or not isinstance(data.get('models'), list):
            raise ValueError('Invalid pymss catalog data')
        self.catalog=data['models']; self.catalog_root=data.get('model_root','')
        if persist:
            try: model_catalog.save_cache(self.catalog_cache_path, data)
            except OSError as exc: self.log('Could not save model catalog cache: '+str(exc)+'\n')
        self.filter_catalog()
        if self.catalog_tables[0].rowCount() == 0 and self.catalog_tables[1].rowCount(): self.catalog_tabs.setCurrentIndex(1)
    def current_model_root(self):
        return os.environ.get('PYMSS_MODEL_DIR') or self.catalog_root
    def filter_catalog(self):
        query=self.search.text().lower(); rows=[[],[]]; root=self.current_model_root()
        for entry in self.catalog:
            if not isinstance(entry,dict) or not entry.get('name'): continue
            if query not in json.dumps(entry,ensure_ascii=False).lower(): continue
            downloaded=bool(root) and model_catalog.is_downloaded(entry,root)
            rows[0 if downloaded else 1].append(entry)
        self._updating_catalog=True
        try:
            for index,entries in enumerate(rows):
                table=self.catalog_tables[index]; table.setRowCount(len(entries))
                for row,entry in enumerate(entries):
                    for col,value in enumerate((entry.get('name',''),entry.get('target_stem') or 'See model details',entry.get('model_type') or entry.get('architecture',''))):
                        table.setItem(row,col,QTableWidgetItem(str(value)))
                table.clearSelection()
                self.catalog_tabs.setTabText(index, f"{'Downloaded' if index == 0 else 'Available'} ({len(entries)})")
        finally:
            self._updating_catalog=False
        self.select_catalog_model()
    def select_catalog_model(self, *_):
        if self._updating_catalog: return
        name=self.selected_model_name()
        self.selected_model.setText(name or 'Select a model above')
        self.download_button.setEnabled(bool(name) and self.catalog_tabs.currentIndex() == 1)
        self.separate_button.setEnabled(bool(name))
        while self.stems_row.count():
            item=self.stems_row.takeAt(0)
            if item.widget(): item.widget().deleteLater()
        self.stem_checks=[]
        if not name: return
        entry=next((x for x in self.catalog if x.get('name')==name),{})
        for stem in (entry.get('target_stem') or '').split('/'):
            if stem.strip():
                check=QCheckBox(stem.strip()); check.setChecked(name not in self.model_stems or stem.strip() in self.model_stems[name]); self.stem_checks.append(check); self.stems_row.addWidget(check)
                check.toggled.connect(lambda _checked, model=name: self.remember_model_stems(model))
        if not self.stem_checks: self.stems_row.addWidget(label('Stem names are unavailable; all outputs will be saved.','muted'))
        self.stems_row.addStretch()
    def remember_model_stems(self, name):
        self.model_stems[name]=[check.text() for check in self.stem_checks if check.isChecked()]
        self.save_preferences()
    def selected_model_name(self):
        table=self.catalog_tabs.currentWidget()
        if not table or not table.selectedItems(): return ''
        row=table.currentRow()
        return table.item(row,0).text() if row>=0 and table.item(row,0) else ''
    def select_downloaded_model(self, name):
        self.catalog_tabs.setCurrentIndex(0)
        table=self.catalog_tables[0]
        for row in range(table.rowCount()):
            if table.item(row,0) and table.item(row,0).text()==name:
                table.selectRow(row); return
    def download_model(self):
        name=self.selected_model_name()
        if not name: QMessageBox.information(self,'Choose a model','Select a separation model first.'); return
        def work():
            self.events.progress.emit(0,0,'Preparing download')
            self.prepare_backend('pymss')
            backends.run([str(backends.python_for('pymss')),str(backends.RESOURCES/'ultimate'/'separate_worker.py'),'--download',name],self.log,job=self.job,progress=self.events.progress.emit)
        self.task(work,'Downloading '+name)
    def run_separation(self):
        try:
            audio,out=self.require_audio(); name=self.selected_model_name()
            if not name: raise ValueError('Select a separation model first.')
            stems=[c.text() for c in self.stem_checks if c.isChecked()]
            if self.stem_checks and not stems: raise ValueError('Select at least one part to save.')
        except Exception as exc: QMessageBox.warning(self,'Check your selection',str(exc)); return
        device=getattr(self,'device','cpu')
        entry=next((x for x in self.catalog if x.get('name') == name), {})
        root=self.current_model_root()
        needs_download=not root or not model_catalog.is_downloaded(entry,root)
        def work():
            if needs_download: self.events.progress.emit(0,0,'Preparing download')
            self.prepare_backend('pymss')
            backends.run([str(backends.python_for('pymss')),str(backends.RESOURCES/'ultimate'/'separate_worker.py'),name,str(audio),str(out),device,*stems],self.log,job=self.job,progress=self.events.progress.emit)
            self.events.activity.emit('Stems saved in '+str(out))
        self.task(work,'Processing audio')
    def selected_models(self): return [name for name,check in self.model_checks.items() if check.isChecked()]
    def install_selected(self):
        names=list(dict.fromkeys(MODELS[m][0] for m in self.selected_models()))
        if not names: QMessageBox.information(self,'Choose models','Select at least one transcription model.'); return
        def work():
            for name in names:
                if name == 'music-to-midi': self.prepare_music_to_midi()
                else:
                    for cmd in backends.setup_commands(name): backends.run(cmd,self.log,job=self.job)
        self.task(work,'Installing transcription engines')
    def run_transcription(self):
        try:
            audio,out=self.require_audio(); models=self.selected_models()
            if not models: raise ValueError('Select at least one transcription model.')
        except Exception as exc: QMessageBox.warning(self,'Check your selection',str(exc)); return
        device=getattr(self,'device','cpu'); previous_midi=self.midi_path
        if any(MODELS[model][0] == 'music-to-midi' for model in models):
            if device not in ('auto', 'cuda'):
                QMessageBox.warning(self,'Music-to-MIDI device','The Windows portable CLI is CUDA GPU-only. Select auto or cuda in Settings and use supported NVIDIA hardware.'); return
        def work():
            errors=[]; results=[]
            for index,model in enumerate(models,1):
                folder=out/model.replace(' ','_'); folder.mkdir(parents=True,exist_ok=True)
                try:
                    before=self.midi_files_snapshot(folder)
                    self.events.activity.emit(f'Model {index} of {len(models)}: preparing {model}...')
                    backend=MODELS[model][0]
                    cli=self.prepare_music_to_midi() if backend == 'music-to-midi' else ''
                    if backend != 'music-to-midi': self.prepare_backend(backend)
                    self.events.activity.emit(f'Model {index} of {len(models)}: transcribing with {model}...')
                    backends.run(backends.command_for(model,audio,folder/(audio.stem+'.mid'),device, music_to_midi_cli=cli),self.log,job=self.job)
                    after=self.midi_files_snapshot(folder)
                    changed=[p for p,stamp in after.items() if before.get(p)!=stamp]
                    results.extend(str(p) for p in sorted(changed, key=lambda p: after[p][0], reverse=True))
                    self.events.activity.emit(model+' result saved in '+str(folder))
                except backends.JobCancelled: raise
                except Exception as exc:
                    errors.append(model+': '+str(exc)); self.log(traceback.format_exc()+'\n')
            if results: self.events.transcription_results.emit({'paths':results,'previous':previous_midi})
            if errors: raise RuntimeError('\n'.join(errors))
        self.task(work,'Transcribing audio')
    @staticmethod
    def midi_files_snapshot(folder):
        files={}
        for path in folder.rglob('*'):
            if path.suffix.lower() not in ('.mid','.midi'): continue
            try:
                stat=path.stat()
                if path.is_file(): files[path]=(stat.st_mtime_ns,stat.st_size)
            except OSError: continue
        return files
    def show_transcription_results(self, data):
        paths=list(dict.fromkeys(data['paths']))
        self.result_picker.clear()
        for path in paths: self.result_picker.addItem(Path(path).parent.name+' / '+Path(path).name, path)
        self.result_picker.setVisible(bool(paths))
        if paths and self.midi_path == data['previous']:
            self.load_midi(paths[0])
        elif paths:
            self.add_activity('New transcription results are available in Refine score.')
    def use_transcription_result(self, index):
        path=self.result_picker.itemData(index)
        if path: self.load_midi(path)
    def neural_hands(self):
        try:
            if self.busy: raise ValueError('Finish or cancel the current task first.')
            notes=self.collect_preview_notes()
            if len({n.track for n in notes})!=1 or any(n.channel==9 for n in notes):
                raise ValueError('Piano SVSep needs a single piano track without percussion. Open or isolate a piano MIDI first.')
            if self.preview_meter not in ((3,4),(4,4)): raise ValueError('Piano SVSep supports 3/4 and 4/4 scores.')
            indexed=sorted(enumerate(notes),key=lambda pair:(pair[1].start,pair[1].pitch))
            cache=backends.ROOT/'data'/'cache'/'piano-svsep'; cache.mkdir(parents=True,exist_ok=True)
            with tempfile.NamedTemporaryFile(mode='w',suffix='.json',dir=cache,delete=False,encoding='utf-8') as handle:
                json.dump({'beats':self.preview_meter[0],'notes':[[n.start,n.duration,n.pitch] for _,n in indexed]},handle); request=Path(handle.name)
            def work():
                try:
                    self.prepare_backend('piano-svsep'); result=[]
                    model=backends.ROOT/'data'/'models'/'piano-svsep'/'model.ckpt'
                    backends.run([str(backends.python_for('piano-svsep')),str(backends.RESOURCES/'ultimate'/'svsep_worker.py'),str(request),str(model)],self.log,job=self.job,progress=self.events.progress.emit,result=result.append)
                    hands=result[0].get('hands') if len(result)==1 and isinstance(result[0],dict) else None
                    if not isinstance(hands,list) or len(hands)!=len(notes) or any(x not in (0,1) for x in hands): raise ValueError('Piano SVSep returned invalid hand assignments.')
                    ordered=[0]*len(notes)
                    for (index,_),hand in zip(indexed,hands): ordered[index]=hand
                    self.events.neural_hands_ready.emit({'notes':notes,'hands':ordered})
                finally: request.unlink(missing_ok=True)
            self.cleanup_window.close(); self.task(work,'Assigning piano hands')
        except Exception as exc: QMessageBox.warning(self.cleanup_window,'Unable to assign hands',str(exc))
    def apply_neural_hands(self, data):
        try:
            current=self.collect_preview_notes()
            if current!=data['notes']: raise ValueError('The preview changed; run neural hand assignment again.')
            assigned=cleanup.assign_hands(current,self.prefer_right_check.isChecked(),self.move_left_chords_check.isChecked(),preferences=data['hands'])
            groups={}
            for n in assigned: groups.setdefault((n.start,n.duration,n.pitch,n.velocity,n.channel),[]).append(n.track)
            for row,n in enumerate(current):
                hand=groups[(n.start,n.duration,n.pitch,n.velocity,n.channel)].pop(0)
                self.notes_table.item(row,4).setText(str(hand))
            self.hands_assigned=True
            self.preview_instruments={0:{'program':0},1:{'program':0}}
            self.add_activity('Neural hand suggestions applied. Review the assignments before export.')
        except Exception as exc: self.add_activity('Hand assignment needs attention: '+str(exc))
    def open_midi(self):
        path,_=QFileDialog.getOpenFileName(self,'Open MIDI',self.locations.get('midi_input',''),'MIDI files (*.mid *.midi)')
        if path: self.load_midi(path)
    def load_midi(self, path, notify=True):
        try:
            notes=score.read_midi(path); tempos,meter=score.midi_timing(path); events,vocals=cleanup.expression_events(path); midi_key=cleanup.midi_key(path); instruments=cleanup.track_instruments(path)
            if not notes: raise ValueError('This MIDI file contains no readable notes.')
            self.notes=notes; self.midi_path=str(path); self.midi_loaded_path=str(path); self.midi_tempos=tempos; self.midi_meter=meter; self.alignment=None; self.alignment_dirty=False; self.preview_tempos=None; self.preview_meter=meter
            self.midi_events=events; self.vocal_tracks=vocals; self.midi_key=midi_key; self.midi_instruments=instruments
            self.settings['bpm'].setValue(round(mido.tempo2bpm(tempos[0][1]))); self.update_tempo_control()
            self.score_title.setText(Path(path).stem); self.alignment_label.setText('Bar alignment is off. Select matching audio to detect beats and downbeats.')
            self.remember_location('midi_input', str(path)); self.midi_label.setText(str(path)); self.overview_midi.setText(str(path)); self.preview()
        except Exception as exc:
            if notify: QMessageBox.warning(self,'Unable to open MIDI',str(exc))
            else: self.midi_label.setText(str(path)+' (unable to open)'); self.overview_midi.setText(str(path)+' (unable to open)'); self.log('Unable to restore MIDI: '+str(exc)+'\n')
    def align_bars(self):
        if not self.midi_path or not self.notes: QMessageBox.warning(self,'Bar alignment','Open the MIDI you want to align first.'); return
        if not self.audio_path or not Path(self.audio_path).is_file(): QMessageBox.warning(self,'Bar alignment','Select the matching audio file first.'); return
        audio=self.audio_path; midi_path=self.midi_path; device=self.device; source_meter=self.midi_meter
        notes=list(self.notes); tempos=list(self.midi_tempos)
        meter={'Auto meter':None,'4/4':4,'3/4':3}[self.alignment_meter.currentText()]
        downbeat=None if self.alignment_downbeat.value() < 0 else self.alignment_downbeat.value()
        def work():
            self.prepare_backend('beat-this')
            result=[]; self.events.activity.emit('Detecting audio beats and downbeats...')
            model=backends.ROOT/'data'/'models'/'beat-this'/'final0.ckpt'
            backends.run([str(backends.python_for('beat-this')),str(backends.RESOURCES/'ultimate'/'beat_worker.py'),audio,str(model),device],self.log,job=self.job,progress=self.events.progress.emit,result=result.append)
            if len(result)!=1 or not isinstance(result[0],dict): raise ValueError('Beat detection returned no usable result.')
            data=result[0]
            try: score.align_to_audio(notes,tempos,data.get('beats',[]),data.get('downbeats',[]),meter,downbeat)
            except ValueError as exc:
                self.log('Beat detection was uncertain: '+str(exc)+'\n')
                duration=cleanup.beat_seconds(max(n.start+n.duration for n in notes),tempos)
                fallback_meter=meter or (source_meter[0] if source_meter in ((3,4),(4,4)) else 4)
                data=score.fallback_audio_grid(data.get('beats',[]),data.get('downbeats',[]),tempos,duration,fallback_meter,downbeat)
                self.events.activity.emit(data['warning'])
            self.events.alignment_ready.emit({'audio':audio,'midi':midi_path,'data':data})
        self.task(work,'Aligning bars to audio')
    def apply_alignment(self, result):
        if result['audio'] != self.audio_path or result['midi'] != self.midi_path:
            self.add_activity('The audio or MIDI changed; detected beats were not applied.'); return
        try:
            data=result['data']; meter={'Auto meter':None,'4/4':4,'3/4':3}[self.alignment_meter.currentText()] or data.get('meter_override')
            downbeat=None if self.alignment_downbeat.value() < 0 else self.alignment_downbeat.value()
            _,tempos,signature=score.align_to_audio(self.notes,self.midi_tempos,data['beats'],data['downbeats'],meter,downbeat)
            if not self.alignment: self.pre_alignment_bpm=self.settings['bpm'].value()
            self.alignment=data; self.alignment_dirty=False; self.preview_tempos=tempos; self.preview_meter=signature
            self.settings['bpm'].setValue(round(mido.tempo2bpm(tempos[0][1]))); self.settings['bpm'].setEnabled(False)
            self.alignment_label.setText(data.get('warning') or f'Aligned to audio: {signature[0]}/4; playback follows detected tempo changes. Review the bar lines and notes.')
            self.preview()
        except (ValueError, KeyError, TypeError) as exc:
            self.alignment=None; self.preview_tempos=None; self.preview_meter=self.midi_meter; self.alignment_dirty=False; self.cleanup_dirty=True; self.update_tempo_control()
            self.notes_table.setRowCount(0); self.preview_channels=[]; self.preview_events=[]
            self.alignment_label.setText('Alignment could not be applied: '+str(exc))
            self.add_activity('Alignment needs attention: '+str(exc))
    def clear_alignment(self):
        was_aligned=bool(self.alignment)
        self.alignment=None; self.alignment_dirty=False; self.preview_tempos=None; self.preview_meter=self.midi_meter
        self.update_tempo_control()
        if was_aligned: self.settings['bpm'].setValue(self.pre_alignment_bpm)
        self.alignment_label.setText('Bar alignment is off. Select matching audio to detect beats and downbeats.')
        if self.notes: self.preview()
    def alignment_settings_changed(self, *_):
        if self.alignment:
            self.alignment_dirty=True
            self.alignment_label.setText('Alignment settings changed. Preview cleanup again before exporting.')
    def preview(self):
        try:
            s=self.settings
            base=list(self.notes); events=list(self.midi_events)
            if self.smooth_check.isChecked(): base=cleanup.smooth_fragments(base,self.midi_tempos,events,self.vocal_tracks,self.smooth_gap.value())
            if self.quiet_check.isChecked(): base=cleanup.remove_quiet(base,self.midi_tempos,events,self.vocal_tracks,self.quiet_velocity.value())
            if self.minimum_ms.value():
                base=[n for n in base if n.track in self.vocal_tracks or n.channel==9 or (cleanup.beat_seconds(n.start+n.duration,self.midi_tempos)-cleanup.beat_seconds(n.start,self.midi_tempos))*1000 >= self.minimum_ms.value()]
            if self.pedal_check.isChecked() or self.pedal_melody_check.isChecked():
                base=cleanup.shorten_pedal(base,events,self.midi_tempos,self.vocal_tracks,self.pedal_melody_check.isChecked())
            if self.alignment:
                meter={'Auto meter':None,'4/4':4,'3/4':3}[self.alignment_meter.currentText()] or self.alignment.get('meter_override')
                downbeat=None if self.alignment_downbeat.value() < 0 else self.alignment_downbeat.value()
                if self.alignment.get('warning') and meter != self.alignment.get('meter_override'):
                    duration=cleanup.beat_seconds(max(n.start+n.duration for n in self.notes),self.midi_tempos)
                    self.alignment=score.fallback_audio_grid(self.alignment['beats'],self.alignment['downbeats'],self.midi_tempos,duration,meter,downbeat)
                base,self.preview_tempos,self.preview_meter=score.align_to_audio(base,self.midi_tempos,self.alignment['beats'],self.alignment['downbeats'],meter,downbeat)
                if events:
                    proxies=[score.Note(60,beat,.01,64,0,msg.channel) for beat,msg in events]
                    aligned,_,_=score.align_to_audio(proxies,self.midi_tempos,self.alignment['beats'],self.alignment['downbeats'],meter,downbeat)
                    events=[(n.start,msg) for n,(_,msg) in zip(aligned,events)]
                self.settings['bpm'].setValue(round(mido.tempo2bpm(self.preview_tempos[0][1])))
                self.alignment_label.setText(self.alignment.get('warning') or f'Aligned to audio: {self.preview_meter[0]}/4; playback follows detected tempo changes. Review the bar lines and notes.')
            else: self.preview_tempos=self.midi_tempos if self.keep_tempos_check.isChecked() else None; self.preview_meter=self.midi_meter
            if self.auto_hands_check.isChecked():
                piano=[n for n in base if n.track not in self.vocal_tracks and n.channel!=9]
                if len({n.track for n in piano})>1: raise ValueError('Automatic hand assignment requires one piano track. Other tracks will be preserved.')
                other=[score.Note(n.pitch,n.start,n.duration,n.velocity,n.track+2,n.channel) for n in base if n.track in self.vocal_tracks or n.channel==9]
                base=cleanup.assign_hands(piano,self.prefer_right_check.isChecked(),self.move_left_chords_check.isChecked())+other
            elif self.split_check.isChecked():
                piano=[n for n in base if n.track not in self.vocal_tracks and n.channel!=9]
                if len({n.track for n in piano})>1: raise ValueError('Hand splitting requires one piano track. Other tracks will be preserved.')
                base=[score.Note(n.pitch,n.start,n.duration,n.velocity,(0 if n.pitch>=s['split'].value() else 1) if n.track not in self.vocal_tracks and n.channel!=9 else n.track+2,n.channel) for n in base]
            if self.pedal_extend_check.isChecked():
                if not (self.auto_hands_check.isChecked() or self.split_check.isChecked()): raise ValueError('Assign piano hands before estimating left-hand sounding lengths.')
                if not cleanup.pedal_intervals(events): raise ValueError('Sustain pedal events are required to estimate sounding lengths.')
                from .piano_layout import estimate_pedal_sounding_lengths
                base=estimate_pedal_sounding_lengths(base,events,left_hand_only=True)
            if self.triplet_check.isChecked(): base=cleanup.adaptive_quantize(base,s['grid'].value(),s['strength'].value())
            notes=score.clean(base,s['minimum'].value(),s['velocity'].value(),0 if self.triplet_check.isChecked() else s['grid'].value(),s['strength'].value(),None,s['poly'].value())
            if self.simplify_hands_check.isChecked():
                is_split=self.auto_hands_check.isChecked() or self.split_check.isChecked()
                def piano_note(n): return n.channel!=9 and (n.track in (0,1) if is_split else n.track not in self.vocal_tracks)
                piano=[n for n in notes if piano_note(n)]; other=[n for n in notes if not piano_note(n)]
                notes=sorted(cleanup.simplify_hands(piano)+other,key=lambda n:(n.start,n.pitch))
            if self.trim_opening_bars_check.isChecked():
                notes,events,self.preview_tempos,removed=score.trim_empty_leading_bars(notes,events,self.preview_tempos,self.preview_meter)
                if removed and self.preview_tempos: self.settings['bpm'].setValue(round(mido.tempo2bpm(self.preview_tempos[0][1])))
            self.hands_assigned=self.auto_hands_check.isChecked() or self.split_check.isChecked()
            self.preview_instruments=({0:{'program':0},1:{'program':0},**{track+2:info for track,info in self.midi_instruments.items() if track in self.vocal_tracks or info.get('channel')==9}} if self.hands_assigned else dict(self.midi_instruments))
            self.preview_events=events; self.preview_channels=[n.channel for n in notes]
            self.alignment_dirty=False; self.cleanup_dirty=False
            self.notes_table.setRowCount(len(notes))
            for row,n in enumerate(notes):
                for col,value in enumerate((n.pitch,round(n.start,4),round(n.duration,4),n.velocity,n.track)): self.notes_table.setItem(row,col,QTableWidgetItem(str(value)))
            self.status.setText(f'{len(notes)} notes in preview' if notes else 'No notes in preview. Check the cleanup filters or open a MIDI containing notes.')
        except Exception as exc:
            self.notes_table.setRowCount(0); self.preview_channels=[]; self.preview_events=[]; self.cleanup_dirty=True
            self.status.setText('Preview failed; no score was exported.')
            QMessageBox.warning(self,'Unable to preview',str(exc))
    def collect_preview_notes(self):
        if self.alignment_dirty: raise ValueError('Preview cleanup again to apply the changed bar alignment settings before exporting.')
        if self.cleanup_dirty: raise ValueError('Preview cleanup again to apply the changed settings before exporting.')
        notes=[]
        for row in range(self.notes_table.rowCount()):
            values=[self.notes_table.item(row,col).text() for col in range(5)]
            channel=self.preview_channels[row] if row<len(self.preview_channels) else 0
            n=score.Note(int(values[0]),float(values[1]),float(values[2]),int(values[3]),int(values[4]),channel)
            if not (0<=n.pitch<=127 and n.start>=0 and n.duration>0 and 1<=n.velocity<=127 and n.track>=0): raise ValueError(f'Check the values in row {row+1}.')
            notes.append(n)
        if not notes: raise ValueError('Open a MIDI and preview the cleanup first.')
        return notes
    def selected_score_key(self, notes):
        selected=self.key_picker.currentText()
        return self.midi_key if selected=='From MIDI' else (cleanup.estimate_key(notes) if selected=='Auto estimate' else (None if selected=='None' else selected))
    def write_score_xml(self, notes, path):
        piano_tracks = {n.track for n in notes}
        piano_channels = {n.channel for n in notes}
        exact_pedal = (self.pedal_marks_check.isChecked() and self.hands_assigned
                       and piano_tracks == {0,1} and len(piano_channels) == 1)
        if self.pedal_marks_check.isChecked() and self.hide_short_pedal_check.isChecked() and not exact_pedal:
            raise ValueError('Hiding short pedal presses requires a two-hand, single-channel piano preview.')
        def write(destination):
            score.save_musicxml(notes,destination,self.settings['bpm'].value(),title=self.score_title.text() or Path(path).stem,tempo_map=self.preview_tempos if self.xml_tempos_check.isChecked() else None,meter=self.preview_meter,
                                key_signature=self.selected_score_key(notes),freely=self.freely_check.isChecked(),
                                pedal_events=self.preview_events if self.pedal_marks_check.isChecked() and not exact_pedal else None,
                                hide_performance_tempos=not self.show_tempos_check.isChecked(),piano_hands=self.hands_assigned,track_instruments=self.preview_instruments,clarify_meter=self.clarify_meter_check.isChecked())
        clean_all_secondary = self.hide_all_secondary_rests_check.isChecked()
        clean_empty = self.hide_empty_voice_rests_check.isChecked() and not clean_all_secondary
        clean_covered = self.hide_covered_voice_rests_check.isChecked() and not clean_all_secondary
        clarify_rhythms = self.clarify_meter_check.isChecked() and self.hands_assigned and self.preview_meter==(4,4)
        if not clean_empty and not clean_covered and not clean_all_secondary and not exact_pedal and not clarify_rhythms:
            write(path); return
        from .notation_cleanup import hide_empty_voice_rests, hide_redundant_secondary_rests, hide_all_secondary_voice_rests
        destination=Path(path); temporaries=[]
        def temporary_path():
            with tempfile.NamedTemporaryFile(suffix='.musicxml',dir=destination.parent,delete=False) as handle:
                value=Path(handle.name)
            temporaries.append(value); return value
        def add_pedal(source,target):
            from .pedal_notation import add_pedal_directions
            staged=temporary_path()
            result=add_pedal_directions(source,staged,self.preview_events,self.preview_meter,minimum_visible_press=.375 if self.hide_short_pedal_check.isChecked() else 0)
            if result['outside_score']:
                raise ValueError(f"{result['outside_score']} pedal transitions fall outside the score; review the timing before export.")
            if result['hidden_short_presses']: self.log(f"Hidden from print: {len(result['hidden_short_presses'])} short pedal presses; the directions remain in MusicXML.\n")
            os.replace(staged,target)
        try:
            current=temporary_path(); write(current)
            from .rhythm_readability import clarify_rhythm
            operations = ([clarify_rhythm] if clarify_rhythms else []) + ([add_pedal] if exact_pedal else []) + ([hide_all_secondary_voice_rests] if clean_all_secondary else []) + ([hide_empty_voice_rests] if clean_empty else []) + ([hide_redundant_secondary_rests] if clean_covered else [])
            for i,operation in enumerate(operations):
                target=destination if i==len(operations)-1 else temporary_path()
                operation(current,target); current=target
        finally:
            for temporary in temporaries: temporary.unlink(missing_ok=True)
    def export(self, xml):
        try:
            notes=self.collect_preview_notes()
            key='musicxml_export' if xml else 'midi_export'
            path,_=QFileDialog.getSaveFileName(self,'Export score',self.locations.get(key,''),'MusicXML (*.musicxml)' if xml else 'MIDI (*.mid)')
            if path:
                if not Path(path).suffix: path += '.musicxml' if xml else '.mid'
                if xml: self.write_score_xml(notes,path)
                else: score.save_midi(notes,path,self.settings['bpm'].value(),tempo_map=self.preview_tempos,meter=self.preview_meter,expression_events=self.preview_events,key_signature=self.selected_score_key(notes))
                self.remember_location(key,path); self.status.setText('Saved '+path)
        except Exception as exc: QMessageBox.warning(self,'Unable to export',str(exc))
    def save_note_review(self):
        try:
            notes=self.collect_preview_notes()
            warnings=cleanup.review(notes,self.preview_tempos or [(0,mido.bpm2tempo(self.settings['bpm'].value()))],self.preview_meter)
            path,_=QFileDialog.getSaveFileName(self.cleanup_window,'Save note review',self.locations.get('note_review',''),'Text files (*.txt)')
            if not path: return
            if not Path(path).suffix: path += '.txt'
            Path(path).write_text('Note review\nSuggestions may be intentional; review the original.\n\n'+('\n'.join(warnings) if warnings else 'No issues detected.')+'\n',encoding='utf-8')
            self.remember_location('note_review',path); self.add_activity('Note review saved.')
        except Exception as exc: QMessageBox.warning(self.cleanup_window,'Unable to create review',str(exc))
    def compare_midi(self):
        try:
            notes=self.collect_preview_notes()
            other,_=QFileDialog.getOpenFileName(self.cleanup_window,'Choose comparison MIDI',self.locations.get('comparison_midi',''),'MIDI files (*.mid *.midi)')
            if not other: return
            self.remember_location('comparison_midi',other)
            matched,differences=cleanup.compare_notes(notes,self.preview_tempos or [(0,mido.bpm2tempo(self.settings['bpm'].value()))],other)
            path,_=QFileDialog.getSaveFileName(self.cleanup_window,'Save comparison',self.locations.get('comparison_report',''),'Text files (*.txt)')
            if not path: return
            if not Path(path).suffix: path += '.txt'
            Path(path).write_text(f'MIDI comparison with {Path(other).name}\nMatched notes: {matched}; differences: {len(differences)}\nMatches use pitch and onset within 100 ms. Differences do not prove which is correct.\n\n'+'\n'.join(differences)+'\n',encoding='utf-8')
            self.remember_location('comparison_report',path); self.add_activity('MIDI comparison saved.')
        except Exception as exc: QMessageBox.warning(self.cleanup_window,'Unable to compare MIDI',str(exc))
    def export_pdf(self):
        try:
            if self.busy: raise ValueError('Finish or cancel the current task before exporting a PDF.')
            notes=self.collect_preview_notes()
            use_musescore=self.pdf_picker.currentText()=='MuseScore 4'; executable=''
            if use_musescore:
                executable=self.locations.get('musescore_executable','') or shutil.which('MuseScore4.exe') or ''
                if not executable and os.name=='nt':
                    candidate=Path(os.environ.get('ProgramFiles',r'C:\Program Files'))/'MuseScore 4'/'bin'/'MuseScore4.exe'
                    if candidate.is_file(): executable=str(candidate)
                if not executable or not Path(executable).is_file():
                    executable,_=QFileDialog.getOpenFileName(self.cleanup_window,'Choose MuseScore executable',self.locations.get('musescore',''),'Executable (*.exe);;All files (*)')
                if not executable: return
            path,_=QFileDialog.getSaveFileName(self.cleanup_window,'Export PDF',self.locations.get('pdf_export',''),'PDF (*.pdf)')
            if not path: return
            if not Path(path).suffix: path += '.pdf'
            if executable: self.locations['musescore_executable']=executable; self.remember_location('musescore',executable)
            self.remember_location('pdf_export',path)
            cache=backends.ROOT/'data'/'cache'/'score-export'; cache.mkdir(parents=True,exist_ok=True)
            with tempfile.NamedTemporaryFile(suffix='.musicxml',dir=cache,delete=False) as handle: xml=Path(handle.name)
            try: self.write_score_xml(notes,xml)
            except Exception: xml.unlink(missing_ok=True); raise
            def work():
                try:
                    if use_musescore:
                        backends.run([executable,'-o',path,str(xml)],self.log,job=self.job)
                    else:
                        self.prepare_backend('score-pdf')
                        backends.run([str(backends.python_for('score-pdf')),str(backends.RESOURCES/'ultimate'/'browser_engrave_worker.py'),str(xml),path],self.log,job=self.job,progress=self.events.progress.emit)
                    if not Path(path).is_file() or not Path(path).stat().st_size: raise RuntimeError('MuseScore did not create a PDF.')
                finally: xml.unlink(missing_ok=True)
            self.cleanup_window.close(); self.task(work,'Exporting PDF')
        except Exception as exc: QMessageBox.warning(self.cleanup_window,'Unable to export PDF',str(exc))
