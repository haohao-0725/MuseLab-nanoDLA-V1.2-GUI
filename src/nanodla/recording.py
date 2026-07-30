"""非同步 raw CSV session recorder。"""

from __future__ import annotations

import queue
import threading
from dataclasses import dataclass
from pathlib import Path

import numpy as np


@dataclass(frozen=True)
class RecordingStats:
    """CSV session 完成後的統計。"""

    path: Path
    bytes_written: int
    frame_count: int
    row_count: int


@dataclass(frozen=True)
class _RecordingFrame:
    frame_index: int
    session_offset_s: float
    samplerate_hz: float
    states: dict[str, np.ndarray]


class CsvRecorder:
    """以獨立 thread 寫 raw sample，避免阻塞 Qt 繪圖。"""

    def __init__(
        self,
        path: Path,
        channels: list[str],
        samplerate_hz: float,
    ) -> None:
        self.path = path
        self.channels = list(channels)
        self.samplerate_hz = samplerate_hz
        self._queue: queue.Queue[_RecordingFrame | None] = queue.Queue(maxsize=2)
        self._thread = threading.Thread(
            target=self._writer_loop,
            name="nanodla-csv-writer",
            daemon=True,
        )
        self._error: Exception | None = None
        self._frame_count = 0
        self._row_count = 0
        self._thread.start()

    def append(
        self,
        frame_index: int,
        session_offset_s: float,
        samplerate_hz: float,
        states: dict[str, np.ndarray],
    ) -> None:
        """將一個完整 acquisition frame 排入寫入佇列。"""

        self._put(
            _RecordingFrame(
                frame_index=frame_index,
                session_offset_s=session_offset_s,
                samplerate_hz=samplerate_hz,
                states=states,
            )
        )

    def close(self) -> RecordingStats:
        """寫完佇列、關檔並回傳統計。"""

        self._put(None)
        self._thread.join()
        self._raise_if_failed()
        return RecordingStats(
            path=self.path,
            bytes_written=self.path.stat().st_size,
            frame_count=self._frame_count,
            row_count=self._row_count,
        )

    def _raise_if_failed(self) -> None:
        if self._error is not None:
            raise RuntimeError(f"CSV 寫入失敗：{self._error}") from self._error

    def _put(self, item: _RecordingFrame | None) -> None:
        while True:
            self._raise_if_failed()
            try:
                self._queue.put(item, timeout=0.1)
                return
            except queue.Full:
                continue

    def _writer_loop(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("w", encoding="utf-8", newline="") as stream:
                stream.write("# nanoDLA Studio raw sample session\n")
                stream.write(f"# samplerate_hz={self.samplerate_hz:g}\n")
                stream.write(f"# channels={','.join(self.channels)}\n")
                stream.write(
                    "# note=Each frame is a separate USB capture; "
                    "session_time_s preserves the gap between frames.\n"
                )
                stream.write(
                    "frame,session_time_s,sample_time_s,"
                    + ",".join(self.channels)
                    + "\n"
                )
                while True:
                    item = self._queue.get()
                    if item is None:
                        break
                    self._write_frame(stream, item)
                    stream.flush()
        except Exception as error:  # recorder 邊界保留原始錯誤。
            self._error = error

    def _write_frame(self, stream, frame: _RecordingFrame) -> None:
        sample_count = min(
            frame.states[channel].size for channel in self.channels
        )
        chunk_size = 50_000
        formats = ["%d", "%.9f", "%.9f"] + ["%d"] * len(self.channels)
        for start in range(0, sample_count, chunk_size):
            stop = min(sample_count, start + chunk_size)
            sample_indices = np.arange(start, stop, dtype=np.float64)
            sample_time_s = sample_indices / frame.samplerate_hz
            session_time_s = frame.session_offset_s + sample_time_s
            columns = [
                np.full(stop - start, frame.frame_index, dtype=np.float64),
                session_time_s,
                sample_time_s,
            ]
            columns.extend(
                frame.states[channel][start:stop] for channel in self.channels
            )
            matrix = np.column_stack(columns)
            np.savetxt(stream, matrix, delimiter=",", fmt=formats)

        self._frame_count += 1
        self._row_count += sample_count
