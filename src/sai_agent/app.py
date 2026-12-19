"""Sai UI (PySide6): modern dark, responsive, always-on-top
compact window + companion overlay dot that flies to the target before
acting (Skydive/Freefall-style). Runs the agent on a worker thread so
the UI never freezes; Stop + Esc-Esc kill switch always live.
"""
from __future__ import annotations

import sys
import threading

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import (
    QApplication, QComboBox, QDialog, QDialogButtonBox, QFormLayout,
    QHBoxLayout, QLabel, QLineEdit, QListWidget, QMessageBox, QPushButton,
    QSpinBox, QVBoxLayout, QWidget,
)

from .agent import Agent
from .capture import FakeCapture, MssCapture
from .control import DryRunExecutor, PyAutoGuiExecutor
from .llm import MockPlanner, OpenAICompatiblePlanner
from .safety import KillSwitch
from .settings import Settings

STYLE = """
QWidget { background:#14161d; color:#e8eaf2; font-family:'Segoe UI',sans-serif; font-size:13px; }
QLineEdit, QComboBox, QSpinBox { background:#1e212c; border:1px solid #333849;
  border-radius:8px; padding:8px 10px; }
QLineEdit:focus { border-color:#5b8cff; }
QPushButton { background:#2a2f42; border:1px solid #3a405a; border-radius:8px; padding:8px 14px; }
QPushButton:hover { background:#343b55; }
QPushButton#primary { background:#4f7cff; border-color:#4f7cff; color:white; font-weight:600; }
QPushButton#stop { background:#c0392b; border-color:#c0392b; color:white; font-weight:600; }
QListWidget { background:#191c26; border:1px solid #2b3044; border-radius:10px; padding:6px; }
QLabel#title { font-size:17px; font-weight:700; }
QLabel#status { color:#9fd18b; font-weight:600; }
"""


