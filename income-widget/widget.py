import json
import math
import os
import sys
import time
from datetime import date
from uuid import uuid4

from PySide6.QtCore import (
    Qt, Signal, QEvent, QRect, QRectF, QPointF, QTimer,
)
from PySide6.QtGui import (
    QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen,
)
from PySide6.QtWidgets import (
    QApplication, QWidget, QFrame, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QLineEdit, QScrollArea, QButtonGroup, QStackedWidget,
    QGraphicsDropShadowEffect, QMenu,
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_FILE = os.path.join(BASE_DIR, "income.json")
STATE_FILE = os.path.join(BASE_DIR, "state.json")
SHARED_FILE = os.path.join(os.path.dirname(BASE_DIR), "widget-shared.json")
DEFAULT_DIM = 17

WEEKDAY_LETTERS = ["П", "В", "С", "Ч", "П", "С", "В"]
MONTHS = [
    "Январь", "Февраль", "Март", "Апрель", "Май", "Июнь",
    "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь",
]
MONTHS_GEN = [
    "января", "февраля", "марта", "апреля", "мая", "июня",
    "июля", "августа", "сентября", "октября", "ноября", "декабря",
]
MONTHS_SHORT = [
    "Янв", "Фев", "Мар", "Апр", "Май", "Июн",
    "Июл", "Авг", "Сен", "Окт", "Ноя", "Дек",
]

ACCENT = "#3d7ff6"
USD_COLOR = "#35c48a"
RUB_TEXT = "#a8c7ff"
USD_TEXT = "#8fe3bd"
WHITE = "#ffffff"
SUNDAY = "#ff5a63"
DANGER = "#ff5a63"
DARK_TEXT = "#16181d"

DEFAULT_W = 940
DEFAULT_H = 670
MIN_W = 800
MIN_H = 500


def _days_in_month(year, month):
    if month == 12:
        return 31
    return (date(year, month + 1, 1) - date(year, month, 1)).days


def _amount(entry):
    try:
        value = float(entry.get("amount", 0))
    except (TypeError, ValueError):
        return 0.0
    if not math.isfinite(value):
        return 0.0
    return value


def parse_amount(text):
    s = text.strip().lower()
    for token in (" ", "\u00a0", "\u20bd", "$", "\u0440\u0443\u0431",
                  "rub", "usd", "\u0434\u043e\u043b\u043b"):
        s = s.replace(token, "")
    if not s or s in ("-", "+", ".", ","):
        return None
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    elif s.count(".") > 1:
        s = s.replace(".", "")
    try:
        value = float(s)
    except ValueError:
        return None
    if not math.isfinite(value):
        return None
    return round(value, 2)


def fmt_amount(value, currency="RUB"):
    value = float(value)
    if abs(value) < 0.005:
        value = 0.0
    sign = "-" if value < 0 else ""
    value = abs(value)
    if abs(value - round(value)) < 0.005:
        number = f"{int(round(value)):,}".replace(",", "\u00a0")
    else:
        number = f"{value:,.2f}".replace(",", "\u00a0").replace(".", ",")
    if currency == "USD":
        return f"{sign}${number}"
    return f"{sign}{number} \u20bd"


def amount_to_text(value):
    value = float(value)
    if abs(value - round(value)) < 0.005:
        return str(int(round(value)))
    s = f"{value:.2f}".rstrip("0").rstrip(".")
    return s.replace(".", ",")


def fmt_compact(value):
    value = abs(float(value))
    if value >= 1_000_000:
        s = f"{value / 1_000_000:.1f}".rstrip("0").rstrip(".")
        return f"{s.replace('.', ',')} \u043c\u043b\u043d"
    if value >= 1_000:
        s = f"{value / 1_000:.1f}".rstrip("0").rstrip(".")
        return f"{s.replace('.', ',')} \u0442\u044b\u0441."
    s = f"{value:.2f}".rstrip("0").rstrip(".")
    return s.replace(".", ",")


def _nice_max(value):
    if value <= 0:
        return 1.0
    exp = math.floor(math.log10(value))
    base = 10 ** exp
    for mult in (1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10):
        if value <= mult * base:
            return mult * base
    return 10 * base


def _make_font(size, weight=QFont.Weight.Normal):
    font = QFont("Segoe UI")
    font.setPixelSize(size)
    font.setWeight(weight)
    return font


def _add_shadow(widget):
    shadow = QGraphicsDropShadowEffect(widget)
    shadow.setBlurRadius(8)
    shadow.setOffset(0, 1)
    shadow.setColor(QColor(0, 0, 0, 150))
    widget.setGraphicsEffect(shadow)


def _set_invalid(edit, invalid):
    invalid = bool(invalid)
    if bool(edit.property("invalid")) == invalid:
        return
    edit.setProperty("invalid", invalid)
    edit.style().unpolish(edit)
    edit.style().polish(edit)


def _set_prop(widget, name, value):
    if widget.property(name) == value:
        return
    widget.setProperty(name, value)
    widget.style().unpolish(widget)
    widget.style().polish(widget)


def _sum_entries(entries):
    rub = 0.0
    usd = 0.0
    for e in entries:
        if e.get("currency") == "USD":
            usd += _amount(e)
        else:
            rub += _amount(e)
    return round(rub, 2), round(usd, 2)


def _load_shared(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _save_shared(path, data):
    payload = json.dumps(data)
    tmp = f"{path}.{os.getpid()}.tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(payload)
        for _ in range(4):
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                time.sleep(0.01)
        with open(path, "w", encoding="utf-8") as f:
            f.write(payload)
    except OSError:
        pass
    finally:
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except OSError:
            pass


def _quit_if_last_window():
    app = QApplication.instance()
    if app is None:
        return
    for window in app.topLevelWidgets():
        if window.isVisible() and not isinstance(window, QMenu):
            return
    app.quit()


class DimSlider(QWidget):
    valueChanged = Signal(int)

    def __init__(self, value=DEFAULT_DIM):
        super().__init__()
        self._value = max(0, min(100, int(value)))
        self._hover = False
        self._dragging = False
        self.setFixedSize(92, 18)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self.setToolTip("\u0417\u0430\u0442\u0435\u043c\u043d\u0435\u043d\u0438\u0435 \u0444\u043e\u043d\u0430")

    def value(self):
        return self._value

    def set_value(self, value):
        value = max(0, min(100, int(value)))
        if value != self._value:
            self._value = value
            self.update()

    def _set_from_x(self, x):
        x0 = 8.0
        x1 = self.width() - 8.0
        ratio = (x - x0) / (x1 - x0)
        value = int(round(max(0.0, min(1.0, ratio)) * 100))
        if value != self._value:
            self._value = value
            self.update()
            self.valueChanged.emit(value)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = True
            self._set_from_x(event.position().x())
            event.accept()

    def mouseMoveEvent(self, event):
        if self._dragging and event.buttons() & Qt.MouseButton.LeftButton:
            self._set_from_x(event.position().x())
            event.accept()

    def mouseReleaseEvent(self, event):
        self._dragging = False
        event.accept()

    def enterEvent(self, event):
        self._hover = True
        self.update()

    def leaveEvent(self, event):
        self._hover = False
        self.update()

    def wheelEvent(self, event):
        step = 5 if event.angleDelta().y() > 0 else -5
        value = max(0, min(100, self._value + step))
        if value != self._value:
            self._value = value
            self.update()
            self.valueChanged.emit(value)
        event.accept()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        x0 = 8.0
        x1 = self.width() - 8.0
        cy = self.height() / 2.0
        cx = x0 + (x1 - x0) * self._value / 100.0
        track_h = 3.0
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 56))
        p.drawRoundedRect(
            QRectF(x0, cy - track_h / 2.0, x1 - x0, track_h),
            track_h / 2.0, track_h / 2.0,
        )
        if cx > x0:
            p.setBrush(QColor(ACCENT))
            p.drawRoundedRect(
                QRectF(x0, cy - track_h / 2.0, cx - x0, track_h),
                track_h / 2.0, track_h / 2.0,
            )
        if self._hover or self._dragging:
            p.setBrush(QColor(61, 127, 246, 60))
            p.drawEllipse(QPointF(cx, cy), 8.0, 8.0)
        pen = QPen(QColor(0, 0, 0, 90))
        pen.setWidthF(1.0)
        p.setPen(pen)
        p.setBrush(QColor(WHITE))
        radius = 5.6 if (self._hover or self._dragging) else 5.2
        p.drawEllipse(QPointF(cx, cy), radius, radius)
        p.end()


