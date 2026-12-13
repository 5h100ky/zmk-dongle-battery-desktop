import os
from types import SimpleNamespace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEventLoop, QSettings, QTimer
from PySide6.QtWidgets import QApplication

from zmk_dongle_battery import app


@pytest.fixture(scope="module")
def qt_app():
    return QApplication.instance() or QApplication([])


def test_settings_interval_limits_and_port_selection(tmp_path, monkeypatch, qt_app):
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    settings.setValue("interval_unit", "hours")
    settings.setValue("interval_value", 4)
    monkeypatch.setattr(app, "QSettings", lambda *args: settings)
    monkeypatch.setattr(app.QSystemTrayIcon, "isSystemTrayAvailable", lambda: False)
    ports = [
        SimpleNamespace(device=name, description=name, manufacturer=None, product=None, hwid="")
        for name in ("port1", "port2")
    ]
    monkeypatch.setattr(app.list_ports, "comports", lambda: ports)

    window = app.MainWindow()
    assert window.interval_spin.value() == 4
    assert window.interval_combo.currentData() == "hours"
    window.interval_spin.setValue(1000)
    assert window.interval_spin.value() == 596
    assert window.poll_timer.interval() == 596 * 60 * 60 * 1000
    window.port_combo.setCurrentIndex(1)
    window._scan_ports()
    assert window.port_combo.currentData() == "port2"
    window.close()
    qt_app.processEvents()


def test_worker_delivers_battery_levels_to_window(tmp_path, monkeypatch, qt_app):
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    monkeypatch.setattr(app, "QSettings", lambda *args: settings)
    monkeypatch.setattr(app.QSystemTrayIcon, "isSystemTrayAvailable", lambda: False)
    monkeypatch.setattr(app.list_ports, "comports", lambda: [])

    class SerialPort:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def reset_input_buffer(self):
            pass

    levels = {
        1: {"index": 0, "level": 87, "timestamp": 1},
        2: {"index": 0, "level": 92, "timestamp": 1},
    }
    monkeypatch.setattr(app.serial, "Serial", SerialPort)
    monkeypatch.setattr(app, "read_battery_levels", lambda *args, **kwargs: levels)
    window = app.MainWindow()
    worker = app.BatteryReader("port", "dongle")
    worker.succeeded.connect(window._read_succeeded)
    loop = QEventLoop()
    worker.finished.connect(loop.quit)
    QTimer.singleShot(5000, loop.quit)
    worker.start()
    loop.exec()
    assert worker.wait(1000)
    qt_app.processEvents()

    assert window.left_card.level.text() == "87%"
    assert window.right_card.level.text() == "92%"
    window.close()


def test_tray_levels_minimize_restore_and_failed_refresh(tmp_path, monkeypatch, qt_app):
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    monkeypatch.setattr(app, "QSettings", lambda *args: settings)
    monkeypatch.setattr(app.QSystemTrayIcon, "isSystemTrayAvailable", lambda: True)
    monkeypatch.setattr(app.QSystemTrayIcon, "isVisible", lambda self: True)
    monkeypatch.setattr(app.list_ports, "comports", lambda: [])
    window = app.MainWindow()
    window.show()
    qt_app.processEvents()

    assert all(action.text() == "Left: --%" for action in window._tray_level_actions["Left"])
    window._read_succeeded({1: {"level": 100}, 2: {"level": 15}}, "dongle")
    assert window._trays["Left"].toolTip().endswith("Left: 100%")
    assert all(action.text() == "Right: 15%" for action in window._tray_level_actions["Right"])
    assert not window._trays["Right"].icon().isNull()

    window._read_failed("disconnected")
    assert all(action.text() == "Left: 100%" for action in window._tray_level_actions["Left"])
    window._read_succeeded({1: {"level": 85}}, "dongle")
    assert all(action.text() == "Right: --%" for action in window._tray_level_actions["Right"])

    window.showMinimized()
    qt_app.processEvents()
    qt_app.processEvents()
    assert not window.isVisible()
    window._show_window()
    assert window.isVisible()
    assert not window.isMinimized()
    monkeypatch.setattr(app.QSystemTrayIcon, "isVisible", lambda self: False)
    window.close()


def test_minimize_without_tray_does_not_hide_window(tmp_path, monkeypatch, qt_app):
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    monkeypatch.setattr(app, "QSettings", lambda *args: settings)
    monkeypatch.setattr(app.QSystemTrayIcon, "isSystemTrayAvailable", lambda: False)
    monkeypatch.setattr(app.list_ports, "comports", lambda: [])
    window = app.MainWindow()
    window.show()
    window.showMinimized()
    qt_app.processEvents()
    assert window.isVisible()
    assert window.isMinimized()
    window.close()