class CompanionOverlay(QWidget):
    """Translucent dot showing where the agent is about to act."""
    def __init__(self):
        super().__init__(None, Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.resize(44, 44)
        self.hide()

    def show_at(self, x1000: float, y1000: float) -> None:
        screen = QApplication.primaryScreen().geometry()
        self.move(round(x1000 / 1000 * screen.width()) - 22,
                  round(y1000 / 1000 * screen.height()) - 22)
        self.show()
        self.raise_()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setBrush(QColor(79, 124, 255, 200))
        p.setPen(QColor(255, 255, 255, 230))
        p.drawEllipse(6, 6, 32, 32)


class Worker(QThread):
    event = Signal(str, str)
    confirm_request = Signal(str, str)
    finished_run = Signal(str, str)

    def __init__(self, settings: Settings, task: str, demo: bool = False):
        super().__init__()
        self.settings, self.task, self.demo = settings, task, demo
        self.kill = KillSwitch()
        self._confirm_event = threading.Event()
        self._confirm_answer = False

    def answer_confirm(self, yes: bool) -> None:
        self._confirm_answer = yes
        self._confirm_event.set()

    def _confirm(self, action, reason) -> bool:
        self._confirm_event.clear()
        self.confirm_request.emit(action.describe(), reason)
        self._confirm_event.wait(timeout=120)
        return self._confirm_answer

    def run(self) -> None:
        s = self.settings
        if self.demo:
            planner = MockPlanner([
                '{"action":"click","x":480,"y":360}\n'
                '{"action":"type","text":"hello from SAI"}\n',
                '{"action":"click","x":500,"y":630}\n'
                '{"action":"done","text":"Demo task complete"}\n'])
            capture, executor = FakeCapture(), DryRunExecutor()
        else:
            planner = OpenAICompatiblePlanner(s)
            capture = MssCapture(s.screenshot_width, s.jpeg_quality)
            executor = DryRunExecutor() if s.mode == "dry-run" \
                else PyAutoGuiExecutor()
        agent = Agent(s, planner, capture, executor,
                      confirm=self._confirm,
                      on_event=lambda k, m: self.event.emit(k, m),
                      kill=self.kill)
        result = agent.run(self.task)
        self.finished_run.emit(result.status, result.message)


class SettingsDialog(QDialog):
    def __init__(self, settings: Settings, parent=None):
        super().__init__(parent)
        self.setWindowTitle("SAI Settings — LLM endpoint")
        self.s = settings
        form = QFormLayout(self)
        self.base_url = QLineEdit(settings.base_url)
        self.model = QLineEdit(settings.model)
        self.model.setPlaceholderText("vision model id, e.g. your free model")
        self.api_key = QLineEdit(settings.api_key)
        self.api_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.max_steps = QSpinBox(value=settings.max_steps, minimum=1, maximum=100)
        form.addRow("Base URL (OpenAI-compatible)", self.base_url)
        form.addRow("Model", self.model)
        form.addRow("API key", self.api_key)
        form.addRow("Max steps", self.max_steps)
        form.addRow(QLabel("Works with OpenRouter, Gemini, Groq, Ollama,\n"
                           "LM Studio, vLLM or any OpenAI-compatible API."))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save
                                   | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def _save(self):
        self.s.base_url = self.base_url.text().strip()
        self.s.model = self.model.text().strip()
        self.s.api_key = self.api_key.text().strip()
        self.s.max_steps = self.max_steps.value()
        self.s.save()
        self.accept()


class MainWindow(QWidget):
    def __init__(self, demo: bool = False):
        super().__init__()
        self.demo = demo
        self.settings = Settings.load()
        self.worker: Worker | None = None
        self.overlay = CompanionOverlay()
        self.setWindowTitle("Sai")
        self.resize(460, 620)
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)

        layout = QVBoxLayout(self)
        head = QHBoxLayout()
        title = QLabel("Sai")
        title.setObjectName("title")
        self.status = QLabel("● Ready")
        self.status.setObjectName("status")
        head.addWidget(title)
        head.addStretch()
        head.addWidget(self.status)
        layout.addLayout(head)
        layout.addWidget(QLabel("Talk or type. It sees your screen and acts. "
                                "Esc twice or Stop kills it instantly."))

        self.log = QListWidget()
        layout.addWidget(self.log, 1)

        row = QHBoxLayout()
        self.mode = QComboBox()
        self.mode.addItems(["drive", "dry-run", "guide"])
        self.mode.setCurrentText(self.settings.mode)
        row.addWidget(QLabel("Mode"))
        row.addWidget(self.mode)
        settings_btn = QPushButton("⚙ LLM Settings")
        settings_btn.clicked.connect(self._settings)
        row.addWidget(settings_btn)
        row.addStretch()
        layout.addLayout(row)

        input_row = QHBoxLayout()
        self.input = QLineEdit()
        self.input.setPlaceholderText("e.g. open notepad and type hello…")
        self.input.returnPressed.connect(self._start)
        self.run_btn = QPushButton("Run")
        self.run_btn.setObjectName("primary")
        self.run_btn.clicked.connect(self._start)
        self.stop_btn = QPushButton("■ Stop")
        self.stop_btn.setObjectName("stop")
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self._stop)
        input_row.addWidget(self.input, 1)
        input_row.addWidget(self.run_btn)
        input_row.addWidget(self.stop_btn)
        layout.addLayout(input_row)
        self._log("info", "Demo mode: simulated screen, no real clicks."
                  if demo else "Set your free LLM API in ⚙ LLM Settings, then Run.")

    def _log(self, kind: str, msg: str) -> None:
        icons = {"action": "🖱", "say": "💬", "error": "⚠", "blocked": "⛔",
                 "confirm": "✋", "guide": "👉", "status": "✓", "info": "ℹ"}
        self.log.addItem(f"{icons.get(kind, '•')} {msg}")
        self.log.scrollToBottom()

    def _settings(self):
        SettingsDialog(self.settings, self).exec()

    def _start(self):
        task = self.input.text().strip()
        if not task or (self.worker and self.worker.isRunning()):
            return
        self.settings.mode = self.mode.currentText()
        if not self.demo and not self.settings.configured:
            QMessageBox.information(self, "LLM not configured",
                                    "Open ⚙ LLM Settings and set base URL + model "
                                    "(your free LLM API works).")
            return
        self._log("info", f"Task: {task}")
        self.status.setText("● Working…")
        self.run_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        self.worker = Worker(self.settings, task, demo=self.demo)
        self.worker.event.connect(self._on_event)
        self.worker.confirm_request.connect(self._on_confirm)
        self.worker.finished_run.connect(self._on_finished)
        self.worker.start()

    def _on_event(self, kind: str, msg: str):
        self._log(kind, msg)

    def _on_confirm(self, what: str, reason: str):
        ans = QMessageBox.question(
            self, "SAI needs confirmation",
            f"Allow this action?\n\n{what}\n({reason})")
        if self.worker:
            self.worker.answer_confirm(ans == QMessageBox.StandardButton.Yes)

    def _stop(self):
        if self.worker:
            self.worker.kill.stop()
            self._log("info", "Stop requested")

    def _on_finished(self, status: str, message: str):
        self.status.setText("● Ready")
        self.run_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.overlay.hide()
        self._log("status", f"{status} {message}".strip())

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape and self.worker:
            import time
            if self.worker.kill.esc_pressed(time.time()):
                self._log("info", "Esc twice — stopped")
        super().keyPressEvent(event)


def main(argv: list[str] | None = None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    app = QApplication(sys.argv)
    app.setStyleSheet(STYLE)
    win = MainWindow(demo="--demo" in argv)
    win.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
