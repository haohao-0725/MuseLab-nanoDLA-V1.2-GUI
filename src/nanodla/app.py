"""nanoDLA Studio 主視窗。"""

from __future__ import annotations

import math
import sys
import time
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from threading import Event

from PySide6.QtCore import QObject, QSettings, QThread, QTimer, Qt, Signal, Slot
from PySide6.QtGui import QColor, QCloseEvent, QIcon
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from . import __version__
from .acquisition import (
    CaptureCancelled,
    CaptureFrame,
    DEFAULT_SAMPLERATE_HZ,
    SAMPLERATE_OPTIONS,
    SigrokAcquisition,
    resolve_sigrok_cli,
    scan_logic_analyzer,
)
from .recording import CsvRecorder, RecordingStats
from .styles import APP_STYLESHEET
from .waveform_widget import WaveformWidget


CHANNELS = [f"D{index}" for index in range(8)]
DEFAULT_COLORS = [
    "#4DE3A6",
    "#FFCB6B",
    "#5CC8FF",
    "#FF6B8A",
    "#B79CFF",
    "#FF9E64",
    "#7FDBFF",
    "#C3E88D",
]


class ScanBridge(QObject):
    """將 executor callback 安全送回 Qt main thread。"""

    result = Signal(bool, object, str)


class AcquisitionWorker(QObject):
    """在獨立 QThread 中連續擷取。"""

    frame_ready = Signal(object)
    recording_complete = Signal(object)
    error = Signal(str)
    finished = Signal()

    def __init__(
        self,
        channels: list[str],
        duration_s: float,
        target_refresh_hz: float,
        samplerate_hz: float,
        trigger: str | None,
        recording_path: Path | None,
    ) -> None:
        super().__init__()
        self.channels = channels
        self.duration_s = duration_s
        self.target_refresh_hz = target_refresh_hz
        self.samplerate_hz = samplerate_hz
        self.trigger = trigger
        self.recording_path = recording_path
        self.stop_event = Event()
        self.acquisition: SigrokAcquisition | None = None

    @Slot()
    def run(self) -> None:
        recorder: CsvRecorder | None = None
        pending_error: Exception | None = None
        try:
            self.acquisition = SigrokAcquisition()
            if self.recording_path is not None:
                recorder = CsvRecorder(
                    self.recording_path,
                    self.channels,
                    self.samplerate_hz,
                )
            target_period = 1.0 / self.target_refresh_hz
            session_started = time.perf_counter()
            frame_index = 0
            while not self.stop_event.is_set():
                loop_started = time.perf_counter()
                frame = self.acquisition.capture(
                    self.channels,
                    self.duration_s,
                    self.stop_event,
                    samplerate_hz=self.samplerate_hz,
                    trigger=self.trigger,
                    include_raw=recorder is not None,
                )
                if recorder is not None:
                    assert frame.raw_states is not None
                    recorder.append(
                        frame_index,
                        loop_started - session_started,
                        frame.samplerate_hz,
                        frame.raw_states,
                    )
                self.frame_ready.emit(frame)
                frame_index += 1
                remaining = target_period - (time.perf_counter() - loop_started)
                if remaining > 0:
                    self.stop_event.wait(remaining)
        except CaptureCancelled:
            pass
        except Exception as error:  # GUI 邊界統一轉成可讀訊息。
            pending_error = error
        finally:
            if recorder is not None:
                try:
                    self.recording_complete.emit(recorder.close())
                except Exception as error:
                    pending_error = pending_error or error
            if pending_error is not None:
                self.error.emit(str(pending_error))
            self.finished.emit()

    def stop(self) -> None:
        self.stop_event.set()
        if self.acquisition is not None:
            self.acquisition.cancel()