class LinkButton(QPushButton):
    def __init__(self):
        super().__init__()
        self.setCheckable(True)
        self.setFixedSize(22, 22)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setToolTip(
            "\u0421\u0432\u044f\u0437\u0430\u0442\u044c \u0437\u0430\u0442\u0435\u043c\u043d\u0435\u043d\u0438\u0435 "
            "\u0441 \u0434\u0440\u0443\u0433\u0438\u043c \u0432\u0438\u0434\u0436\u0435\u0442\u043e\u043c"
        )
        self._hover = False
        self.toggled.connect(self.update)

    def enterEvent(self, event):
        self._hover = True
        self.update()

    def leaveEvent(self, event):
        self._hover = False
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        checked = self.isChecked()
        if checked:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(61, 127, 246, 55))
            p.drawEllipse(QRectF(1, 1, 20, 20))
        elif self._hover:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 30))
            p.drawEllipse(QRectF(1, 1, 20, 20))
        if checked:
            color = QColor("#7fb0ff" if self._hover else ACCENT)
        elif self._hover:
            color = QColor(255, 255, 255, 220)
        else:
            color = QColor(255, 255, 255, 125)
        pen = QPen(color)
        pen.setWidthF(1.8)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.save()
        p.translate(11, 11)
        p.rotate(-45)
        p.drawRoundedRect(QRectF(-9.0, -3.0, 11.0, 6.0), 3.0, 3.0)
        p.drawRoundedRect(QRectF(-2.0, -3.0, 11.0, 6.0), 3.0, 3.0)
        p.restore()
        p.end()


