import os
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from zmk_dongle_battery import app


def test_settings_interval_limits_and_port_selection(tmp_path, monkeypatch):
    qt_app = QApplication.instance() or QApplication([])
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
