"""Rollbalken, dessen Ziehgeschwindigkeit sich nach der Mausgeschwindigkeit richtet.

Ein normaler Rollbalken bildet die ganze Liste auf die Balkenhöhe ab: Bei 50.000 Dateien
und 800 Pixeln sind das rund 60 Zeilen pro Pixel, gezielt suchen geht dann nicht mehr.

Hier gilt beim Ziehen am Griff:
- langsam ziehen (unter FAST / 4 Pixel/s): eine Zeile pro Pixel, egal wie lang die Liste ist;
- schnell ziehen (ab FAST Pixel/s): so viele Zeilen pro Pixel, dass der Rest der Liste genau bis
  zum Ende der Bahn reicht – ganz unten (oben) ist also immer das Listenende (der Anfang) erreicht,
  auch wenn vorher langsam gezogen wurde;
- dazwischen ein gleitender Übergang.
Bei kurzen Listen (höchstens eine Zeile pro Pixel) verhält sich der Balken wie immer.
FAST = 0 schaltet das ab (Einstellung „drag_fast“).
"""
import math
import time

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QScrollBar, QStyle, QStyleOptionSlider

FAST = 800  # Pixel/s, ab der der Balken wieder normal (ganze Liste über die Bahn) zieht; 0 = aus
SMOOTH = 0.05  # s, Glättung der gemessenen Mausgeschwindigkeit


def set_fast(px_per_s: int):
    global FAST
    FAST = max(0, int(px_per_s))


def rows_per_pixel(speed: float, fine: float, catch_up: float, fast: float = None) -> float:
    """Zeilen (Werte) pro Pixel bei Mausgeschwindigkeit `speed` (Pixel/s). `fine`: eine Zeile;
    `catch_up`: was der Rest der Liste pro verbleibendem Pixel braucht."""
    fast = FAST if fast is None else fast
    if fast <= 0 or catch_up <= fine:
        return catch_up
    slow = fast / 4
    t = min(1.0, max(0.0, (speed - slow) / (fast - slow)))
    return fine + (catch_up - fine) * t


class DragScrollBar(QScrollBar):
    def __init__(self, orientation=Qt.Vertical, parent=None):
        super().__init__(orientation, parent)
        self._drag = None  # beim Ziehen: [Versatz im Griff, letzte Position, Zeit, Geschwindigkeit, Wert]

    def _opt(self):
        opt = QStyleOptionSlider()
        self.initStyleOption(opt)
        return opt

    def _pos(self, e) -> float:
        p = e.position()
        return p.y() if self.orientation() == Qt.Vertical else p.x()

    def _track(self):
        """(Anfang, Länge) der Strecke, die die Griff-Oberkante zurücklegen kann, in Pixeln."""
        opt, st = self._opt(), self.style()
        groove = st.subControlRect(QStyle.CC_ScrollBar, opt, QStyle.SC_ScrollBarGroove, self)
        handle = st.subControlRect(QStyle.CC_ScrollBar, opt, QStyle.SC_ScrollBarSlider, self)
        if self.orientation() == Qt.Vertical:
            return groove.top(), groove.height() - handle.height()
        return groove.left(), groove.width() - handle.width()

    def mousePressEvent(self, e):
        if FAST > 0 and e.button() == Qt.LeftButton and self.maximum() > self.minimum():
            opt = self._opt()
            hit = self.style().hitTestComplexControl(QStyle.CC_ScrollBar, opt, e.position().toPoint(), self)
            if hit == QStyle.SC_ScrollBarSlider:
                handle = self.style().subControlRect(QStyle.CC_ScrollBar, opt, QStyle.SC_ScrollBarSlider, self)
                start = handle.top() if self.orientation() == Qt.Vertical else handle.left()
                pos = self._pos(e)
                self._drag = [pos - start, pos, time.monotonic(), 0.0, float(self.value())]
                self.setSliderDown(True)
                e.accept()
                return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._drag is None:
            return super().mouseMoveEvent(e)
        self.drag_to(self._pos(e), time.monotonic())
        e.accept()

    def drag_to(self, pos: float, now: float):
        """Maus beim Ziehen auf `pos` (Pixel im Balken) zur Zeit `now` (s)."""
        offset, last, t0, speed, value = self._drag
        d = pos - last
        dt = max(now - t0, 1e-3)
        a = 1 - math.exp(-dt / SMOOTH)
        speed = a * abs(d) / dt + (1 - a) * speed
        lo, hi = self.minimum(), self.maximum()
        start, span = self._track()
        px = pos - offset - start  # wo die Griff-Oberkante unter der Maus wäre
        if d > 0:
            remaining = span - px
            value = hi if remaining <= 0 else min(hi, value + d * rows_per_pixel(
                speed, self.singleStep(), (hi - value) / (remaining + d)))
        elif d < 0:
            value = lo if px <= 0 else max(lo, value + d * rows_per_pixel(
                speed, self.singleStep(), (value - lo) / (px - d)))
        self._drag = [offset, pos, now, speed, value]
        if round(value) != self.value():
            self.setValue(round(value))
            self.sliderMoved.emit(self.value())

    def mouseReleaseEvent(self, e):
        if self._drag is None or e.button() != Qt.LeftButton:
            return super().mouseReleaseEvent(e)
        self._drag = None
        self.setSliderDown(False)
        e.accept()
