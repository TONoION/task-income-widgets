import datetime
import importlib.util
import json
import math
import os
import sys
import tempfile
import time
import uuid

from PySide6.QtCore import Qt, QLockFile
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication, QMessageBox

APP_NAME = "DesktopWidgets"
DATA_DIR_ENV = "WIDGETS_DATA_DIR"


def resource_dir():
    if getattr(sys, "frozen", False):
        return getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def source_root():
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def data_dir():
    override = os.environ.get(DATA_DIR_ENV)
    if override:
        path = os.path.abspath(override)
    elif getattr(sys, "frozen", False):
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        path = os.path.join(base, "DesktopWidgets")
    else:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dev-data")
    try:
        os.makedirs(path, exist_ok=True)
    except OSError:
        path = os.path.join(
            os.environ.get("TEMP") or os.path.expanduser("~"), "DesktopWidgets"
        )
        os.makedirs(path, exist_ok=True)
    return path


def widget_paths():
    if getattr(sys, "frozen", False):
        base = os.path.join(resource_dir(), "widgets")
        return (
            os.path.join(base, "task_widget.py"),
            os.path.join(base, "income_widget.py"),
        )
    root = source_root()
    return (
        os.path.join(root, "task-widget", "widget.py"),
        os.path.join(root, "income-widget", "widget.py"),
    )


def _load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def load_and_configure_modules(directory=None):
    directory = directory or data_dir()
    task_path, income_path = widget_paths()
    task_mod = _load_module("desktop_widgets_task", task_path)
    income_mod = _load_module("desktop_widgets_income", income_path)
    shared = os.path.join(directory, "widget-shared.json")
    task_mod.BASE_DIR = directory
    task_mod.DATA_FILE = os.path.join(directory, "tasks.json")
    task_mod.STATE_FILE = os.path.join(directory, "tasks_state.json")
    task_mod.SHARED_FILE = shared
    income_mod.BASE_DIR = directory
    income_mod.DATA_FILE = os.path.join(directory, "income.json")
    income_mod.STATE_FILE = os.path.join(directory, "income_state.json")
    income_mod.SHARED_FILE = shared
    return task_mod, income_mod, directory


def arrange_fresh_windows(task_win, income_win, geo):
    margin = 24
    gap = 16
    tw, th = task_win.width(), task_win.height()
    iw, ih = income_win.width(), income_win.height()
    min_tw = task_win.minimumWidth()
    min_th = task_win.minimumHeight()
    min_iw = income_win.minimumWidth()
    min_ih = income_win.minimumHeight()
    if tw + gap + iw + margin * 2 > geo.width() or max(th, ih) + margin * 2 > geo.height():
        tw, th = min_tw, min_th
        iw, ih = min_iw, min_ih
    total_w = tw + gap + iw
    if total_w + margin * 2 <= geo.width() and max(th, ih) + margin * 2 <= geo.height():
        x0 = geo.left() + (geo.width() - total_w) // 2
        y0 = geo.top() + margin
        task_win.setGeometry(x0, y0, tw, th)
        income_win.setGeometry(x0 + tw + gap, y0, iw, ih)
        return
    total_h = th + gap + ih
    if max(tw, iw) + margin * 2 <= geo.width() and total_h + margin * 2 <= geo.height():
        x0 = geo.left() + (geo.width() - max(tw, iw)) // 2
        y0 = geo.top() + (geo.height() - total_h) // 2
        task_win.setGeometry(x0, y0, tw, th)
        income_win.setGeometry(x0, y0 + th + gap, iw, ih)
        return
    task_win.setGeometry(geo.left() + margin, geo.top() + margin, tw, th)
    ix = max(geo.left() + margin, geo.left() + geo.width() - margin - iw)
    iy = max(geo.top() + margin, geo.top() + geo.height() - margin - ih)
    income_win.setGeometry(ix, iy, iw, ih)


def _write_selftest_result(directory, result):
    try:
        os.makedirs(directory, exist_ok=True)
        with open(
            os.path.join(directory, "selftest.json"), "w", encoding="utf-8"
        ) as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
    except OSError:
        pass


