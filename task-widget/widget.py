import json
import os
import sys
import time
from datetime import date
from uuid import uuid4

from PySide6.QtCore import (
    Qt, Signal, QEvent, QRect, QRectF, QPointF, QTimer,
)
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QLineEdit, QScrollArea, QCheckBox,
    QFrame, QGraphicsDropShadowEffect, QMenu,
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_FILE = os.path.join(BASE_DIR, "tasks.json")
STATE_FILE = os.path.join(BASE_DIR, "state.json")
SHARED_FILE = os.path.join(os.path.dirname(BASE_DIR), "widget-shared.json")
DEFAULT_DIM = 17

WEEKDAY_LETTERS = ["П", "В", "С", "Ч", "П", "С", "В"]

ACCENT = "#3d7ff6"
WHITE = "#ffffff"
SUNDAY = "#ff5a63"
DARK_TEXT = "#16181d"


def _days_in_month(year, month):
    if month == 12:
        return 31
    return (date(year, month + 1, 1) - date(year, month, 1)).days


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

    # ------------------------------------------------------------- helpers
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

    # --------------------------------------------------------------- events
    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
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

    # ---------------------------------------------------------------- paint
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


class CircleCheck(QCheckBox):
    def __init__(self):
        super().__init__()
        self.setFixedSize(22, 22)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self._hover = False

    def enterEvent(self, event):
        self._hover = True
        self.update()

    def leaveEvent(self, event):
        self._hover = False
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(2.5, 2.5, self.width() - 5, self.height() - 5)
        if self.isChecked():
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(ACCENT))
            p.drawEllipse(r)
            pen = QPen(QColor(WHITE))
            pen.setWidthF(1.9)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            p.setPen(pen)
            w, h = self.width(), self.height()
            p.drawPolyline([
                QPointF(w * 0.29, h * 0.53),
                QPointF(w * 0.44, h * 0.68),
                QPointF(w * 0.73, h * 0.35),
            ])
        else:
            pen = QPen(QColor(255, 255, 255, 210 if self._hover else 150))
            pen.setWidthF(1.7)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(r)
        p.end()


class TaskRow(QFrame):
    def __init__(self, task, on_toggle, on_delete, on_add_sub=None,
                 on_favorite=None, is_sub=False):
        super().__init__()
        self.task = task
        self.on_toggle = on_toggle
        self.on_delete = on_delete
        self.on_favorite = on_favorite
        self.is_sub = is_sub
        self.setObjectName("taskRow")

        layout = QHBoxLayout(self)
        if is_sub:
            layout.setContentsMargins(34, 5, 6, 5)
        else:
            layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(10)

        self.check = CircleCheck()
        self.check.setChecked(task.get("done", False))
        self.check.toggled.connect(lambda _c: self.on_toggle(self.task["id"]))
        layout.addWidget(self.check)

        self.label = QLabel(task["title"])
        self.label.setWordWrap(True)
        sp = self.label.sizePolicy()
        sp.setHorizontalPolicy(sp.Policy.Expanding)
        sp.setVerticalPolicy(sp.Policy.Preferred)
        self.label.setSizePolicy(sp)

        shadow = QGraphicsDropShadowEffect(self.label)
        shadow.setBlurRadius(8)
        shadow.setOffset(0, 1)
        shadow.setColor(QColor(0, 0, 0, 150))
        self.label.setGraphicsEffect(shadow)
        layout.addWidget(self.label, 1)

        if on_favorite is not None and not is_sub:
            fav = bool(task.get("favorite", False))
            self.star_btn = QPushButton("\u2605" if fav else "\u2606")
            self.star_btn.setObjectName("starBtn")
            self.star_btn.setProperty("fav", fav)
            self.star_btn.setFixedSize(22, 22)
            self.star_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self.star_btn.clicked.connect(
                lambda: self.on_favorite(self.task["id"])
            )
            layout.addWidget(self.star_btn)

        if on_add_sub is not None and not is_sub:
            self.sub_add_btn = QPushButton("+")
            self.sub_add_btn.setObjectName("subAddBtn")
            self.sub_add_btn.setFixedSize(22, 22)
            self.sub_add_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self.sub_add_btn.clicked.connect(on_add_sub)
            layout.addWidget(self.sub_add_btn)

        self.delete_btn = QPushButton("\u2715")
        self.delete_btn.setObjectName("deleteBtn")
        self.delete_btn.setFixedSize(22, 22)
        self.delete_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.delete_btn.clicked.connect(lambda: self.on_delete(self.task["id"]))
        layout.addWidget(self.delete_btn)

        self.apply_style()

    def apply_style(self):
        font = QFont("Segoe UI")
        font.setPixelSize(13 if self.is_sub else 14)
        if self.task.get("done", False):
            font.setStrikeOut(True)
            self.label.setStyleSheet("color: rgba(255,255,255,120);")
        else:
            self.label.setStyleSheet(f"color: {WHITE};")
        self.label.setFont(font)


