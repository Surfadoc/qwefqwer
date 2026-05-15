"""Floating, always-on-top microphone toolbar.

Sits in the upper-right of the primary monitor, frameless, click-through
disabled (so users can drag it). Mirrors the same mic on/off + last
transcript + level meter that Dragon Medical One's "DragonBar" provides.
"""

from __future__ import annotations

import logging
from typing import Callable

from PyQt6 import QtCore, QtGui, QtWidgets

log = logging.getLogger(__name__)


class FloatingToolbar(QtWidgets.QWidget):
    toggle_mic_requested = QtCore.pyqtSignal()
    settings_requested = QtCore.pyqtSignal()

    def __init__(self) -> None:
        super().__init__(None)
        self.setWindowFlags(
            QtCore.Qt.WindowType.FramelessWindowHint
            | QtCore.Qt.WindowType.Tool
            | QtCore.Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_TranslucentBackground)

        self._drag_offset: QtCore.QPoint | None = None
        self._level = 0.0
        self._listening = False
        self._status = "Idle"
        self._last_text = ""

        self.setFixedSize(320, 64)
        self._position_top_right()

        # Repaint regularly so the level meter animates.
        self._timer = QtCore.QTimer(self)
        self._timer.timeout.connect(self.update)  # type: ignore[attr-defined]
        self._timer.start(60)

    # ------------------------------------------------------------- public

    def set_listening(self, on: bool) -> None:
        self._listening = on
        self._status = "Listening" if on else "Idle"
        self.update()

    def set_level(self, level: float) -> None:
        self._level = max(0.0, min(1.0, level))

    def set_status(self, text: str) -> None:
        self._status = text
        self.update()

    def set_last_text(self, text: str) -> None:
        self._last_text = text[-60:]
        self.update()

    # ---------------------------------------------------------------- paint

    def paintEvent(self, _e: QtGui.QPaintEvent) -> None:  # noqa: N802
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)

        # Background pill.
        rect = self.rect().adjusted(2, 2, -2, -2)
        bg = QtGui.QColor(20, 22, 28, 230)
        p.setBrush(bg)
        p.setPen(QtGui.QPen(QtGui.QColor(255, 255, 255, 30), 1))
        p.drawRoundedRect(QtCore.QRectF(rect), 16, 16)

        # Mic dot.
        dot_color = QtGui.QColor(220, 60, 60) if self._listening else QtGui.QColor(120, 120, 120)
        p.setBrush(dot_color)
        p.setPen(QtCore.Qt.PenStyle.NoPen)
        p.drawEllipse(QtCore.QPoint(rect.left() + 24, rect.center().y()), 8, 8)

        # Level arc around the dot when listening.
        if self._listening and self._level > 0.02:
            pen = QtGui.QPen(QtGui.QColor(220, 60, 60, 180), 2)
            p.setPen(pen)
            p.setBrush(QtCore.Qt.BrushStyle.NoBrush)
            radius = 10 + int(self._level * 6)
            p.drawEllipse(QtCore.QPoint(rect.left() + 24, rect.center().y()), radius, radius)

        # Status text.
        p.setPen(QtGui.QColor(230, 230, 230))
        font = self.font()
        font.setPointSize(10)
        font.setBold(True)
        p.setFont(font)
        p.drawText(
            QtCore.QRect(rect.left() + 44, rect.top() + 8, rect.width() - 60, 22),
            int(QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter),
            self._status,
        )

        # Last text preview.
        if self._last_text:
            font.setPointSize(8)
            font.setBold(False)
            p.setFont(font)
            p.setPen(QtGui.QColor(170, 170, 180))
            p.drawText(
                QtCore.QRect(rect.left() + 44, rect.top() + 30, rect.width() - 60, 22),
                int(QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter),
                self._last_text,
            )

    # --------------------------------------------------------------- input

    def mousePressEvent(self, e: QtGui.QMouseEvent) -> None:  # noqa: N802
        if e.button() == QtCore.Qt.MouseButton.LeftButton:
            self._drag_offset = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e: QtGui.QMouseEvent) -> None:  # noqa: N802
        if self._drag_offset is not None and (e.buttons() & QtCore.Qt.MouseButton.LeftButton):
            self.move(e.globalPosition().toPoint() - self._drag_offset)

    def mouseReleaseEvent(self, e: QtGui.QMouseEvent) -> None:  # noqa: N802
        self._drag_offset = None

    def mouseDoubleClickEvent(self, _e: QtGui.QMouseEvent) -> None:  # noqa: N802
        self.toggle_mic_requested.emit()

    def contextMenuEvent(self, e: QtGui.QContextMenuEvent) -> None:  # noqa: N802
        menu = QtWidgets.QMenu(self)
        act_toggle = menu.addAction("Toggle dictation")
        act_settings = menu.addAction("Settings…")
        menu.addSeparator()
        act_close = menu.addAction("Hide toolbar")
        chosen = menu.exec(e.globalPos())
        if chosen == act_toggle:
            self.toggle_mic_requested.emit()
        elif chosen == act_settings:
            self.settings_requested.emit()
        elif chosen == act_close:
            self.hide()

    # ----------------------------------------------------------- placement

    def _position_top_right(self) -> None:
        screens = QtWidgets.QApplication.screens()
        if not screens:
            return
        geo = screens[0].availableGeometry()
        self.move(geo.right() - self.width() - 24, geo.top() + 24)
