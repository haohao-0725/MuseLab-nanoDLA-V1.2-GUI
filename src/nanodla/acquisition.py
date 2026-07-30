"""sigrok-cli 裝置掃描、擷取與波形分析。"""

from __future__ import annotations

import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from threading import Event

import numpy as np


DEFAULT_SAMPLERATE_HZ = 24_000_000.0
SAMPLERATE_OPTIONS: tuple[tuple[str, float, str], ...] = (
    ("20 kHz", 20_000.0, "20k"),
    ("25 kHz", 25_000.0, "25k"),
    ("50 kHz", 50_000.0, "50k"),
    ("100 kHz", 100_000.0, "100k"),
    ("200 kHz", 200_000.0, "200k"),
    ("250 kHz", 250_000.0, "250k"),
    ("500 kHz", 500_000.0, "500k"),
    ("1 MHz", 1_000_000.0, "1m"),
    ("2 MHz", 2_000_000.0, "2m"),
    ("3 MHz", 3_000_000.0, "3m"),
    ("4 MHz", 4_000_000.0, "4m"),
    ("6 MHz", 6_000_000.0, "6m"),
    ("8 MHz", 8_000_000.0, "8m"),
    ("12 MHz", 12_000_000.0, "12m"),
    ("16 MHz", 16_000_000.0, "16m"),
    ("24 MHz", 24_000_000.0, "24m"),
)
SAMPLERATE_ARGUMENTS = {
    samplerate_hz: argument
    for _, samplerate_hz, argument in SAMPLERATE_OPTIONS
}
WINDOWS_NO_WINDOW = 0x08000000 if os.name == "nt" else 0
CHANNEL_PATTERN = re.compile(r"with\s+\d+\s+channels?:\s*(.+)$", re.IGNORECASE)
CSV_CHANNEL_PATTERN = re.compile(r"Channels \(\d+/\d+\):\s*(.+)", re.IGNORECASE)
CSV_SAMPLERATE_PATTERN = re.compile(
    r"Samplerate:\s*([0-9.]+)\s*([kMGT]?Hz)", re.IGNORECASE
)


@dataclass(frozen=True)
class ChannelMetrics:
    """單一 digital channel 的基本量測結果。"""

    frequency_hz: float
    duty_percent: float
    edge_count: int


@dataclass(frozen=True)
class DisplayTrace:
    """已壓縮、可交給 GUI 繪製的階梯訊號。"""

    initial_state: int
    edge_times_s: np.ndarray
    dense: bool


@dataclass(frozen=True)
class CaptureFrame:
    """一次擷取後 GUI 所需的完整資料。"""

    duration_s: float
    samplerate_hz: float
    traces: dict[str, DisplayTrace]
    metrics: dict[str, ChannelMetrics]
    sample_count: int
    acquisition_seconds: float
    raw_states: dict[str, np.ndarray] | None = None


class CaptureCancelled(RuntimeError):
    """使用者要求中止擷取。"""


def _project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _application_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return _project_root()


def resolve_sigrok_cli() -> Path:
    """依 portable runtime、系統安裝與 PATH 的順序尋找 sigrok-cli。"""

    candidates = [
        _application_root() / "runtime" / "sigrok-cli" / "sigrok-cli.exe",
        Path(r"C:\Program Files\sigrok\sigrok-cli\sigrok-cli.exe"),
        Path(r"C:\Program Files (x86)\sigrok\sigrok-cli\sigrok-cli.exe"),
    ]
    if getattr(sys, "_MEIPASS", None):
        candidates.insert(
            0,
            Path(sys._MEIPASS)  # type: ignore[attr-defined]
            / "runtime"
            / "sigrok-cli"
            / "sigrok-cli.exe",
        )
    path_candidate = shutil.which("sigrok-cli")
    if path_candidate:
        candidates.append(Path(path_candidate))

    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(
        "找不到 sigrok-cli。請保留程式旁的 runtime 資料夾，或安裝 sigrok-cli。"
    )