class DimControl(QWidget):
    valueChanged = Signal(int)
    linkToggled = Signal(bool)

    def __init__(self, value=DEFAULT_DIM, linked=False, parent=None):
        super().__init__(parent)
        self.setObjectName("dimControl")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        self.link_btn = LinkButton()
        self.link_btn.setChecked(bool(linked))
        self.slider = DimSlider(value)
        layout.addWidget(self.link_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(self.slider, 0, Qt.AlignmentFlag.AlignVCenter)
        self.link_btn.clicked.connect(self._on_link_clicked)
        self.slider.valueChanged.connect(self._on_slider_changed)
        self.adjustSize()

    def _on_link_clicked(self, *args):
        self.linkToggled.emit(self.link_btn.isChecked())

    def _on_slider_changed(self, value):
        self.valueChanged.emit(int(value))

    def set_value(self, value):
        self.slider.set_value(value)

    def set_linked(self, linked):
        self.link_btn.setChecked(bool(linked))


class MonthCalendar(QWidget):
    selectionChanged = Signal(object)

    def __init__(self, selected=None):
        super().__init__()
        self.selected = selected or date.today()
        self.view_year = self.selected.year
        self.view_month = self.selected.month
        self.hover = None
        self.hover_arrow = None
        self.marks = {}

        self.gutter = 16
        self.cell_w = 34
        self.cell_h = 34
        self.header_h = 30
        self.cols = 7
        self.rows = 6

        self.setMouseTracking(True)
        self.setFixedSize(
            self.gutter * 2 + self.cols * self.cell_w,
            self.header_h + self.rows * self.cell_h,
        )

    def set_marks(self, marks):
        self.marks = marks
        self.update()

    def _date_at_cell(self, row, col):
        first_wd = date(self.view_year, self.view_month, 1).weekday()
        day = row * 7 + col - first_wd + 1
        if 1 <= day <= _days_in_month(self.view_year, self.view_month):
            return date(self.view_year, self.view_month, day)
        return None

    def _hit(self, pos):
        x, y = pos.x(), pos.y()
        if y < self.header_h:
            if x < self.gutter:
                return "prev"
            if x > self.width() - self.gutter:
                return "next"
        col = (x - self.gutter) // self.cell_w
        row = (y - self.header_h) // self.cell_h
        if 0 <= col < self.cols and 0 <= row < self.rows:
            return self._date_at_cell(row, col)
        return None

    def _cell_rect(self, row, col):
        return QRect(
            self.gutter + col * self.cell_w,
            self.header_h + row * self.cell_h,
            self.cell_w,
            self.cell_h,
        )

    def select_date(self, d):
        self.selected = d
        self.view_year = d.year
        self.view_month = d.month
        self.selectionChanged.emit(d)
        self.update()

    def _shift_month(self, delta):
        m = self.view_month + delta
        y = self.view_year
        while m < 1:
            m += 12
            y -= 1
        while m > 12:
            m -= 12
            y += 1
        self.view_year, self.view_month = y, m
        day = min(self.selected.day, _days_in_month(y, m))
        self.selected = date(y, m, day)
        self.selectionChanged.emit(self.selected)
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            hit = self._hit(event.position().toPoint())
            if hit == "prev":
                self._shift_month(-1)
            elif hit == "next":
                self._shift_month(1)
            elif isinstance(hit, date):
                self.selected = hit
                self.selectionChanged.emit(hit)
                self.update()
            event.accept()

    def mouseMoveEvent(self, event):
        hit = self._hit(event.position().toPoint())
        if hit in ("prev", "next"):
            hover, arrow = None, hit
        elif isinstance(hit, date):
            hover, arrow = hit, None
        else:
            hover, arrow = None, None
        if (hover, arrow) != (self.hover, self.hover_arrow):
            self.hover = hover
            self.hover_arrow = arrow
            self.update()

    def leaveEvent(self, event):
        if self.hover is not None or self.hover_arrow is not None:
            self.hover = None
            self.hover_arrow = None
            self.update()

    def wheelEvent(self, event):
        if event.angleDelta().y() > 0:
            self._shift_month(-1)
        elif event.angleDelta().y() < 0:
            self._shift_month(1)
        event.accept()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        hdr_font = QFont("Segoe UI")
        hdr_font.setPixelSize(13)
        hdr_font.setWeight(QFont.Weight.DemiBold)
        p.setFont(hdr_font)
        for col, letter in enumerate(WEEKDAY_LETTERS):
            rect = QRect(
                self.gutter + col * self.cell_w, 0, self.cell_w, self.header_h
            )
            p.setPen(QColor(SUNDAY if col == 6 else WHITE))
            p.drawText(rect, Qt.AlignmentFlag.AlignCenter, letter)

        self._draw_arrow(p, left=True)
        self._draw_arrow(p, left=False)

        today = date.today()
        num_font = QFont("Segoe UI")
        num_font.setPixelSize(15)
        num_font.setWeight(QFont.Weight.DemiBold)
        p.setFont(num_font)

        for row in range(self.rows):
            for col in range(self.cols):
                d = self._date_at_cell(row, col)
                if d is None:
                    continue
                cell = self._cell_rect(row, col)
                center = cell.center()
                box = QRectF(center.x() - 16, center.y() - 16, 32, 32)

                if d == self.selected:
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(QColor(WHITE))
                    p.drawRoundedRect(box, 9, 9)
                    p.setPen(QColor(DARK_TEXT))
                else:
                    if d == self.hover:
                        p.setPen(Qt.PenStyle.NoPen)
                        p.setBrush(QColor(255, 255, 255, 28))
                        p.drawRoundedRect(box, 9, 9)
                    if col == 6:
                        p.setPen(QColor(SUNDAY))
                    elif d == today:
                        p.setPen(QColor(ACCENT))
                    else:
                        p.setPen(QColor(WHITE))
                p.drawText(cell, Qt.AlignmentFlag.AlignCenter, str(d.day))

                codes = self.marks.get(d)
                if codes:
                    colors = []
                    if "RUB" in codes:
                        colors.append(QColor(ACCENT))
                    if "USD" in codes:
                        colors.append(QColor(USD_COLOR))
                    if colors:
                        p.setPen(Qt.PenStyle.NoPen)
                        cy = center.y() + 12.0
                        if len(colors) == 1:
                            p.setBrush(colors[0])
                            p.drawEllipse(QPointF(center.x(), cy), 1.7, 1.7)
                        else:
                            p.setBrush(colors[0])
                            p.drawEllipse(
                                QPointF(center.x() - 2.4, cy), 1.7, 1.7
                            )
                            p.setBrush(colors[1])
                            p.drawEllipse(
                                QPointF(center.x() + 2.4, cy), 1.7, 1.7
                            )

        p.end()

    def _draw_arrow(self, p, left):
        active = self.hover_arrow == ("prev" if left else "next")
        pen = QPen(QColor(255, 255, 255, 150 if active else 70))
        pen.setWidthF(2.0)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        cy = self.header_h / 2
        if left:
            cx = self.gutter / 2
            pts = [(cx + 2.5, cy - 5), (cx - 2.5, cy), (cx + 2.5, cy + 5)]
        else:
            cx = self.width() - self.gutter / 2
            pts = [(cx - 2.5, cy - 5), (cx + 2.5, cy), (cx - 2.5, cy + 5)]
        p.drawPolyline([QPointF(x, y) for x, y in pts])


class CurrencyPills(QFrame):
    changed = Signal(str)

    def __init__(self, currency="RUB"):
        super().__init__()
        self.setObjectName("pills")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(3, 3, 3, 3)
        layout.setSpacing(2)
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self.buttons = {}
        for code, label in (("RUB", "\u20bd"), ("USD", "$")):
            btn = QPushButton(label)
            btn.setObjectName("pillBtn")
            btn.setCheckable(True)
            btn.setFixedSize(28, 24)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            btn.clicked.connect(
                lambda _checked=False, c=code: self.changed.emit(c)
            )
            self._group.addButton(btn)
            self.buttons[code] = btn
            layout.addWidget(btn)
        self.set_currency(currency)

    def currency(self):
        for code, btn in self.buttons.items():
            if btn.isChecked():
                return code
        return "RUB"

    def set_currency(self, code):
        if code not in self.buttons:
            code = "RUB"
        self.buttons[code].setChecked(True)


class BarChart(QWidget):
    def __init__(self, color, currency):
        super().__init__()
        self.color = QColor(color)
        self.currency = currency
        self.values = [0.0] * 12
        self.active = None
        self.hover = -1
        self.setMouseTracking(True)
        self.setFixedHeight(128)

    def set_data(self, values, active=None):
        self.values = list(values)[:12]
        while len(self.values) < 12:
            self.values.append(0.0)
        self.active = active
        self.update()

    def _plot(self):
        x0 = 50.0
        x1 = max(x0 + 1.0, self.width() - 8.0)
        y0 = 14.0
        y1 = self.height() - 24.0
        return x0, y0, x1, y1

    def mouseMoveEvent(self, event):
        if max(self.values) <= 0:
            if self.hover != -1:
                self.hover = -1
                self.update()
            return
        x0, y0, x1, y1 = self._plot()
        x = event.position().x()
        y = event.position().y()
        if x0 <= x <= x1 and 0 <= y <= self.height():
            slot = (x1 - x0) / 12.0
            idx = min(11, max(0, int((x - x0) / slot)))
        else:
            idx = -1
        if idx != self.hover:
            self.hover = idx
            self.update()

    def leaveEvent(self, event):
        if self.hover != -1:
            self.hover = -1
            self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        x0, y0, x1, y1 = self._plot()
        plot_w = x1 - x0
        plot_h = y1 - y0
        slot = plot_w / 12.0
        max_val = max(self.values)

        if self.active is not None and max_val > 0:
            ax = x0 + slot * self.active
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 12))
            p.drawRoundedRect(QRectF(ax + 1, y0, slot - 2, plot_h), 8, 8)

        top_max = _nice_max(max_val) if max_val > 0 else 1.0
        p.setFont(_make_font(10))
        for i in range(5):
            frac = i / 4.0
            gy = y1 - plot_h * frac
            p.setPen(QPen(QColor(255, 255, 255, 18), 1))
            p.drawLine(QPointF(x0, gy), QPointF(x1, gy))
            label = fmt_compact(top_max * frac)
            p.setPen(QColor(255, 255, 255, 110))
            p.drawText(
                QRectF(0, gy - 7, x0 - 8, 14),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                label,
            )

        if max_val > 0:
            bar_w = min(22.0, max(8.0, slot * 0.56))
            for i, value in enumerate(self.values):
                if value <= 0:
                    continue
                h = plot_h * (value / top_max)
                if h < 1.0:
                    continue
                bx = x0 + slot * i + (slot - bar_w) / 2.0
                by = y1 - h
                r = min(4.0, bar_w / 2.0, h)
                path = QPainterPath()
                path.moveTo(bx, y1)
                path.lineTo(bx, by + r)
                path.quadTo(bx, by, bx + r, by)
                path.lineTo(bx + bar_w - r, by)
                path.quadTo(bx + bar_w, by, bx + bar_w, by + r)
                path.lineTo(bx + bar_w, y1)
                path.closeSubpath()
                color = QColor(self.color)
                color.setAlpha(255 if i == self.hover else 205)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(color)
                p.drawPath(path)
        else:
            p.setPen(QColor(255, 255, 255, 110))
            p.setFont(_make_font(12))
            p.drawText(
                QRectF(x0, y0, plot_w, plot_h),
                Qt.AlignmentFlag.AlignCenter,
                "\u041d\u0435\u0442 \u0434\u043e\u0445\u043e\u0434\u043e\u0432 \u0437\u0430 \u0433\u043e\u0434",
            )

        p.setFont(_make_font(10))
        for i, name in enumerate(MONTHS_SHORT):
            cx = x0 + slot * (i + 0.5)
            if i == self.hover or i == self.active:
                p.setPen(QColor(WHITE))
            else:
                p.setPen(QColor(255, 255, 255, 120))
            p.drawText(
                QRectF(cx - slot / 2.0, y1 + 6, slot, 14),
                Qt.AlignmentFlag.AlignCenter,
                name,
            )

        if 0 <= self.hover < 12 and max_val > 0:
            value = self.values[self.hover]
            text = fmt_amount(value, self.currency)
            p.setFont(_make_font(11, QFont.Weight.DemiBold))
            fm = p.fontMetrics()
            tw = fm.horizontalAdvance(text) + 16
            th = 20.0
            bx = x0 + slot * (self.hover + 0.5) - tw / 2.0
            bx = max(2.0, min(bx, self.width() - tw - 2.0))
            if value > 0:
                h = plot_h * (value / top_max)
                by = y1 - h - th - 4.0
            else:
                by = y1 - th - 4.0
            by = max(2.0, by)
            p.setPen(QPen(QColor(255, 255, 255, 30), 1))
            p.setBrush(QColor(20, 24, 32, 235))
            p.drawRoundedRect(QRectF(bx, by, tw, th), 6, 6)
            p.setPen(QColor(WHITE))
            p.drawText(
                QRectF(bx, by, tw, th),
                Qt.AlignmentFlag.AlignCenter,
                text,
            )
        p.end()