class SubtaskInput(QWidget):
    def __init__(self, on_submit):
        super().__init__()
        self.on_submit = on_submit
        layout = QHBoxLayout(self)
        layout.setContentsMargins(34, 2, 6, 2)
        self.edit = QLineEdit()
        self.edit.setObjectName("input")
        self.edit.setPlaceholderText("Подзадача...")
        self.edit.returnPressed.connect(self._submit)
        self.edit.installEventFilter(self)
        layout.addWidget(self.edit)

    def _submit(self):
        title = self.edit.text().strip()
        if title:
            self.on_submit(title)

    def eventFilter(self, obj, event):
        if (
            obj is self.edit
            and event.type() == QEvent.Type.KeyPress
            and event.key() == Qt.Key.Key_Escape
        ):
            self.hide()
            return True
        return super().eventFilter(obj, event)


class TaskBlock(QWidget):
    def __init__(self, task, subtasks, on_toggle, on_delete, on_add_sub,
                 on_request_input, on_favorite):
        super().__init__()
        self.task = task
        self._on_add_sub = on_add_sub
        self._on_request_input = on_request_input
        self.sub_input = None

        self.vbox = QVBoxLayout(self)
        self.vbox.setContentsMargins(0, 0, 0, 0)
        self.vbox.setSpacing(2)

        main = TaskRow(
            task, on_toggle, on_delete,
            on_add_sub=lambda: self._on_request_input(self),
            on_favorite=on_favorite,
        )
        self.vbox.addWidget(main)
        for sub in subtasks:
            self.vbox.addWidget(TaskRow(sub, on_toggle, on_delete, is_sub=True))

    def open_input(self):
        if self.sub_input is None:
            self.sub_input = SubtaskInput(
                lambda title: self._on_add_sub(self.task["id"], title)
            )
            self.vbox.addWidget(self.sub_input)
        else:
            self.sub_input.show()
        self.sub_input.edit.setFocus()

    def close_input(self):
        if self.sub_input is not None:
            self.sub_input.hide()


