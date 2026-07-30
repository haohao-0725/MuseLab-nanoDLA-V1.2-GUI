"""高效率 digital waveform 自訂繪圖元件。"""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from .acquisition import CaptureFrame, DisplayTrace


class WaveformWidget(QWidget):
    """以 QPainter 顯示多 channel 階梯波形。"""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(720, 430)
        self.setMouseTracking(True)
        self._frame: CaptureFrame | None = None
        self._channels: list[str] = ["D0", "D1"]
        self._colors: dict[str, QColor] = {}
        self._empty_message = "READY FOR SIGNAL"

    def set_channels(self, channels: list[str], colors: dict[str, QColor]) -> None:
        self._channels = list(channels)
        self._colors = dict(colors)
        self.update()

    def set_frame(self, frame: CaptureFrame) -> None:
        self._frame = frame
        self.update()

    def clear_frame(self, message: str = "READY FOR SIGNAL") -> None:
        self._frame = None
        self._empty_message = message
        self.update()

    @staticmethod
    def _time_text(seconds: float) -> str:
        if seconds < 1e-6:
            return f"{seconds * 1e9:.0f} ns"
        if seconds < 1e-3:
            return f"{seconds * 1e6:.0f} µs"
        return f"{seconds * 1e3:g} ms"

    @staticmethod
    def _frequency_text(frequency_hz: float) -> str:
        if not math.isfinite(frequency_hz):
            return "—"
        if frequency_hz >= 1e6:
            return f"{frequency_hz / 1e6:.3g} MHz"
        if frequency_hz >= 1e3:
            return f"{frequency_hz / 1e3:.3g} kHz"
        return f"{frequency_hz:.3g} Hz"

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt API
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, False)
        painter.fillRect(self.rect(), QColor("#09100F"))

        left = 88.0
        right = 26.0
        top = 34.0
        bottom = 54.0
        plot = QRectF(
            left,
            top,
            max(1.0, self.width() - left - right),
            max(1.0, self.height() - top - bottom),
        )
        self._draw_grid(painter, plot)

        channels = self._channels
        if not channels:
            self._draw_empty(painter, plot, "SELECT AT LEAST ONE CHANNEL")
            return
        frame = self._frame
        if frame is None:
            self._draw_channel_lanes(painter, plot, channels)
            self._draw_empty(painter, plot, self._empty_message)
            self._draw_axis(painter, plot, 0.005)
            return

        self._draw_channel_lanes(painter, plot, channels)
        lane_height = plot.height() / max(1, len(channels))
        for index, channel in enumerate(channels):
            trace = frame.traces.get(channel)
            if trace is None:
                continue
            color = self._colors.get(channel, QColor("#4DE3A6"))
            lane_top = plot.top() + index * lane_height
            self._draw_trace(
                painter,
                plot,
                lane_top,
                lane_height,
                frame.duration_s,
                trace,
                color,
            )
            metrics = frame.metrics.get(channel)
            if metrics is not None:
                metric_height = min(32.0, max(24.0, lane_height - 8.0))
                metric_box = QRectF(
                    plot.right() - 214,
                    lane_top + 4,
                    204,
                    metric_height,
                )
                painter.fillRect(metric_box, QColor("#08100E"))
                painter.setPen(QColor("#DCE8E3"))
                painter.setFont(QFont("Bahnschrift SemiBold", 11))
                painter.drawText(
                    QRectF(
                        metric_box.left() + 8,
                        metric_box.top(),
                        metric_box.width() - 16,
                        metric_box.height(),
                    ),
                    Qt.AlignRight | Qt.AlignVCenter,
                    f"{self._frequency_text(metrics.frequency_hz)}"
                    f"    ·    {metrics.duty_percent:.1f}%",
                )
        self._draw_axis(painter, plot, frame.duration_s)

    def _draw_grid(self, painter: QPainter, plot: QRectF) -> None:
        painter.setPen(QPen(QColor("#17231F"), 1))
        for division in range(11):
            x = plot.left() + plot.width() * division / 10
            painter.drawLine(QPointF(x, plot.top()), QPointF(x, plot.bottom()))

    def _draw_channel_lanes(
        self, painter: QPainter, plot: QRectF, channels: list[str]
    ) -> None:
        lane_height = plot.height() / max(1, len(channels))
        for index, channel in enumerate(channels):
            lane_top = plot.top() + index * lane_height
            if index % 2 == 0:
                painter.fillRect(
                    QRectF(plot.left(), lane_top, plot.width(), lane_height),
                    QColor("#0C1513"),
                )
            painter.setPen(QPen(QColor("#1B2A26"), 1))
            painter.drawLine(
                QPointF(plot.left(), lane_top + lane_height),
                QPointF(plot.right(), lane_top + lane_height),
            )
            color = self._colors.get(channel, QColor("#4DE3A6"))
            painter.setPen(color)
            painter.setFont(QFont("Bahnschrift", 10, QFont.DemiBold))
            painter.drawText(
                QRectF(16, lane_top, 58, lane_height),
                Qt.AlignRight | Qt.AlignVCenter,
                channel,
            )

    def _draw_trace(
        self,
        painter: QPainter,
        plot: QRectF,
        lane_top: float,
        lane_height: float,
        duration_s: float,
        trace: DisplayTrace,
        color: QColor,
    ) -> None:
        high_y = lane_top + lane_height * 0.29
        low_y = lane_top + lane_height * 0.72
        if trace.dense:
            dense_color = QColor(color)
            dense_color.setAlpha(55)
            painter.fillRect(
                QRectF(
                    plot.left(),
                    high_y,
                    plot.width(),
                    max(2.0, low_y - high_y),
                ),
                dense_color,
            )
            painter.setPen(QPen(color, 1))
            painter.drawLine(
                QPointF(plot.left(), (high_y + low_y) / 2),
                QPointF(plot.right(), (high_y + low_y) / 2),
            )
            return

        path = QPainterPath()
        state = trace.initial_state
        current_y = high_y if state else low_y
        path.moveTo(plot.left(), current_y)
        for edge_time_s in trace.edge_times_s:
            x = plot.left() + plot.width() * min(1.0, edge_time_s / duration_s)
            path.lineTo(x, current_y)
            state = 1 - state
            current_y = high_y if state else low_y
            path.lineTo(x, current_y)
        path.lineTo(plot.right(), current_y)

        glow = QColor(color)
        glow.setAlpha(35)
        painter.setPen(QPen(glow, 5, Qt.SolidLine, Qt.SquareCap, Qt.MiterJoin))
        painter.drawPath(path)
        painter.setPen(QPen(color, 1.6, Qt.SolidLine, Qt.SquareCap, Qt.MiterJoin))
        painter.drawPath(path)

    def _draw_axis(
        self, painter: QPainter, plot: QRectF, duration_s: float
    ) -> None:
        painter.setPen(QColor("#71817C"))
        painter.setFont(QFont("Bahnschrift", 8))
        for division in range(11):
            x = plot.left() + plot.width() * division / 10
            text = self._time_text(duration_s * division / 10)
            box = QRectF(x - 40, plot.bottom() + 11, 80, 20)
            alignment = Qt.AlignHCenter
            if division == 0:
                alignment = Qt.AlignLeft
                box.moveLeft(x)
            elif division == 10:
                alignment = Qt.AlignRight
                box.moveRight(x)
            painter.drawText(box, alignment | Qt.AlignVCenter, text)

    def _draw_empty(self, painter: QPainter, plot: QRectF, message: str) -> None:
        painter.setPen(QColor("#4A5B56"))
        painter.setFont(QFont("Bahnschrift", 14, QFont.DemiBold))
        painter.drawText(plot, Qt.AlignCenter, message)
