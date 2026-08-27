"""nanoDLA Studio 應用程式進入點。"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from threading import Event


PROJECT_ROOT = Path(__file__).resolve().parent
SRC_ROOT = PROJECT_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from nanodla.acquisition import SigrokAcquisition, scan_logic_analyzer  # noqa: E402
from nanodla.app import run  # noqa: E402


def run_startup_test() -> int:
    """驗證打包後的 Qt runtime 與 Windows platform plugin 可正常載入。"""

    from PySide6.QtWidgets import QApplication

    application = QApplication([sys.argv[0]])
    application.processEvents()
    return 0


def run_self_test(output_path: Path) -> int:
    """供打包後驗證使用，不開啟 GUI。"""

    connected, channels, detail = scan_logic_analyzer()
    payload: dict[str, object] = {
        "connected": connected,
        "channels": channels,
        "detail": detail,
    }
    exit_code = 1
    if connected:
        frame = SigrokAcquisition().capture(["D0"], 0.001, Event())
        payload["capture"] = {
            "sample_count": frame.sample_count,
            "samplerate_hz": frame.samplerate_hz,
            "duration_s": frame.duration_s,
        }
        exit_code = 0
    output_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return exit_code


if __name__ == "__main__":
    if "--startup-test" in sys.argv:
        raise SystemExit(run_startup_test())
    if "--self-test" in sys.argv:
        argument_index = sys.argv.index("--self-test")
        destination = (
            Path(sys.argv[argument_index + 1])
            if len(sys.argv) > argument_index + 1
            else PROJECT_ROOT / "self-test.json"
        )
        raise SystemExit(run_self_test(destination))
    raise SystemExit(run())