class MainWindow(QMainWindow):
    """主應用程式視窗。"""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(f"nanoDLA Studio {__version__}")
        self.resize(1280, 760)
        self.setMinimumSize(1030, 650)
        self.settings = QSettings("PRPR Research", "nanoDLA Studio")
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="device-scan")
        self.scan_bridge = ScanBridge()
        self.scan_bridge.result.connect(self._apply_scan_result)
        self.scan_future: Future | None = None
        self.scan_timer = QTimer(self)
        self.scan_timer.setInterval(2200)
        self.scan_timer.timeout.connect(self._schedule_scan)

        self.worker_thread: QThread | None = None
        self.worker: AcquisitionWorker | None = None
        self.is_reading = False
        self.frame_counter = 0
        self.frame_clock = time.perf_counter()
        self.actual_refresh_hz = math.nan
        self.recording_path: Path | None = None
        self.color_values = {
            channel: str(self.settings.value(f"color/{channel}", DEFAULT_COLORS[index]))
            for index, channel in enumerate(CHANNELS)
        }
        self.channel_checks: dict[str, QCheckBox] = {}
        self.color_buttons: dict[str, QPushButton] = {}

        self._build_ui()
        self._restore_settings()
        self._update_visible_channels()
        self._set_connection(False)
        self.scan_timer.start()
        QTimer.singleShot(100, self._schedule_scan)

    def _build_ui(self) -> None:
        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._build_top_bar())

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        body.addWidget(self._build_side_panel())

        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(22, 18, 22, 14)
        content_layout.setSpacing(10)
        self.waveform = WaveformWidget()
        content_layout.addWidget(self.waveform, 1)

        footer = QHBoxLayout()
        self.footer_status = QLabel(
            f"{self._format_samplerate(DEFAULT_SAMPLERATE_HZ)} · "
            "waiting for analyzer"
        )
        self.footer_status.setObjectName("footerStatus")
        self.error_status = QLabel("")
        self.error_status.setObjectName("errorStatus")
        self.error_status.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.record_status = QLabel("")
        self.record_status.setObjectName("recordStatus")
        self.record_status.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        footer.addWidget(self.footer_status)
        footer.addStretch(1)
        footer.addWidget(self.record_status)
        footer.addWidget(self.error_status)
        content_layout.addLayout(footer)
        body.addWidget(content, 1)

        body_holder = QWidget()
        body_holder.setLayout(body)
        root.addWidget(body_holder, 1)
        self.setCentralWidget(central)

        resource_root = (
            Path(sys._MEIPASS)  # type: ignore[attr-defined]
            if getattr(sys, "_MEIPASS", None)
            else Path(__file__).resolve().parents[2]
        )
        icon_path = resource_root / "assets" / "nanodla.svg"
        if icon_path.is_file():
            self.setWindowIcon(QIcon(str(icon_path)))

    def _build_top_bar(self) -> QWidget:
        bar = QFrame()
        bar.setObjectName("topBar")
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(22, 12, 22, 12)
        layout.setSpacing(12)

        mark = QLabel("DLA")
        mark.setObjectName("brandMark")
        brand = QLabel("nanoDLA STUDIO")
        brand.setObjectName("brand")
        layout.addWidget(mark)
        layout.addWidget(brand)
        layout.addStretch(1)

        self.connection_pill = QLabel("●  DISCONNECTED")
        self.connection_pill.setObjectName("connectionPill")
        layout.addWidget(self.connection_pill)
        return bar

    def _build_side_panel(self) -> QWidget:
        panel = QFrame()
        panel.setObjectName("sidePanel")
        panel.setFixedWidth(280)
        outer_layout = QVBoxLayout(panel)
        outer_layout.setContentsMargins(0, 0, 0, 0)
        outer_layout.setSpacing(0)

        scroll = QScrollArea()
        scroll.setObjectName("sideScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll_content = QWidget()
        scroll_content.setObjectName("sideScrollContent")
        layout = QVBoxLayout(scroll_content)
        layout.setContentsMargins(20, 20, 20, 18)
        layout.setSpacing(10)

        channels_title = QLabel("CHANNELS")
        channels_title.setObjectName("sectionTitle")
        layout.addWidget(channels_title)

        for index, channel in enumerate(CHANNELS):
            row = QHBoxLayout()
            checkbox = QCheckBox(channel)
            checkbox.setChecked(index < 2)
            checkbox.toggled.connect(self._update_visible_channels)
            color_button = QPushButton()
            color_button.setObjectName("colorButton")
            color_button.setToolTip(f"Select {channel} color")
            color_button.clicked.connect(
                lambda checked=False, name=channel: self._choose_color(name)
            )
            self.channel_checks[channel] = checkbox
            self.color_buttons[channel] = color_button
            self._apply_color_button(channel)
            row.addWidget(checkbox)
            row.addStretch(1)
            row.addWidget(color_button)
            layout.addLayout(row)

        layout.addSpacing(12)
        acquisition_title = QLabel("ACQUISITION")
        acquisition_title.setObjectName("sectionTitle")
        layout.addWidget(acquisition_title)

        samplerate_label = QLabel("Sample rate")
        samplerate_label.setObjectName("hint")
        layout.addWidget(samplerate_label)
        self.samplerate_combo = QComboBox()
        for label, samplerate_hz, _ in SAMPLERATE_OPTIONS:
            self.samplerate_combo.addItem(label, samplerate_hz)
        self.samplerate_combo.setCurrentIndex(
            self.samplerate_combo.findData(DEFAULT_SAMPLERATE_HZ)
        )
        self.samplerate_combo.currentIndexChanged.connect(
            self._update_capture_estimate
        )
        layout.addWidget(self.samplerate_combo)

        trigger_label = QLabel("Edge trigger")
        trigger_label.setObjectName("hint")
        layout.addWidget(trigger_label)
        trigger_row = QHBoxLayout()
        self.trigger_mode = QComboBox()
        self.trigger_mode.addItem("Free run", None)
        self.trigger_mode.addItem("Rising ↑", "r")
        self.trigger_mode.addItem("Falling ↓", "f")
        self.trigger_mode.currentIndexChanged.connect(
            self._update_trigger_controls
        )
        self.trigger_channel = QComboBox()
        self.trigger_channel.addItems(CHANNELS)
        self.trigger_channel.setEnabled(False)
        trigger_row.addWidget(self.trigger_mode, 1)
        trigger_row.addWidget(self.trigger_channel)
        layout.addLayout(trigger_row)

        self.capture_info = QLabel("")
        self.capture_info.setObjectName("captureInfo")
        self.capture_info.setWordWrap(True)
        layout.addWidget(self.capture_info)

        layout.addSpacing(12)
        view_title = QLabel("VIEW & RECORD")
        view_title.setObjectName("sectionTitle")
        layout.addWidget(view_title)

        time_label = QLabel("Horizontal time")
        time_label.setObjectName("hint")
        layout.addWidget(time_label)
        time_row = QHBoxLayout()
        self.time_value = QDoubleSpinBox()
        self.time_value.setDecimals(2)
        self.time_value.setRange(0.01, 100.0)
        self.time_value.setValue(5.0)
        self.time_value.setSingleStep(0.5)
        self.time_unit = QComboBox()
        self.time_unit.addItems(["µs", "ms"])
        self.time_unit.setCurrentText("ms")
        self._last_time_unit = "ms"
        self.time_unit.currentTextChanged.connect(self._time_unit_changed)
        self.time_value.valueChanged.connect(self._update_capture_estimate)
        time_row.addWidget(self.time_value, 1)
        time_row.addWidget(self.time_unit)
        layout.addLayout(time_row)

        refresh_label = QLabel("GUI target refresh (max 60 Hz)")
        refresh_label.setObjectName("hint")
        layout.addWidget(refresh_label)
        self.refresh_value = QDoubleSpinBox()
        self.refresh_value.setDecimals(1)
        self.refresh_value.setRange(0.5, 60.0)
        self.refresh_value.setValue(5.0)
        self.refresh_value.setSingleStep(1.0)
        self.refresh_value.setSuffix(" Hz")
        layout.addWidget(self.refresh_value)

        note = QLabel("Target only — actual fps depends on\nUSB, time window and disk speed.")
        note.setObjectName("hint")
        note.setWordWrap(True)
        layout.addWidget(note)

        self.record_checkbox = QCheckBox("Record raw CSV")
        self.record_checkbox.setToolTip(
            "Choose a CSV path when reading starts; recording ends when reading stops."
        )
        layout.addWidget(self.record_checkbox)
        record_hint = QLabel("Raw CSV can grow very quickly.")
        record_hint.setObjectName("hint")
        layout.addWidget(record_hint)
        layout.addStretch(1)

        scroll.setWidget(scroll_content)
        outer_layout.addWidget(scroll, 1)

        action_bar = QFrame()
        action_bar.setObjectName("actionBar")
        action_layout = QVBoxLayout(action_bar)
        action_layout.setContentsMargins(20, 12, 20, 18)
        self.read_button = QPushButton("●  READING OFF")
        self.read_button.setObjectName("readButton")
        self.read_button.setCheckable(True)
        self.read_button.toggled.connect(self._toggle_reading)
        action_layout.addWidget(self.read_button)
        outer_layout.addWidget(action_bar)

        self._update_capture_estimate()
        return panel

    def _restore_settings(self) -> None:
        for index, channel in enumerate(CHANNELS):
            default = index < 2
            enabled = self.settings.value(
                f"channel/{channel}", default, type=bool
            )
            self.channel_checks[channel].setChecked(enabled)
        saved_unit = str(self.settings.value("view/time_unit", "ms"))
        saved_unit = saved_unit if saved_unit in ("µs", "ms") else "ms"
        self.time_unit.blockSignals(True)
        self.time_unit.setCurrentText(saved_unit)
        self.time_unit.blockSignals(False)
        self._last_time_unit = saved_unit
        self._configure_time_range(saved_unit)
        self.time_value.setValue(float(self.settings.value("view/time_value", 5.0)))
        self.refresh_value.setValue(
            float(self.settings.value("view/refresh_hz", 5.0))
        )
        saved_samplerate = float(
            self.settings.value(
                "acquisition/samplerate_hz",
                DEFAULT_SAMPLERATE_HZ,
            )
        )
        samplerate_index = self.samplerate_combo.findData(saved_samplerate)
        self.samplerate_combo.setCurrentIndex(
            samplerate_index if samplerate_index >= 0 else
            self.samplerate_combo.findData(DEFAULT_SAMPLERATE_HZ)
        )
        saved_trigger_mode = self.settings.value(
            "acquisition/trigger_mode",
            None,
        )
        trigger_index = self.trigger_mode.findData(saved_trigger_mode)
        self.trigger_mode.setCurrentIndex(max(0, trigger_index))
        saved_trigger_channel = str(
            self.settings.value("acquisition/trigger_channel", "D0")
        )
        self.trigger_channel.setCurrentText(
            saved_trigger_channel if saved_trigger_channel in CHANNELS else "D0"
        )
        self.record_checkbox.setChecked(
            self.settings.value("record/enabled", False, type=bool)
        )
        self._update_trigger_controls()
        self._update_capture_estimate()

    def _save_settings(self) -> None:
        for channel, checkbox in self.channel_checks.items():
            self.settings.setValue(f"channel/{channel}", checkbox.isChecked())
            self.settings.setValue(f"color/{channel}", self.color_values[channel])
        self.settings.setValue("view/time_value", self.time_value.value())
        self.settings.setValue("view/time_unit", self.time_unit.currentText())
        self.settings.setValue("view/refresh_hz", self.refresh_value.value())
        self.settings.setValue(
            "acquisition/samplerate_hz",
            self._samplerate_hz(),
        )
        self.settings.setValue(
            "acquisition/trigger_mode",
            self.trigger_mode.currentData(),
        )
        self.settings.setValue(
            "acquisition/trigger_channel",
            self.trigger_channel.currentText(),
        )
        self.settings.setValue("record/enabled", self.record_checkbox.isChecked())
        self.settings.sync()

    def _selected_channels(self) -> list[str]:
        return [
            channel
            for channel in CHANNELS
            if self.channel_checks[channel].isChecked()
        ]

    def _duration_seconds(self) -> float:
        multiplier = 1e-6 if self.time_unit.currentText() == "µs" else 1e-3
        return self.time_value.value() * multiplier

    def _samplerate_hz(self) -> float:
        return float(self.samplerate_combo.currentData())

    def _trigger_value(self) -> str | None:
        edge = self.trigger_mode.currentData()
        if edge is None:
            return None
        return f"{self.trigger_channel.currentText()}={edge}"

    def _trigger_description(self) -> str:
        edge = self.trigger_mode.currentData()
        if edge is None:
            return "free run"
        direction = "rising" if edge == "r" else "falling"
        return f"{self.trigger_channel.currentText()} {direction} edge"

    @staticmethod
    def _format_samplerate(samplerate_hz: float) -> str:
        if samplerate_hz >= 1_000_000:
            return f"{samplerate_hz / 1_000_000:g} MS/s"
        return f"{samplerate_hz / 1_000:g} kS/s"

    @staticmethod
    def _format_resolution(seconds: float) -> str:
        if seconds < 1e-6:
            return f"{seconds * 1e9:.1f} ns"
        if seconds < 1e-3:
            return f"{seconds * 1e6:.1f} µs"
        return f"{seconds * 1e3:.1f} ms"

    @Slot()
    def _update_capture_estimate(self) -> None:
        if not hasattr(self, "capture_info"):
            return
        samplerate_hz = self._samplerate_hz()
        sample_count = max(2, int(round(samplerate_hz * self._duration_seconds())))
        resolution = self._format_resolution(1.0 / samplerate_hz)
        kibibytes = sample_count / 1024
        self.capture_info.setText(
            f"{resolution} resolution\n"
            f"{sample_count:,} samples · {kibibytes:,.1f} KiB/frame"
        )

    @Slot()
    def _update_trigger_controls(self) -> None:
        trigger_enabled = (
            self.trigger_mode.currentData() is not None
            and not self.is_reading
        )
        self.trigger_channel.setEnabled(trigger_enabled)

    def _configure_time_range(self, unit: str) -> None:
        if unit == "µs":
            self.time_value.setDecimals(1)
            self.time_value.setRange(10.0, 100_000.0)
            self.time_value.setSingleStep(10.0)
        else:
            self.time_value.setDecimals(2)
            self.time_value.setRange(0.01, 100.0)
            self.time_value.setSingleStep(0.5)

    @Slot(str)
    def _time_unit_changed(self, unit: str) -> None:
        old_multiplier = 1e-6 if self._last_time_unit == "µs" else 1e-3
        new_multiplier = 1e-6 if unit == "µs" else 1e-3
        duration_s = self.time_value.value() * old_multiplier
        self._configure_time_range(unit)
        self.time_value.setValue(duration_s / new_multiplier)
        self._last_time_unit = unit
        self._update_capture_estimate()

    @Slot()
    def _update_visible_channels(self) -> None:
        if not hasattr(self, "waveform"):
            return
        selected = self._selected_channels()
        colors = {
            channel: QColor(self.color_values[channel]) for channel in selected
        }
        self.waveform.set_channels(selected, colors)
        self.read_button.setEnabled(bool(selected) and not self.is_reading)

    def _apply_color_button(self, channel: str) -> None:
        color = QColor(self.color_values[channel])
        text_color = "#07100C" if color.lightness() > 120 else "#F5F7F6"
        self.color_buttons[channel].setStyleSheet(
            "QPushButton {"
            f"background: {color.name()}; color: {text_color}; "
            f"border: 1px solid {color.lighter(135).name()};"
            "}"
        )

    def _choose_color(self, channel: str) -> None:
        chosen = QColorDialog.getColor(
            QColor(self.color_values[channel]),
            self,
            f"Select {channel} color",
        )
        if not chosen.isValid():
            return
        self.color_values[channel] = chosen.name()
        self._apply_color_button(channel)
        self._update_visible_channels()
        self.settings.setValue(f"color/{channel}", chosen.name())

    def _set_controls_enabled(self, enabled: bool) -> None:
        for checkbox in self.channel_checks.values():
            checkbox.setEnabled(enabled)
        self.time_value.setEnabled(enabled)
        self.time_unit.setEnabled(enabled)
        self.refresh_value.setEnabled(enabled)
        self.record_checkbox.setEnabled(enabled)
        self.samplerate_combo.setEnabled(enabled)
        self.trigger_mode.setEnabled(enabled)
        if enabled:
            self._update_trigger_controls()
        else:
            self.trigger_channel.setEnabled(False)

    @Slot(bool)
    def _toggle_reading(self, enabled: bool) -> None:
        if enabled:
            self._start_reading()
        else:
            self._stop_reading()

    def _start_reading(self) -> None:
        channels = self._selected_channels()
        if not channels:
            self.read_button.blockSignals(True)
            self.read_button.setChecked(False)
            self.read_button.blockSignals(False)
            return
        if self.worker_thread is not None:
            return

        samplerate_hz = self._samplerate_hz()
        trigger = self._trigger_value()
        if trigger is not None:
            trigger_channel = trigger.split("=", 1)[0]
            if trigger_channel not in channels:
                self.error_status.setText(
                    f"Enable {trigger_channel} before using it as the trigger."
                )
                self._reset_read_button()
                return

        recording_path: Path | None = None
        if self.record_checkbox.isChecked():
            default_name = (
                "nanoDLA_"
                + datetime.now().strftime("%Y%m%d_%H%M%S")
                + ".csv"
            )
            initial_path = Path.home() / "Documents" / default_name
            chosen_path, _ = QFileDialog.getSaveFileName(
                self,
                "Save nanoDLA CSV session",
                str(initial_path),
                "CSV files (*.csv)",
            )
            if not chosen_path:
                self._reset_read_button()
                return
            recording_path = Path(chosen_path)
            if recording_path.suffix.lower() != ".csv":
                recording_path = recording_path.with_suffix(".csv")

        self._save_settings()
        self.recording_path = recording_path
        self.is_reading = True
        self.scan_timer.stop()
        self._set_controls_enabled(False)
        self.read_button.setEnabled(True)
        self.read_button.setText("●  READING ON")
        self.error_status.setText("")
        self.record_status.setText(
            f"● REC  {recording_path.name}" if recording_path else ""
        )
        waiting_text = (
            f"waiting for {self._trigger_description()}"
            if trigger is not None
            else "acquiring first frame"
        )
        self.waveform.clear_frame(
            "WAITING FOR TRIGGER" if trigger is not None else "ACQUIRING…"
        )
        self.footer_status.setText(
            f"{self._format_samplerate(samplerate_hz)} · {waiting_text}"
        )
        self.frame_counter = 0
        self.frame_clock = time.perf_counter()

        self.worker_thread = QThread(self)
        self.worker = AcquisitionWorker(
            channels,
            self._duration_seconds(),
            self.refresh_value.value(),
            samplerate_hz,
            trigger,
            recording_path,
        )
        self.worker.moveToThread(self.worker_thread)
        self.worker_thread.started.connect(self.worker.run)
        self.worker.frame_ready.connect(self._handle_frame)
        self.worker.recording_complete.connect(self._handle_recording_complete)
        self.worker.error.connect(self._handle_capture_error)
        self.worker.finished.connect(self._worker_finished)
        self.worker.finished.connect(self.worker_thread.quit)
        self.worker_thread.finished.connect(self.worker_thread.deleteLater)
        self.worker_thread.start()

    def _stop_reading(self) -> None:
        if self.worker is not None:
            samplerate = self._format_samplerate(self._samplerate_hz())
            status = (
                f"{samplerate} · stopping and flushing CSV"
                if self.recording_path is not None
                else f"{samplerate} · stopping"
            )
            self.footer_status.setText(status)
            self.worker.stop()
        elif self.is_reading:
            self._worker_finished()

    @Slot(object)
    def _handle_frame(self, frame: CaptureFrame) -> None:
        self.waveform.set_frame(frame)
        self._set_connection(True)
        self.frame_counter += 1
        elapsed = time.perf_counter() - self.frame_clock
        if elapsed >= 0.8:
            self.actual_refresh_hz = self.frame_counter / elapsed
            self.frame_counter = 0
            self.frame_clock = time.perf_counter()
        refresh_text = (
            f"{self.actual_refresh_hz:.1f} fps"
            if math.isfinite(self.actual_refresh_hz)
            else "measuring fps"
        )
        self.footer_status.setText(
            f"{self._format_samplerate(frame.samplerate_hz)} · "
            f"{frame.sample_count:,} samples · {refresh_text}"
        )

    @Slot(str)
    def _handle_capture_error(self, message: str) -> None:
        self.error_status.setText(self._friendly_error(message))
        self._set_connection(False)
        self.waveform.clear_frame("ACQUISITION STOPPED")

    @Slot(object)
    def _handle_recording_complete(self, stats: RecordingStats) -> None:
        size_mb = stats.bytes_written / (1024 * 1024)
        self.record_status.setText(
            f"✓ CSV SAVED  {stats.path.name} · {size_mb:.1f} MB"
        )
        self.recording_path = None

    def _reset_read_button(self) -> None:
        self.read_button.blockSignals(True)
        self.read_button.setChecked(False)
        self.read_button.setText("●  READING OFF")
        self.read_button.blockSignals(False)

    @staticmethod
    def _friendly_error(message: str) -> str:
        lowered = message.lower()
        if "cannot claim" in lowered or "failed to open" in lowered:
            return "Analyzer busy — close PulseView and try again."
        if "no devices found" in lowered:
            return "Analyzer disconnected."
        compact = " ".join(message.split())
        return compact[:150] + ("…" if len(compact) > 150 else "")

    @Slot()
    def _worker_finished(self) -> None:
        thread = self.worker_thread
        self.worker = None
        self.worker_thread = None
        self.is_reading = False
        self._reset_read_button()
        self.recording_path = None
        self._set_controls_enabled(True)
        self._update_visible_channels()
        self.scan_timer.start()
        QTimer.singleShot(100, self._schedule_scan)
        if thread is not None and thread.isRunning():
            thread.quit()

    @Slot()
    def _schedule_scan(self) -> None:
        if self.is_reading:
            return
        if self.scan_future is not None and not self.scan_future.done():
            return
        try:
            executable = resolve_sigrok_cli()
        except FileNotFoundError as error:
            self._apply_scan_result(False, [], str(error))
            return
        self.scan_future = self.executor.submit(scan_logic_analyzer, executable)
        self.scan_future.add_done_callback(self._scan_completed)

    def _scan_completed(self, future: Future) -> None:
        try:
            connected, channels, detail = future.result()
        except Exception as error:
            connected, channels, detail = False, [], str(error)
        self.scan_bridge.result.emit(connected, channels, detail)

    @Slot(bool, object, str)
    def _apply_scan_result(
        self, connected: bool, channels: list[str], detail: str
    ) -> None:
        del channels
        self._set_connection(connected)
        if connected:
            self.error_status.setText("")
            if not self.is_reading:
                self.footer_status.setText(
                    f"{self._format_samplerate(self._samplerate_hz())} · "
                    "analyzer ready"
                )
        elif not self.is_reading:
            self.footer_status.setText(
                f"{self._format_samplerate(self._samplerate_hz())} · "
                "waiting for analyzer"
            )
            if "sigrok-cli" in detail:
                self.error_status.setText(detail)

    def _set_connection(self, connected: bool) -> None:
        if connected:
            self.connection_pill.setText("●  CONNECTED")
            self.connection_pill.setStyleSheet(
                "color: #4DE3A6; border-color: #2D7258; background: #10231C;"
            )
        else:
            self.connection_pill.setText("●  DISCONNECTED")
            self.connection_pill.setStyleSheet(
                "color: #7D8985; border-color: #2A3934; background: #111B18;"
            )

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 - Qt API
        self._save_settings()
        self.scan_timer.stop()
        if self.worker is not None:
            self.worker.stop()
        if self.worker_thread is not None and self.worker_thread.isRunning():
            self.worker_thread.quit()
            if not self.worker_thread.wait(1000):
                event.ignore()
                QTimer.singleShot(250, self.close)
                return
        self.executor.shutdown(wait=False, cancel_futures=True)
        event.accept()


def run() -> int:
    """建立 QApplication 並執行 event loop。"""

    app = QApplication(sys.argv)
    app.setApplicationName("nanoDLA Studio")
    app.setOrganizationName("PRPR Research")
    app.setApplicationVersion(__version__)
    app.setStyle("Fusion")
    app.setStyleSheet(APP_STYLESHEET)
    window = MainWindow()
    window.show()
    return app.exec()
