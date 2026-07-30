"""執行實際 GUI 與裝置擷取，產生 QA 截圖。"""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from nanodla.app import MainWindow  # noqa: E402
from nanodla.styles import APP_STYLESHEET  # noqa: E402


def main() -> int:
    output_path = PROJECT_ROOT / "docs" / "nanodla-studio.png"
    output_path.parent.mkdir(parents=True, exist_ok=True)

    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(APP_STYLESHEET)
    window = MainWindow()
    window.resize(1280, 760)
    for channel, checkbox in window.channel_checks.items():
        checkbox.setChecked(channel in ("D0", "D1"))
    window.time_unit.setCurrentText("ms")
    window.time_value.setValue(5.0)
    window.refresh_value.setValue(12.0)
    window.samplerate_combo.setCurrentIndex(
        window.samplerate_combo.findData(24_000_000.0)
    )
    window.trigger_mode.setCurrentIndex(0)
    window.record_checkbox.setChecked(False)
    window.show()

    def start_capture() -> None:
        if window.read_button.isEnabled() and not window.read_button.isChecked():
            window.read_button.click()

    def save_and_close() -> None:
        if not window.grab().save(str(output_path)):
            raise RuntimeError(f"無法儲存截圖：{output_path}")
        window.close()
        app.quit()

    QTimer.singleShot(700, start_capture)
    QTimer.singleShot(3000, save_and_close)
    exit_code = app.exec()
    print(output_path)
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