def run_self_test(app, task_mod, income_mod, directory):
    result = {
        "ok": False,
        "checks": {},
        "frozen": bool(getattr(sys, "frozen", False)),
        "data_dir": directory,
    }
    try:
        task_win = task_mod.Widget()
        income_win = income_mod.Widget()
        task_win.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        income_win.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        task_win.show()
        income_win.show()
        app.processEvents()
        iso = task_mod.date.today().isoformat()
        task_win.store.add(iso, "Self test task")
        task_win.refresh()
        income_win.store.add(iso, "Self test income", 123.45, "RUB")
        income_win.refresh()
        app.processEvents()
        checks = {}
        checks["task_data_path"] = os.path.normcase(
            os.path.abspath(task_win.store.path)
        ) == os.path.normcase(os.path.join(directory, "tasks.json"))
        checks["income_data_path"] = os.path.normcase(
            os.path.abspath(income_win.store.path)
        ) == os.path.normcase(os.path.join(directory, "income.json"))
        checks["shared_paths"] = task_mod.SHARED_FILE == income_mod.SHARED_FILE
        checks["tasks_added"] = len(task_win.store.tasks_for(iso)) == 1
        checks["income_added"] = len(income_win.store.entries_for(iso)) == 1
        checks["task_ui"] = task_win.tasks_layout.count() > 0
        checks["income_ui"] = income_win.list_layout.count() > 0
        task_pm = task_win.grab()
        income_pm = income_win.grab()
        checks["task_render"] = (not task_pm.isNull()) and task_pm.width() > 0
        checks["income_render"] = (not income_pm.isNull()) and income_pm.width() > 0
        checks["controls"] = (
            task_win.dim_control is not None
            and income_win.dim_control is not None
        )
        task_win.dim_control.link_btn.click()
        app.processEvents()
        income_win._poll_shared()
        checks["link_sync_on"] = bool(
            income_win._linked and income_win.dim_control.link_btn.isChecked()
        )
        task_win.dim_control.link_btn.click()
        app.processEvents()
        income_win._poll_shared()
        checks["link_sync_off"] = not income_win._linked
        task_win.save_state()
        income_win.save_state()
        checks["state_written"] = os.path.exists(
            task_mod.STATE_FILE
        ) and os.path.exists(income_mod.STATE_FILE)
        result["checks"] = checks
        result["ok"] = all(checks.values())
        task_win.close()
        income_win.close()
    except Exception as exc:
        import traceback
        result["error"] = f"{exc}\n{traceback.format_exc()}"
    _write_selftest_result(directory, result)
    return 0 if result["ok"] else 1


def main():
    args = sys.argv[1:]
    self_test = "--self-test" in args
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setQuitOnLastWindowClosed(True)

    if self_test and not os.environ.get(DATA_DIR_ENV):
        os.environ[DATA_DIR_ENV] = tempfile.mkdtemp(prefix="widgets_selftest_")
    directory = data_dir()

    lock = None
    if not self_test:
        lock = QLockFile(os.path.join(directory, "app.lock"))
        lock.setStaleLockTime(0)
        if not lock.tryLock(100):
            QMessageBox.information(
                None,
                "Виджеты",
                "Приложение уже запущено.\nВиджеты находятся на рабочем столе.",
            )
            return 0

    try:
        task_mod, income_mod, directory = load_and_configure_modules(directory)
    except Exception as exc:
        if self_test:
            _write_selftest_result(directory, {"ok": False, "error": str(exc)})
        else:
            QMessageBox.critical(
                None,
                "Виджеты",
                f"Не удалось запустить приложение:\n{exc}",
            )
        return 1

    if self_test:
        return run_self_test(app, task_mod, income_mod, directory)

    task_fresh = not os.path.exists(task_mod.STATE_FILE)
    income_fresh = not os.path.exists(income_mod.STATE_FILE)
    task_win = task_mod.Widget()
    income_win = income_mod.Widget()
    task_win.setWindowTitle("Задачи")
    income_win.setWindowTitle("Доходы")
    if task_fresh and income_fresh:
        screen = app.primaryScreen()
        geo = screen.availableGeometry() if screen else None
        if geo is not None:
            arrange_fresh_windows(task_win, income_win, geo)
    app.aboutToQuit.connect(task_win.save_state)
    app.aboutToQuit.connect(income_win.save_state)
    task_win.show()
    income_win.show()
    code = app.exec()
    del lock
    return code


if __name__ == "__main__":
    sys.exit(main())