def scan_logic_analyzer(sigrok_cli: Path | None = None) -> tuple[bool, list[str], str]:
    """掃描 fx2lafw 裝置，僅回傳連線狀態與 channel，不暴露其他 MCU。"""

    executable = sigrok_cli or resolve_sigrok_cli()
    try:
        result = subprocess.run(
            [str(executable), "--driver", "fx2lafw", "--scan"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=6,
            creationflags=WINDOWS_NO_WINDOW,
        )
    except subprocess.TimeoutExpired:
        return False, [], "裝置掃描逾時"
    except OSError as error:
        return False, [], f"無法啟動擷取工具：{error}"

    output = "\n".join(part for part in (result.stdout, result.stderr) if part).strip()
    if result.returncode != 0:
        return False, [], output or "裝置掃描失敗"

    for line in output.splitlines():
        match = CHANNEL_PATTERN.search(line.strip())
        if match:
            channels = [item.strip() for item in match.group(1).split() if item.strip()]
            return True, channels, ""
    return False, [], "未偵測到相容的邏輯分析儀"


def _parse_samplerate(value: str, unit: str) -> float:
    multipliers = {
        "hz": 1.0,
        "khz": 1_000.0,
        "mhz": 1_000_000.0,
        "ghz": 1_000_000_000.0,
        "thz": 1_000_000_000_000.0,
    }
    return float(value) * multipliers[unit.lower()]


def read_sigrok_csv(path: Path) -> tuple[np.ndarray, dict[str, np.ndarray], float]:
    """讀取 sigrok CSV，時間以 samplerate 重建。"""

    channel_names: list[str] = []
    samplerate_hz: float | None = None
    data_start_line: int | None = None

    with path.open("r", encoding="utf-8-sig", errors="replace") as stream:
        for line_number, line in enumerate(stream):
            stripped = line.strip()
            if stripped.startswith(";"):
                channel_match = CSV_CHANNEL_PATTERN.search(stripped)
                if channel_match:
                    channel_names = [
                        item.strip() for item in channel_match.group(1).split(",")
                    ]
                samplerate_match = CSV_SAMPLERATE_PATTERN.search(stripped)
                if samplerate_match:
                    samplerate_hz = _parse_samplerate(
                        samplerate_match.group(1), samplerate_match.group(2)
                    )
                continue
            if stripped and all(
                value.strip().lower() == "logic" for value in stripped.split(",")
            ):
                data_start_line = line_number + 1
                break

    if samplerate_hz is None or not channel_names or data_start_line is None:
        raise ValueError("擷取檔缺少 samplerate 或 channel metadata。")

    # Windows sigrok-cli 會在最後一行寫入 FRAME-END；genfromtxt 的
    # skip_footer 可避免把 session marker 誤判成少一欄的 sample。
    with path.open("rb") as binary_stream:
        binary_stream.seek(0, os.SEEK_END)
        tail_size = min(binary_stream.tell(), 128)
        binary_stream.seek(-tail_size, os.SEEK_END)
        has_frame_end = b"FRAME-END" in binary_stream.read()

    matrix = np.genfromtxt(
        path,
        delimiter=",",
        dtype=np.uint8,
        skip_header=data_start_line,
        skip_footer=1 if has_frame_end else 0,
        ndmin=2,
    )
    if matrix.size == 0:
        raise ValueError("邏輯分析儀沒有回傳 sample。")
    if matrix.shape[1] != len(channel_names):
        raise ValueError("channel metadata 與擷取欄位數量不一致。")
    if np.any(matrix > 1):
        raise ValueError("擷取資料包含非 digital 0/1 值。")

    channels = {
        channel_name: matrix[:, index]
        for index, channel_name in enumerate(channel_names)
    }
    times_s = np.arange(matrix.shape[0], dtype=np.float64) / samplerate_hz
    return times_s, channels, samplerate_hz


def read_sigrok_binary(
    path: Path,
    channels: list[str],
    *,
    expected_samples: int | None = None,
    samplerate_hz: float = DEFAULT_SAMPLERATE_HZ,
) -> tuple[np.ndarray, dict[str, np.ndarray], float]:
    """讀取 fx2lafw packed binary；每個 sample 以一個 byte 保存 D0–D7。"""

    payload = path.read_bytes()
    marker_offsets = [
        offset
        for marker in (b"FRAME-END", b"FRAME-BEGIN")
        if (offset := payload.find(marker)) >= 0
    ]
    sample_bytes = payload[: min(marker_offsets)] if marker_offsets else payload
    packed = np.frombuffer(sample_bytes, dtype=np.uint8)
    if packed.size == 0:
        raise ValueError("邏輯分析儀沒有回傳 binary sample。")
    if expected_samples is not None and packed.size != expected_samples:
        raise ValueError(
            f"擷取資料不完整：預期 {expected_samples} samples，"
            f"實際收到 {packed.size}。"
        )

    states_by_channel: dict[str, np.ndarray] = {}
    for channel in channels:
        match = re.fullmatch(r"D([0-7])", channel)
        if match is None:
            raise ValueError(f"不支援的 fx2lafw channel：{channel}")
        bit_index = int(match.group(1))
        states_by_channel[channel] = ((packed >> bit_index) & 1).astype(
            np.uint8, copy=False
        )

    times_s = np.arange(packed.size, dtype=np.float64) / samplerate_hz
    return times_s, states_by_channel, samplerate_hz


def measure_waveform(states: np.ndarray, samplerate_hz: float) -> ChannelMetrics:
    """由 sample 計算 frequency、duty 與 edge count。"""

    if states.size < 2:
        return ChannelMetrics(math.nan, math.nan, 0)

    transitions = np.flatnonzero(np.diff(states.astype(np.int8)) != 0) + 1
    rising = transitions[states[transitions] == 1]
    frequency_hz = math.nan
    if rising.size >= 2:
        periods = np.diff(rising) / samplerate_hz
        median_period = float(np.median(periods))
        if median_period > 0:
            frequency_hz = 1.0 / median_period

    duty_percent = float(np.mean(states, dtype=np.float64) * 100.0)
    return ChannelMetrics(frequency_hz, duty_percent, int(transitions.size))


def compress_waveform(
    states: np.ndarray,
    samplerate_hz: float,
    *,
    maximum_edges: int = 6000,
) -> DisplayTrace:
    """只保留 transition time；超過畫面解析度時標記為 dense。"""

    if states.size == 0:
        return DisplayTrace(0, np.empty(0, dtype=np.float64), False)
    transitions = np.flatnonzero(np.diff(states.astype(np.int8)) != 0) + 1
    dense = transitions.size > maximum_edges
    if dense:
        transitions = transitions[
            np.linspace(0, transitions.size - 1, maximum_edges, dtype=np.int64)
        ]
    edge_times_s = transitions.astype(np.float64) / samplerate_hz
    return DisplayTrace(int(states[0]), edge_times_s, dense)


class SigrokAcquisition:
    """可中止的 blocking acquisition loop 核心。"""

    def __init__(self, sigrok_cli: Path | None = None) -> None:
        self.sigrok_cli = sigrok_cli or resolve_sigrok_cli()
        self._active_process: subprocess.Popen[str] | None = None

    def cancel(self) -> None:
        process = self._active_process
        if process is not None and process.poll() is None:
            process.terminate()

    def capture(
        self,
        channels: list[str],
        duration_s: float,
        stop_event: Event,
        *,
        samplerate_hz: float = DEFAULT_SAMPLERATE_HZ,
        trigger: str | None = None,
        include_raw: bool = False,
    ) -> CaptureFrame:
        if not channels:
            raise ValueError("至少要啟用一個 channel。")
        if samplerate_hz not in SAMPLERATE_ARGUMENTS:
            raise ValueError(f"不支援的 sample rate：{samplerate_hz:g} Hz")
        if trigger is not None and not re.fullmatch(r"D[0-7]=[rf]", trigger):
            raise ValueError(f"不支援的 trigger 設定：{trigger}")

        sample_count = max(2, int(round(samplerate_hz * duration_s)))
        started = time.perf_counter()

        with tempfile.TemporaryDirectory(prefix="nanodla_studio_") as temp_dir:
            output_path = Path(temp_dir) / "frame.bin"
            command = [
                str(self.sigrok_cli),
                "--driver",
                "fx2lafw",
                "--config",
                f"samplerate={SAMPLERATE_ARGUMENTS[samplerate_hz]}",
                "--samples",
                str(sample_count),
                "--channels",
                ",".join(channels),
            ]
            if trigger is not None:
                command.extend(["--triggers", trigger, "--wait-trigger"])
            command.extend(
                [
                    "--output-format",
                    "binary",
                    "--output-file",
                    str(output_path),
                ]
            )
            self._active_process = subprocess.Popen(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=WINDOWS_NO_WINDOW,
            )
            try:
                while self._active_process.poll() is None:
                    if stop_event.wait(0.03):
                        self._active_process.terminate()
                        try:
                            self._active_process.wait(timeout=1)
                        except subprocess.TimeoutExpired:
                            self._active_process.kill()
                        raise CaptureCancelled("使用者已停止讀取。")
                stdout, stderr = self._active_process.communicate()
                if stop_event.is_set():
                    raise CaptureCancelled("使用者已停止讀取。")
                if self._active_process.returncode != 0:
                    detail = (stderr or stdout).strip()
                    raise RuntimeError(
                        detail
                        or "無法開啟邏輯分析儀；請確認 driver 並關閉 PulseView。"
                    )
                times_s, states_by_channel, actual_samplerate_hz = read_sigrok_binary(
                    output_path,
                    channels,
                    expected_samples=sample_count,
                    samplerate_hz=samplerate_hz,
                )
            finally:
                self._active_process = None

        traces = {
            name: compress_waveform(states, actual_samplerate_hz)
            for name, states in states_by_channel.items()
        }
        metrics = {
            name: measure_waveform(states, actual_samplerate_hz)
            for name, states in states_by_channel.items()
        }
        actual_duration_s = (
            float(times_s[-1] + 1.0 / actual_samplerate_hz)
            if times_s.size
            else duration_s
        )
        return CaptureFrame(
            duration_s=actual_duration_s,
            samplerate_hz=actual_samplerate_hz,
            traces=traces,
            metrics=metrics,
            sample_count=int(times_s.size),
            acquisition_seconds=time.perf_counter() - started,
            raw_states=states_by_channel if include_raw else None,
        )