class Widget(QWidget):
    RESIZE_MARGIN = 10

    def __init__(self):
        super().__init__()
        self.store = DataStore(DATA_FILE)
        self._drag_offset = None
        self._resizing = None
        self._start_geo = None
        self._start_global = None
        self._active_sub_block = None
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
        self.setMinimumSize(480, 310)
        self.resize(600, 320)

        self._build_ui()
        self._apply_qss()
        self._restore_state()
        self._load_initial_shared()
        self._build_dim_control()

        self.selected_date = self.calendar.selected
        self.refresh()
        self._start_shared_timer()

    # ------------------------------------------------------------------ UI
    def _build_ui(self):
        root = QHBoxLayout(self)
        root.setContentsMargins(28, 28, 28, 28)
        root.setSpacing(22)

        self.calendar = MonthCalendar(date.today())
        self.calendar.selectionChanged.connect(self._on_date_selected)
        root.addWidget(
            self.calendar,
            alignment=Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft,
        )

        right = QVBoxLayout()
        right.setSpacing(8)

        self.input_row = QWidget()
        self.input_row.setObjectName("inputRow")
        ir = QHBoxLayout(self.input_row)
        ir.setContentsMargins(0, 0, 0, 0)
        self.input = QLineEdit()
        self.input.setObjectName("input")
        self.input.setPlaceholderText("Новая задача...")
        self.input.returnPressed.connect(self._submit_input)
        ir.addWidget(self.input)
        right.addWidget(self.input_row)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.scroll.setObjectName("scroll")

        self.tasks_container = QWidget()
        self.tasks_container.setObjectName("tasksContainer")
        self.tasks_layout = QVBoxLayout(self.tasks_container)
        self.tasks_layout.setContentsMargins(0, 0, 0, 0)
        self.tasks_layout.setSpacing(4)
        self.scroll.setWidget(self.tasks_container)
        right.addWidget(self.scroll, 1)

        root.addLayout(right, 1)

    def _apply_qss(self):
        self.setStyleSheet(f"""
            QLineEdit#input {{
                background: rgba(255, 255, 255, 24);
                border: 1px solid rgba(255, 255, 255, 30);
                border-radius: 10px;
                padding: 8px 10px;
                color: {WHITE};
                font-size: 13px;
            }}
            QLineEdit#input:focus {{ border: 1px solid {ACCENT}; }}
            QWidget#inputRow {{ background: transparent; }}
            QFrame#taskRow {{
                background: transparent;
                border-radius: 10px;
            }}
            QFrame#taskRow:hover {{ background: rgba(255, 255, 255, 16); }}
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
            QPushButton#subAddBtn {{
                color: rgba(255, 255, 255, 110);
                background: transparent;
                border: none;
                border-radius: 11px;
                font-size: 15px;
                padding-bottom: 2px;
            }}
            QPushButton#subAddBtn:hover {{
                color: {WHITE};
                background: rgba(255, 255, 255, 40);
            }}
            QPushButton#starBtn {{
                color: rgba(255, 255, 255, 110);
                background: transparent;
                border: none;
                border-radius: 11px;
                font-size: 15px;
            }}
            QPushButton#starBtn:hover {{
                color: {WHITE};
                background: rgba(255, 255, 255, 40);
            }}
            QPushButton#starBtn[fav="true"] {{
                color: #ffcc4d;
            }}
            QPushButton#starBtn[fav="true"]:hover {{
                color: #ffe08a;
                background: rgba(255, 255, 255, 40);
            }}
            QLabel#empty {{
                color: rgba(255, 255, 255, 140);
                font-size: 15px;
            }}
            QScrollArea#scroll {{ background: transparent; }}
            QWidget#tasksContainer {{ background: transparent; }}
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

    # ------------------------------------------------------------ helpers
    def _on_date_selected(self, d):
        self.selected_date = d
        self.refresh()

    def refresh(self):
        d = self.selected_date
        iso = d.isoformat()
        self._active_sub_block = None

        while self.tasks_layout.count():
            item = self.tasks_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        tasks = self.store.tasks_for(iso)
        if not tasks:
            self.tasks_layout.addStretch(1)
            empty = QLabel(
                "Сегодня нет событий" if d == date.today() else "Нет событий"
            )
            empty.setObjectName("empty")
            empty.setAlignment(
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
            )
            self.tasks_layout.addWidget(empty)
            self.tasks_layout.addStretch(1)
            return

        parents = [t for t in tasks if not t.get("parent")]
        parent_ids = {t["id"] for t in parents}
        children = {}
        for t in tasks:
            p = t.get("parent")
            if p and p in parent_ids:
                children.setdefault(p, []).append(t)
            elif not p:
                continue
            else:
                parents.append(t)
                parent_ids.add(t["id"])

        parents.sort(
            key=lambda t: (
                not t.get("favorite", False),
                t.get("done", False),
                t["title"].lower(),
            )
        )
        for task in parents:
            subs = children.get(task["id"], [])
            self.tasks_layout.addWidget(
                TaskBlock(
                    task, subs, self.toggle_task, self.delete_task,
                    self.add_subtask, self._request_sub_input,
                    self.toggle_favorite,
                )
            )
        self.tasks_layout.addStretch(1)

    def _request_sub_input(self, block):
        if self._active_sub_block is not None and self._active_sub_block is not block:
            self._active_sub_block.close_input()
        self._active_sub_block = block
        block.open_input()

    def _submit_input(self):
        title = self.input.text().strip()
        if title:
            self.store.add(self.selected_date.isoformat(), title)
            self.input.clear()
            self.refresh()

    def add_subtask(self, parent_id, title):
        self.store.add(
            self.selected_date.isoformat(), title, parent=parent_id
        )
        self.refresh()

    def toggle_task(self, task_id):
        self.store.toggle(task_id)
        self.refresh()

    def delete_task(self, task_id):
        self.store.delete(task_id)
        self.refresh()

    def toggle_favorite(self, task_id):
        self.store.toggle_favorite(task_id)
        self.refresh()

    # ---------------------------------------------------------- context menu
    def contextMenuEvent(self, event):
        menu = QMenu(self)
        menu.addAction("Сегодня", self._go_today)
        menu.addSeparator()
        menu.addAction("Закрыть", self._close_widget)
        menu.exec(event.globalPos())

    def _close_widget(self):
        self.close()

    def closeEvent(self, event):
        self.save_state()
        super().closeEvent(event)
        QTimer.singleShot(0, _quit_if_last_window)

    def _go_today(self):
        self.calendar.select_date(date.today())

    # -------------------------------------------------------------- state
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
        self.resize(600, 320)
        if geo is not None:
            self.move(geo.left() + 40, geo.top() + 40)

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

    # --------------------------------------------------------------- drag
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
        self.tasks = self._load()

    def _load(self):
        if os.path.exists(self.path):
            try:
                with open(self.path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                return data.get("tasks", [])
            except (json.JSONDecodeError, OSError):
                return []
        return []

    def save(self):
        try:
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump({"tasks": self.tasks}, f, ensure_ascii=False, indent=2)
        except OSError:
            pass

    def tasks_for(self, iso_date):
        return [t for t in self.tasks if t.get("date") == iso_date]

    def _children(self, task_id):
        return [t for t in self.tasks if t.get("parent") == task_id]

    def _sync_parent(self, parent_id):
        if not parent_id:
            return
        parent = next(
            (t for t in self.tasks if t["id"] == parent_id), None
        )
        children = self._children(parent_id)
        if parent is not None and children:
            parent["done"] = all(c.get("done", False) for c in children)

    def add(self, iso_date, title, parent=None):
        task = {
            "id": str(uuid4()),
            "date": iso_date,
            "title": title,
            "done": False,
        }
        if parent:
            task["parent"] = parent
        self.tasks.append(task)
        if parent:
            self._sync_parent(parent)
        self.save()
        return task

    def toggle_favorite(self, task_id):
        for t in self.tasks:
            if t["id"] == task_id:
                t["favorite"] = not t.get("favorite", False)
                self.save()
                return t["favorite"]
        return False

    def toggle(self, task_id):
        task = next((t for t in self.tasks if t["id"] == task_id), None)
        if task is None:
            return False
        new_state = not task.get("done", False)
        task["done"] = new_state
        children = self._children(task_id)
        if children:
            for c in children:
                c["done"] = new_state
        else:
            self._sync_parent(task.get("parent"))
        self.save()
        return new_state

    def delete(self, task_id):
        task = next((t for t in self.tasks if t["id"] == task_id), None)
        parent_id = task.get("parent") if task else None
        self.tasks = [
            t for t in self.tasks
            if t["id"] != task_id and t.get("parent") != task_id
        ]
        if parent_id:
            self._sync_parent(parent_id)
        self.save()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("TaskWidget")

    widget = Widget()
    app.aboutToQuit.connect(widget.save_state)
    widget.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