class EntryRow(QFrame):
    def __init__(self, entry, on_delete, on_update):
        super().__init__()
        self.entry = entry
        self.on_delete = on_delete
        self.on_update = on_update
        self.setObjectName("entryRow")

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.view = QWidget()
        self.view.setObjectName("entryView")
        v = QHBoxLayout(self.view)
        v.setContentsMargins(8, 6, 6, 6)
        v.setSpacing(8)

        self.source_label = QLabel(str(entry.get("source", "")))
        self.source_label.setWordWrap(True)
        sp = self.source_label.sizePolicy()
        sp.setHorizontalPolicy(sp.Policy.Expanding)
        sp.setVerticalPolicy(sp.Policy.Preferred)
        self.source_label.setSizePolicy(sp)
        self.source_label.setFont(_make_font(14))
        self.source_label.setStyleSheet(f"color: {WHITE};")
        _add_shadow(self.source_label)
        v.addWidget(self.source_label, 1)

        currency = "USD" if entry.get("currency") == "USD" else "RUB"
        self.amount_label = QLabel(fmt_amount(_amount(entry), currency))
        self.amount_label.setFont(_make_font(14, QFont.Weight.DemiBold))
        self.amount_label.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        self.amount_label.setStyleSheet(
            f"color: {USD_TEXT if currency == 'USD' else RUB_TEXT};"
        )
        _add_shadow(self.amount_label)
        v.addWidget(self.amount_label)

        self.edit_btn = QPushButton("\u270e")
        self.edit_btn.setObjectName("editBtn")
        self.edit_btn.setFixedSize(22, 22)
        self.edit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.edit_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.edit_btn.clicked.connect(self._start_edit)
        v.addWidget(self.edit_btn)

        self.delete_btn = QPushButton("\u2715")
        self.delete_btn.setObjectName("deleteBtn")
        self.delete_btn.setFixedSize(22, 22)
        self.delete_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.delete_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.delete_btn.clicked.connect(
            lambda: self.on_delete(self.entry["id"])
        )
        v.addWidget(self.delete_btn)
        outer.addWidget(self.view)

        self.edit_panel = QWidget()
        self.edit_panel.setObjectName("entryEdit")
        ev = QVBoxLayout(self.edit_panel)
        ev.setContentsMargins(8, 6, 6, 8)
        ev.setSpacing(6)

        self.source_edit = QLineEdit()
        self.source_edit.setObjectName("input")
        self.source_edit.setPlaceholderText("\u0418\u0441\u0442\u043e\u0447\u043d\u0438\u043a \u0434\u043e\u0445\u043e\u0434\u0430...")
        self.source_edit.returnPressed.connect(self._save_edit)
        self.source_edit.textChanged.connect(
            lambda _t: _set_invalid(self.source_edit, False)
        )
        self.source_edit.installEventFilter(self)
        ev.addWidget(self.source_edit)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.amount_edit = QLineEdit()
        self.amount_edit.setObjectName("input")
        self.amount_edit.setPlaceholderText("\u0421\u0443\u043c\u043c\u0430")
        self.amount_edit.setFixedWidth(110)
        self.amount_edit.returnPressed.connect(self._save_edit)
        self.amount_edit.textChanged.connect(
            lambda _t: _set_invalid(self.amount_edit, False)
        )
        self.amount_edit.installEventFilter(self)
        row.addWidget(self.amount_edit)

        self.pills = CurrencyPills(currency)
        row.addWidget(self.pills, 0, Qt.AlignmentFlag.AlignVCenter)
        row.addStretch(1)

        self.save_btn = QPushButton("\u2713")
        self.save_btn.setObjectName("saveBtn")
        self.save_btn.setFixedSize(26, 26)
        self.save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.save_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.save_btn.clicked.connect(self._save_edit)
        row.addWidget(self.save_btn, 0, Qt.AlignmentFlag.AlignVCenter)

        self.cancel_btn = QPushButton("\u2715")
        self.cancel_btn.setObjectName("editBtn")
        self.cancel_btn.setFixedSize(26, 26)
        self.cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cancel_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.cancel_btn.clicked.connect(self._cancel_edit)
        row.addWidget(self.cancel_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        ev.addLayout(row)
        outer.addWidget(self.edit_panel)
        self.edit_panel.hide()

    def _start_edit(self):
        self.source_edit.setText(str(self.entry.get("source", "")))
        self.amount_edit.setText(amount_to_text(_amount(self.entry)))
        self.pills.set_currency(
            "USD" if self.entry.get("currency") == "USD" else "RUB"
        )
        _set_invalid(self.source_edit, False)
        _set_invalid(self.amount_edit, False)
        self.view.hide()
        self.edit_panel.show()
        self.source_edit.setFocus()
        self.source_edit.selectAll()

    def _cancel_edit(self):
        self.edit_panel.hide()
        self.view.show()
        _set_invalid(self.source_edit, False)
        _set_invalid(self.amount_edit, False)

    def _save_edit(self):
        source = self.source_edit.text().strip()
        amount = parse_amount(self.amount_edit.text())
        ok = True
        if not source:
            _set_invalid(self.source_edit, True)
            ok = False
        if amount is None:
            _set_invalid(self.amount_edit, True)
            ok = False
        if not ok:
            return
        self.on_update(
            self.entry["id"], source, amount, self.pills.currency()
        )

    def eventFilter(self, obj, event):
        if (
            hasattr(self, "amount_edit")
            and obj in (self.source_edit, self.amount_edit)
            and event.type() == QEvent.Type.KeyPress
            and event.key() == Qt.Key.Key_Escape
        ):
            self._cancel_edit()
            return True
        return super().eventFilter(obj, event)


class Widget(QWidget):
    RESIZE_MARGIN = 10

    def __init__(self):
        super().__init__()
        self.store = DataStore(DATA_FILE)
        self._drag_offset = None
        self._resizing = None
        self._start_geo = None
        self._start_global = None
        self.dim_percent = DEFAULT_DIM
        self._linked = False
        self._shared_seen = None
        self.dim_control = None

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnBottomHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setMouseTracking(True)
        self.setMinimumSize(MIN_W, MIN_H)
        self.resize(DEFAULT_W, DEFAULT_H)

        self.selected_date = date.today()
        self.stats_year = date.today().year

        self._build_ui()
        self._apply_qss()
        self._restore_state()
        self._load_initial_shared()
        self._build_dim_control()
        self._set_page(0)
        self.refresh()
        self._start_shared_timer()

    def _build_ui(self):
        root = QHBoxLayout(self)
        root.setContentsMargins(28, 28, 28, 28)
        root.setSpacing(22)

        left = QVBoxLayout()
        left.setSpacing(12)
        self.calendar = MonthCalendar(date.today())
        self.calendar.selectionChanged.connect(self._on_date_selected)
        left.addWidget(self.calendar)
        left.addWidget(self._build_month_card())
        left.addStretch(1)
        root.addLayout(left, 0)

        right = QVBoxLayout()
        right.setSpacing(12)
        right.addLayout(self._build_segmented())
        self.stack = QStackedWidget()
        self.stack.setObjectName("stack")
        self.page_records = self._build_records_page()
        self.page_stats = self._build_stats_page()
        self.stack.addWidget(self.page_records)
        self.stack.addWidget(self.page_stats)
        right.addWidget(self.stack, 1)
        root.addLayout(right, 1)

    def _build_segmented(self):
        row = QHBoxLayout()
        row.setSpacing(0)
        wrap = QFrame()
        wrap.setObjectName("segWrap")
        wl = QHBoxLayout(wrap)
        wl.setContentsMargins(3, 3, 3, 3)
        wl.setSpacing(2)
        self._seg_group = QButtonGroup(self)
        self._seg_group.setExclusive(True)
        self.seg_buttons = []
        for index, title in enumerate(
            ("\u0417\u0430\u043f\u0438\u0441\u0438", "\u0421\u0442\u0430\u0442\u0438\u0441\u0442\u0438\u043a\u0430")
        ):
            btn = QPushButton(title)
            btn.setObjectName("segBtn")
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            btn.clicked.connect(
                lambda _checked=False, i=index: self._set_page(i)
            )
            self._seg_group.addButton(btn)
            wl.addWidget(btn)
            self.seg_buttons.append(btn)
        self.seg_buttons[0].setChecked(True)
        row.addWidget(wrap)
        row.addStretch(1)

        self.year_box = QWidget()
        self.year_box.setObjectName("yearBox")
        yl = QHBoxLayout(self.year_box)
        yl.setContentsMargins(0, 0, 0, 0)
        yl.setSpacing(4)
        self.prev_year_btn = QPushButton("\u2039")
        self.prev_year_btn.setObjectName("navBtn")
        self.prev_year_btn.setFixedSize(28, 28)
        self.prev_year_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.prev_year_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.prev_year_btn.clicked.connect(lambda: self._shift_year(-1))
        yl.addWidget(self.prev_year_btn)
        self.year_label = QLabel(str(self.stats_year))
        self.year_label.setFont(_make_font(16, QFont.Weight.DemiBold))
        self.year_label.setStyleSheet(f"color: {WHITE};")
        self.year_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.year_label.setFixedWidth(56)
        yl.addWidget(self.year_label)
        self.next_year_btn = QPushButton("\u203a")
        self.next_year_btn.setObjectName("navBtn")
        self.next_year_btn.setFixedSize(28, 28)
        self.next_year_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.next_year_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.next_year_btn.clicked.connect(lambda: self._shift_year(1))
        yl.addWidget(self.next_year_btn)
        row.addWidget(self.year_box)
        self.year_box.hide()
        return row

    def _build_month_card(self):
        card = QFrame()
        card.setObjectName("monthCard")
        v = QVBoxLayout(card)
        v.setContentsMargins(14, 12, 14, 12)
        v.setSpacing(7)

        self.month_title = QLabel("")
        self.month_title.setFont(_make_font(13, QFont.Weight.DemiBold))
        self.month_title.setStyleSheet("color: rgba(255, 255, 255, 170);")
        v.addWidget(self.month_title)

        self.month_rub = self._summary_row(
            v, "\u0420\u0443\u0431\u043b\u0438", ACCENT
        )
        self.month_usd = self._summary_row(
            v, "\u0414\u043e\u043b\u043b\u0430\u0440\u044b", USD_COLOR
        )
        return card

    def _summary_row(self, parent_layout, caption, dot_color):
        row = QHBoxLayout()
        row.setSpacing(8)
        dot = QLabel()
        dot.setFixedSize(8, 8)
        dot.setStyleSheet(
            f"background-color: {dot_color}; border-radius: 4px; border: none;"
        )
        row.addWidget(dot, 0, Qt.AlignmentFlag.AlignVCenter)
        label = QLabel(caption)
        label.setFont(_make_font(12))
        label.setStyleSheet("color: rgba(255, 255, 255, 150);")
        row.addWidget(label)
        row.addStretch(1)
        value = QLabel("0")
        value.setFont(_make_font(14, QFont.Weight.DemiBold))
        value.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        row.addWidget(value)
        parent_layout.addLayout(row)
        return value

    def _build_records_page(self):
        page = QWidget()
        page.setObjectName("pageRecords")
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(10)

        head = QHBoxLayout()
        head.setSpacing(8)
        self.date_label = QLabel("")
        self.date_label.setFont(_make_font(16, QFont.Weight.DemiBold))
        self.date_label.setStyleSheet(f"color: {WHITE};")
        _add_shadow(self.date_label)
        head.addWidget(self.date_label)
        head.addStretch(1)
        self.day_total = QLabel("")
        self.day_total.setFont(_make_font(12))
        self.day_total.setStyleSheet("color: rgba(255, 255, 255, 160);")
        self.day_total.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        head.addWidget(self.day_total)
        v.addLayout(head)

        add_row = QHBoxLayout()
        add_row.setSpacing(8)
        self.source_input = QLineEdit()
        self.source_input.setObjectName("input")
        self.source_input.setPlaceholderText(
            "\u0418\u0441\u0442\u043e\u0447\u043d\u0438\u043a \u0434\u043e\u0445\u043e\u0434\u0430..."
        )
        self.source_input.returnPressed.connect(self._on_add_return)
        self.source_input.textChanged.connect(
            lambda _t: _set_invalid(self.source_input, False)
        )
        add_row.addWidget(self.source_input, 1)

        self.amount_input = QLineEdit()
        self.amount_input.setObjectName("input")
        self.amount_input.setPlaceholderText("\u0421\u0443\u043c\u043c\u0430")
        self.amount_input.setFixedWidth(104)
        self.amount_input.returnPressed.connect(self._submit_add)
        self.amount_input.textChanged.connect(
            lambda _t: _set_invalid(self.amount_input, False)
        )
        add_row.addWidget(self.amount_input)

        self.add_pills = CurrencyPills("RUB")
        add_row.addWidget(self.add_pills, 0, Qt.AlignmentFlag.AlignVCenter)

        self.add_btn = QPushButton("+")
        self.add_btn.setObjectName("addBtn")
        self.add_btn.setFixedSize(34, 34)
        self.add_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.add_btn.clicked.connect(self._submit_add)
        add_row.addWidget(self.add_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        v.addLayout(add_row)

        self.scroll = QScrollArea()
        self.scroll.setObjectName("scroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.list_container = QWidget()
        self.list_container.setObjectName("listContainer")
        self.list_layout = QVBoxLayout(self.list_container)
        self.list_layout.setContentsMargins(0, 0, 0, 0)
        self.list_layout.setSpacing(4)
        self.scroll.setWidget(self.list_container)
        v.addWidget(self.scroll, 1)
        return page

    def _build_stats_page(self):
        page = QWidget()
        page.setObjectName("pageStats")
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)

        scroll = QScrollArea()
        scroll.setObjectName("scroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        content = QWidget()
        content.setObjectName("statsContent")
        cv = QVBoxLayout(content)
        cv.setContentsMargins(0, 0, 6, 0)
        cv.setSpacing(12)

        rub_card, self.rub_total, self.rub_chart = self._make_chart_card(
            "\u0414\u043e\u0445\u043e\u0434 \u0432 \u0440\u0443\u0431\u043b\u044f\u0445",
            ACCENT, "RUB",
        )
        cv.addWidget(rub_card)
        usd_card, self.usd_total, self.usd_chart = self._make_chart_card(
            "\u0414\u043e\u0445\u043e\u0434 \u0432 \u0434\u043e\u043b\u043b\u0430\u0440\u0430\u0445",
            USD_COLOR, "USD",
        )
        cv.addWidget(usd_card)

        head = QHBoxLayout()
        head.setContentsMargins(6, 2, 6, 0)
        head.setSpacing(8)
        title = QLabel("\u041f\u043e \u043c\u0435\u0441\u044f\u0446\u0430\u043c")
        title.setFont(_make_font(13, QFont.Weight.DemiBold))
        title.setStyleSheet("color: rgba(255, 255, 255, 170);")
        head.addWidget(title, 1)
        cv.addLayout(head)

        months_box = QWidget()
        months_box.setObjectName("monthsBox")
        mh = QHBoxLayout(months_box)
        mh.setContentsMargins(0, 0, 0, 0)
        mh.setSpacing(10)
        self.month_rows = [None] * 12
        for block in range(2):
            col = QVBoxLayout()
            col.setContentsMargins(0, 0, 0, 0)
            col.setSpacing(2)
            for local in range(6):
                m = block * 6 + local
                row = QFrame()
                row.setObjectName("monthRow")
                h = QHBoxLayout(row)
                h.setContentsMargins(6, 4, 6, 4)
                h.setSpacing(6)
                name = QLabel(MONTHS[m])
                name.setFont(_make_font(12))
                rub_lbl = QLabel("\u2014")
                rub_lbl.setFont(_make_font(12, QFont.Weight.DemiBold))
                rub_lbl.setAlignment(
                    Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                )
                usd_lbl = QLabel("\u2014")
                usd_lbl.setFont(_make_font(12, QFont.Weight.DemiBold))
                usd_lbl.setAlignment(
                    Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                )
                h.addWidget(name, 1)
                h.addWidget(rub_lbl)
                h.addWidget(usd_lbl)
                col.addWidget(row)
                self.month_rows[m] = (row, name, rub_lbl, usd_lbl)
            mh.addLayout(col, 1)
        cv.addWidget(months_box)
        cv.addStretch(1)

        scroll.setWidget(content)
        v.addWidget(scroll, 1)
        return page

    def _make_chart_card(self, title, color, currency):
        card = QFrame()
        card.setObjectName("chartCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 10, 14, 8)
        layout.setSpacing(4)
        head = QHBoxLayout()
        head.setSpacing(8)
        label = QLabel(title)
        label.setFont(_make_font(14, QFont.Weight.DemiBold))
        label.setStyleSheet(f"color: {WHITE};")
        head.addWidget(label)
        head.addStretch(1)
        total = QLabel(fmt_amount(0, currency))
        total.setFont(_make_font(14, QFont.Weight.DemiBold))
        total.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        head.addWidget(total)
        layout.addLayout(head)
        chart = BarChart(color, currency)
        layout.addWidget(chart)
        return card, total, chart

    def _apply_qss(self):
        self.setStyleSheet(f"""
            QWidget {{ font-family: "Segoe UI"; }}
            QLineEdit#input {{
                background: rgba(255, 255, 255, 24);
                border: 1px solid rgba(255, 255, 255, 30);
                border-radius: 10px;
                padding: 8px 10px;
                color: {WHITE};
                font-size: 13px;
                selection-background-color: {ACCENT};
            }}
            QLineEdit#input:focus {{ border: 1px solid {ACCENT}; }}
            QLineEdit#input[invalid="true"] {{ border: 1px solid {DANGER}; }}
            QFrame#monthCard, QFrame#chartCard {{
                background: rgba(255, 255, 255, 10);
                border: 1px solid rgba(255, 255, 255, 14);
                border-radius: 14px;
            }}
            QFrame#monthRow {{
                background: transparent;
                border: none;
                border-radius: 8px;
            }}
            QFrame#monthRow[active="true"] {{
                background: rgba(61, 127, 246, 36);
            }}
            QFrame#entryRow {{
                background: transparent;
                border-radius: 10px;
            }}
            QFrame#entryRow:hover {{ background: rgba(255, 255, 255, 16); }}
            QWidget#entryView, QWidget#entryEdit {{ background: transparent; }}
            QFrame#pills {{
                background: rgba(255, 255, 255, 18);
                border: 1px solid rgba(255, 255, 255, 20);
                border-radius: 10px;
            }}
            QPushButton#pillBtn {{
                background: transparent;
                border: none;
                border-radius: 7px;
                color: rgba(255, 255, 255, 150);
                font-size: 13px;
                font-weight: 600;
            }}
            QPushButton#pillBtn:hover {{
                color: {WHITE};
                background: rgba(255, 255, 255, 24);
            }}
            QPushButton#pillBtn:checked {{
                background: {ACCENT};
                color: {WHITE};
            }}
            QPushButton#deleteBtn {{
                color: rgba(255, 255, 255, 110);
                background: transparent;
                border: none;
                border-radius: 11px;
                font-size: 12px;
            }}
            QPushButton#deleteBtn:hover {{
                color: {WHITE};
                background: rgba(255, 80, 80, 130);
            }}
            QPushButton#editBtn {{
                color: rgba(255, 255, 255, 110);
                background: transparent;
                border: none;
                border-radius: 11px;
                font-size: 12px;
            }}
            QPushButton#editBtn:hover {{
                color: {WHITE};
                background: rgba(255, 255, 255, 40);
            }}
            QPushButton#saveBtn {{
                color: {WHITE};
                background: rgba(61, 127, 246, 220);
                border: none;
                border-radius: 11px;
                font-size: 12px;
                font-weight: 600;
            }}
            QPushButton#saveBtn:hover {{ background: {ACCENT}; }}
            QPushButton#addBtn {{
                color: {WHITE};
                background: {ACCENT};
                border: none;
                border-radius: 17px;
                font-size: 20px;
                font-weight: 600;
                padding-bottom: 2px;
            }}
            QPushButton#addBtn:hover {{ background: #5b95f8; }}
            QPushButton#addBtn:pressed {{ background: #2f6ee0; }}
            QPushButton#navBtn {{
                color: rgba(255, 255, 255, 140);
                background: transparent;
                border: none;
                border-radius: 14px;
                font-size: 18px;
                padding-bottom: 2px;
            }}
            QPushButton#navBtn:hover {{
                color: {WHITE};
                background: rgba(255, 255, 255, 40);
            }}
            QFrame#segWrap {{
                background: rgba(255, 255, 255, 14);
                border: 1px solid rgba(255, 255, 255, 14);
                border-radius: 11px;
            }}
            QPushButton#segBtn {{
                background: transparent;
                border: none;
                border-radius: 8px;
                color: rgba(255, 255, 255, 150);
                font-size: 13px;
                padding: 5px 18px;
            }}
            QPushButton#segBtn:hover {{ color: {WHITE}; }}
            QPushButton#segBtn:checked {{
                background: {ACCENT};
                color: {WHITE};
                font-weight: 600;
            }}
            QLabel#empty {{
                color: rgba(255, 255, 255, 140);
                font-size: 15px;
            }}
            QScrollArea#scroll {{ background: transparent; border: none; }}
            QScrollArea#scroll > QWidget {{ background: transparent; }}
            QWidget#listContainer, QWidget#statsContent, QWidget#monthsBox,
            QStackedWidget#stack, QWidget#pageRecords, QWidget#pageStats {{
                background: transparent;
            }}
            QScrollBar:vertical {{
                background: transparent;
                width: 6px;
                margin: 0;
            }}
            QScrollBar::handle:vertical {{
                background: rgba(255, 255, 255, 70);
                border-radius: 3px;
                min-height: 20px;
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
                height: 0;
            }}
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
                background: transparent;
            }}
            QMenu {{
                background: #1c212c;
                color: {WHITE};
                border: 1px solid rgba(255, 255, 255, 24);
                padding: 4px;
            }}
            QMenu::item {{ padding: 6px 18px; border-radius: 6px; }}
            QMenu::item:selected {{ background: {ACCENT}; }}
            QToolTip {{
                background-color: #1c212c;
                color: {WHITE};
                border: 1px solid rgba(255, 255, 255, 30);
                padding: 4px 6px;
            }}
        """)

    def _set_page(self, index):
        index = max(0, min(1, index))
        self.stack.setCurrentIndex(index)
        self.seg_buttons[index].setChecked(True)
        self.year_box.setVisible(index == 1)

    def _on_date_selected(self, d):
        self.selected_date = d
        self.stats_year = d.year
        self.refresh()

    def _shift_year(self, delta):
        self.stats_year += delta
        self._refresh_stats()

    def refresh(self):
        self._update_marks()
        self._refresh_month_card()
        self._refresh_day()
        self._refresh_stats()

    def _update_marks(self):
        marks = {}
        for e in self.store.entries:
            try:
                d = date.fromisoformat(str(e.get("date", "")))
            except ValueError:
                continue
            currency = "USD" if e.get("currency") == "USD" else "RUB"
            marks.setdefault(d, set()).add(currency)
        self.calendar.set_marks(marks)

    def _refresh_month_card(self):
        d = self.selected_date
        rub, usd = self.store.month_totals(d.year, d.month)
        self.month_title.setText(f"{MONTHS[d.month - 1]} {d.year}")
        self.month_rub.setText(fmt_amount(rub, "RUB"))
        self.month_rub.setStyleSheet(
            f"color: {RUB_TEXT if abs(rub) >= 0.005 else 'rgba(255,255,255,90)'};"
        )
        self.month_usd.setText(fmt_amount(usd, "USD"))
        self.month_usd.setStyleSheet(
            f"color: {USD_TEXT if abs(usd) >= 0.005 else 'rgba(255,255,255,90)'};"
        )

    def _refresh_day(self):
        d = self.selected_date
        if d == date.today():
            self.date_label.setText(
                f"\u0421\u0435\u0433\u043e\u0434\u043d\u044f, {d.day} {MONTHS_GEN[d.month - 1]}"
            )
        else:
            self.date_label.setText(
                f"{d.day} {MONTHS_GEN[d.month - 1]} {d.year}"
            )
        entries = self.store.entries_for(d.isoformat())
        rub, usd = _sum_entries(entries)
        parts = []
        if abs(rub) >= 0.005:
            parts.append(fmt_amount(rub, "RUB"))
        if abs(usd) >= 0.005:
            parts.append(fmt_amount(usd, "USD"))
        self.day_total.setText("  \u00b7  ".join(parts))

        while self.list_layout.count():
            item = self.list_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

        if not entries:
            self.list_layout.addStretch(1)
            empty = QLabel(
                "\u0412 \u044d\u0442\u043e\u0442 \u0434\u0435\u043d\u044c \u0437\u0430\u043f\u0438\u0441\u0435\u0439 \u043d\u0435\u0442"
            )
            empty.setObjectName("empty")
            empty.setAlignment(
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
            )
            self.list_layout.addWidget(empty)
            self.list_layout.addStretch(1)
            return

        for entry in entries:
            self.list_layout.addWidget(
                EntryRow(entry, self.delete_entry, self.update_entry)
            )
        self.list_layout.addStretch(1)

    def _refresh_stats(self):
        y = self.stats_year
        self.year_label.setText(str(y))
        rub_vals, usd_vals = self.store.yearly_totals(y)
        rub_total = round(sum(rub_vals), 2)
        usd_total = round(sum(usd_vals), 2)
        self.rub_total.setText(fmt_amount(rub_total, "RUB"))
        self.rub_total.setStyleSheet(
            f"color: {RUB_TEXT if abs(rub_total) >= 0.005 else 'rgba(255,255,255,90)'};"
        )
        self.usd_total.setText(fmt_amount(usd_total, "USD"))
        self.usd_total.setStyleSheet(
            f"color: {USD_TEXT if abs(usd_total) >= 0.005 else 'rgba(255,255,255,90)'};"
        )
        same_year = self.selected_date.year == y
        active_month = self.selected_date.month - 1 if same_year else None
        self.rub_chart.set_data(rub_vals, active_month)
        self.usd_chart.set_data(usd_vals, active_month)
        fm = QFontMetrics(self.month_rows[0][3].font())
        usd_widths = [fm.horizontalAdvance("\u2014")]
        for uv in usd_vals:
            if abs(uv) >= 0.005:
                usd_widths.append(
                    fm.horizontalAdvance(fmt_amount(uv, "USD"))
                )
        usd_width = max(usd_widths) + 2
        for i, (row, name, rub_lbl, usd_lbl) in enumerate(self.month_rows):
            rv, uv = rub_vals[i], usd_vals[i]
            has_r = abs(rv) >= 0.005
            has_u = abs(uv) >= 0.005
            is_active = active_month == i
            _set_prop(row, "active", is_active)
            name.setStyleSheet(
                f"color: {WHITE if (has_r or has_u or is_active) else 'rgba(255,255,255,120)'};"
            )
            rub_lbl.setText(fmt_amount(rv, "RUB") if has_r else "\u2014")
            rub_lbl.setStyleSheet(
                f"color: {RUB_TEXT if has_r else 'rgba(255,255,255,70)'};"
            )
            usd_lbl.setText(fmt_amount(uv, "USD") if has_u else "\u2014")
            usd_lbl.setStyleSheet(
                f"color: {USD_TEXT if has_u else 'rgba(255,255,255,70)'};"
            )
            usd_lbl.setFixedWidth(usd_width)

    def _on_add_return(self):
        if not self.amount_input.text().strip():
            self.amount_input.setFocus()
        else:
            self._submit_add()

    def _submit_add(self):
        source = self.source_input.text().strip()
        amount = parse_amount(self.amount_input.text())
        ok = True
        if not source:
            _set_invalid(self.source_input, True)
            ok = False
        if amount is None:
            _set_invalid(self.amount_input, True)
            ok = False
        if not ok:
            return
        self.store.add(
            self.selected_date.isoformat(), source, amount,
            self.add_pills.currency(),
        )
        self.source_input.clear()
        self.amount_input.clear()
        self.refresh()
        self.source_input.setFocus()

    def update_entry(self, entry_id, source, amount, currency):
        self.store.update(entry_id, source, amount, currency)
        self.refresh()

    def delete_entry(self, entry_id):
        self.store.delete(entry_id)
        self.refresh()

    def contextMenuEvent(self, event):
        menu = QMenu(self)
        menu.addAction("\u0421\u0435\u0433\u043e\u0434\u043d\u044f", self._go_today)
        menu.addAction(
            "\u0417\u0430\u043f\u0438\u0441\u0438", lambda: self._set_page(0)
        )
        menu.addAction(
            "\u0421\u0442\u0430\u0442\u0438\u0441\u0442\u0438\u043a\u0430",
            lambda: self._set_page(1),
        )
        menu.addSeparator()
        menu.addAction("\u0417\u0430\u043a\u0440\u044b\u0442\u044c", self._close_widget)
        menu.exec(event.globalPos())

    def _close_widget(self):
        self.close()

    def closeEvent(self, event):
        self.save_state()
        super().closeEvent(event)
        QTimer.singleShot(0, _quit_if_last_window)

    def _go_today(self):
        self.calendar.select_date(date.today())

    def _restore_state(self):
        state = {}
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                state = json.load(f)
        except (OSError, json.JSONDecodeError, ValueError):
            state = {}
        if not isinstance(state, dict):
            state = {}
        try:
            self.dim_percent = max(
                0, min(100, int(state.get("dim", DEFAULT_DIM)))
            )
        except (TypeError, ValueError):
            self.dim_percent = DEFAULT_DIM
        screen = QApplication.primaryScreen()
        geo = screen.availableGeometry() if screen else None
        keys = ("x", "y", "w", "h")
        if geo is not None and all(k in state for k in keys):
            try:
                w = max(self.minimumWidth(), int(state["w"]))
                h = max(self.minimumHeight(), int(state["h"]))
                w = min(w, geo.width())
                h = min(h, geo.height())
                x = max(geo.left(), min(int(state["x"]), geo.right() - w + 1))
                y = max(geo.top(), min(int(state["y"]), geo.bottom() - h + 1))
                self.setGeometry(x, y, w, h)
                return
            except (TypeError, ValueError):
                pass
        if geo is not None:
            self.resize(
                min(DEFAULT_W, geo.width()), min(DEFAULT_H, geo.height())
            )
            self.move(geo.left() + 40, geo.top() + 40)
        else:
            self.resize(DEFAULT_W, DEFAULT_H)

    def save_state(self):
        try:
            data = {
                "x": self.x(),
                "y": self.y(),
                "w": self.width(),
                "h": self.height(),
                "dim": int(self.dim_percent),
            }
            with open(STATE_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f)
        except OSError:
            pass

    def _load_initial_shared(self):
        data = _load_shared(SHARED_FILE)
        if not data:
            return
        linked = bool(data.get("linked", False))
        try:
            opacity = int(data.get("opacity", self.dim_percent))
        except (TypeError, ValueError):
            opacity = self.dim_percent
        opacity = max(0, min(100, opacity))
        self._shared_seen = (linked, opacity)
        self._linked = linked
        if linked:
            self.dim_percent = opacity

    def _build_dim_control(self):
        self.dim_control = DimControl(self.dim_percent, self._linked, self)
        self.dim_control.valueChanged.connect(self._on_dim_changed)
        self.dim_control.linkToggled.connect(self._on_link_toggled)
        self.dim_control.show()
        self._position_dim_control()

    def _start_shared_timer(self):
        self._shared_timer = QTimer(self)
        self._shared_timer.setInterval(200)
        self._shared_timer.timeout.connect(self._poll_shared)
        self._shared_timer.start()

    def _position_dim_control(self):
        if getattr(self, "dim_control", None) is None:
            return
        control = self.dim_control
        control.adjustSize()
        control.move(26, self.height() - 12 - control.height())
        control.raise_()

    def _on_dim_changed(self, value):
        value = max(0, min(100, int(value)))
        self.dim_percent = value
        self.update()
        if self._linked:
            self._write_shared(True, value)
        self.save_state()

    def _on_link_toggled(self, checked):
        self._linked = bool(checked)
        self._write_shared(self._linked, self.dim_percent)
        self.update()

    def _write_shared(self, linked, opacity):
        linked = bool(linked)
        opacity = max(0, min(100, int(opacity)))
        _save_shared(SHARED_FILE, {"linked": linked, "opacity": opacity})
        self._shared_seen = (linked, opacity)

    def _poll_shared(self):
        data = _load_shared(SHARED_FILE)
        if not data:
            return
        linked = bool(data.get("linked", False))
        try:
            opacity = int(data.get("opacity", self.dim_percent))
        except (TypeError, ValueError):
            opacity = self.dim_percent
        opacity = max(0, min(100, opacity))
        snapshot = (linked, opacity)
        if snapshot == self._shared_seen:
            return
        self._shared_seen = snapshot
        if linked != self._linked:
            self._linked = linked
            if self.dim_control is not None:
                self.dim_control.set_linked(linked)
        if linked and opacity != self.dim_percent:
            self.dim_percent = opacity
            if self.dim_control is not None:
                self.dim_control.set_value(opacity)
            self.update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._position_dim_control()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        alpha = min(255, int(round(self.dim_percent * 255 / 100)))
        border_alpha = min(40, int(round(self.dim_percent * 20 / 17)))
        p.setPen(QPen(QColor(255, 255, 255, border_alpha), 1))
        p.setBrush(QColor(12, 14, 18, alpha))
        p.drawRoundedRect(rect, 26, 26)
        p.end()

    def _edge_flags(self, pos):
        m = self.RESIZE_MARGIN
        x, y = pos.x(), pos.y()
        w, h = self.width(), self.height()
        return (x <= m, y <= m, x >= w - m, y >= h - m)

    def _update_cursor(self, pos):
        left, top, right, bottom = self._edge_flags(pos)
        if (left and top) or (right and bottom):
            self.setCursor(Qt.CursorShape.SizeFDiagCursor)
        elif (right and top) or (left and bottom):
            self.setCursor(Qt.CursorShape.SizeBDiagCursor)
        elif left or right:
            self.setCursor(Qt.CursorShape.SizeHorCursor)
        elif top or bottom:
            self.setCursor(Qt.CursorShape.SizeVerCursor)
        else:
            self.unsetCursor()

    def _resize_move(self, event):
        delta = event.globalPosition().toPoint() - self._start_global
        g = QRect(self._start_geo)
        left, top, right, bottom = self._resizing
        minw = self.minimumWidth()
        minh = self.minimumHeight()
        if left:
            g.setLeft(min(g.left() + delta.x(), g.right() - minw + 1))
        if right:
            g.setRight(max(g.right() + delta.x(), g.left() + minw - 1))
        if top:
            g.setTop(min(g.top() + delta.y(), g.bottom() - minh + 1))
        if bottom:
            g.setBottom(max(g.bottom() + delta.y(), g.top() + minh - 1))
        self.setGeometry(g)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            flags = self._edge_flags(event.position().toPoint())
            if any(flags):
                self._resizing = flags
                self._start_geo = self.geometry()
                self._start_global = event.globalPosition().toPoint()
                self._drag_offset = None
            else:
                self._resizing = None
                self._drag_offset = (
                    event.globalPosition().toPoint()
                    - self.frameGeometry().topLeft()
                )
            event.accept()

    def mouseMoveEvent(self, event):
        if self._resizing is not None:
            if event.buttons() & Qt.MouseButton.LeftButton:
                self._resize_move(event)
            event.accept()
            return
        if (
            self._drag_offset is not None
            and event.buttons() & Qt.MouseButton.LeftButton
        ):
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
            return
        self._update_cursor(event.position().toPoint())

    def mouseReleaseEvent(self, event):
        self._drag_offset = None
        self._resizing = None
        self.save_state()
        flags = self._edge_flags(event.position().toPoint())
        if any(flags):
            self._update_cursor(event.position().toPoint())
        else:
            self.unsetCursor()
        event.accept()

    def leaveEvent(self, event):
        self.unsetCursor()
        super().leaveEvent(event)


class DataStore:
    def __init__(self, path):
        self.path = path
        self.entries = self._load()

    def _load(self):
        if os.path.exists(self.path):
            try:
                with open(self.path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                items = data.get("entries", [])
            except (json.JSONDecodeError, OSError, AttributeError):
                return []
        else:
            return []
        result = []
        for item in items:
            if not isinstance(item, dict):
                continue
            if not item.get("id"):
                item["id"] = str(uuid4())
            result.append(item)
        return result

    def save(self):
        try:
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(
                    {"entries": self.entries}, f,
                    ensure_ascii=False, indent=2,
                )
        except OSError:
            pass

    def entries_for(self, iso_date):
        return [
            e for e in self.entries if str(e.get("date", "")) == iso_date
        ]

    def month_totals(self, year, month):
        prefix = f"{year:04d}-{month:02d}"
        rub = 0.0
        usd = 0.0
        for e in self.entries:
            if str(e.get("date", "")).startswith(prefix):
                if e.get("currency") == "USD":
                    usd += _amount(e)
                else:
                    rub += _amount(e)
        return round(rub, 2), round(usd, 2)

    def yearly_totals(self, year):
        rub = [0.0] * 12
        usd = [0.0] * 12
        prefix = f"{year:04d}-"
        for e in self.entries:
            iso = str(e.get("date", ""))
            if not iso.startswith(prefix) or len(iso) < 7:
                continue
            try:
                month = int(iso[5:7])
            except ValueError:
                continue
            if not 1 <= month <= 12:
                continue
            if e.get("currency") == "USD":
                usd[month - 1] += _amount(e)
            else:
                rub[month - 1] += _amount(e)
        return [round(v, 2) for v in rub], [round(v, 2) for v in usd]

    def add(self, iso_date, source, amount, currency="RUB"):
        entry = {
            "id": str(uuid4()),
            "date": iso_date,
            "source": source,
            "amount": round(float(amount), 2),
            "currency": "USD" if currency == "USD" else "RUB",
        }
        self.entries.append(entry)
        self.save()
        return entry

    def update(self, entry_id, source, amount, currency="RUB"):
        for e in self.entries:
            if str(e.get("id")) == str(entry_id):
                e["source"] = source
                e["amount"] = round(float(amount), 2)
                e["currency"] = "USD" if currency == "USD" else "RUB"
                self.save()
                return e
        return None

    def delete(self, entry_id):
        before = len(self.entries)
        self.entries = [
            e for e in self.entries if str(e.get("id")) != str(entry_id)
        ]
        if len(self.entries) != before:
            self.save()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("IncomeWidget")

    widget = Widget()
    app.aboutToQuit.connect(widget.save_state)
    widget.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
