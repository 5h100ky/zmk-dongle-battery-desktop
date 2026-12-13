from __future__ import annotations

import sys
import threading

import serial
from serial.tools import list_ports
from PySide6.QtCore import QPointF, QSettings, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QStyle,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
    QMenu,
)

from .keyboard_shapes import SHAPES
from .protocol import ProtocolError, read_battery_levels


class BatteryReader(QThread):
    succeeded = Signal(object, str)
    failed = Signal(str)

    def __init__(self, port: str, display_name: str) -> None:
        super().__init__()
        self.port = port
        self.display_name = display_name
        self._cancelled = threading.Event()

    def cancel(self) -> None:
        self._cancelled.set()

    def run(self) -> None:
        try:
            serial_options = {
                "baudrate": 115200,
                "timeout": 0.2,
                "write_timeout": 1.0,
            }
            if sys.platform != "win32":
                serial_options["exclusive"] = True
            with serial.Serial(
                self.port,
                **serial_options,
            ) as connection:
                connection.reset_input_buffer()
                levels = read_battery_levels(connection, cancelled=self._cancelled.is_set)
            self.succeeded.emit(levels, self.display_name)
        except (serial.SerialException, OSError, ProtocolError, ValueError) as error:
            self.failed.emit(str(error))


class KeyboardOutline(QWidget):
    def __init__(self, side: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.side = side
        self.profile = "Corne"
        self.level: int | None = None
        self.setMinimumSize(210, 170)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_profile(self, profile: str) -> None:
        self.profile = profile if profile in SHAPES else "Generic"
        self.update()

    def set_level(self, level: int | None) -> None:
        self.level = level
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        del event
        shape = SHAPES[self.profile]
        aspect = float(shape["aspect"])
        margin = 12.0
        scale = min(
            (self.width() - margin * 2) / 1.0,
            (self.height() - margin * 2) / aspect,
        )
        x_offset = (self.width() - scale) / 2
        y_offset = (self.height() - scale * aspect) / 2

        def point(pair: tuple[float, float]) -> tuple[float, float]:
            x, y = pair
            return x_offset + x * scale, y_offset + y * scale

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        low = self.level is not None and self.level <= 20
        outline = QPolygonF(
            [QPointF(*point(p)) for p in shape[self.side.lower()]]
        )
        board_color = QColor("#3b2730" if low else "#23303a")
        border_color = QColor("#e76f74" if low else "#71869a")
        painter.setBrush(QBrush(board_color))
        painter.setPen(QPen(border_color, 2.2))
        painter.drawPolygon(outline)

        painter.setBrush(QColor("#c4d2dc"))
        painter.setPen(QPen(QColor("#17212a"), 1.0))
        key_width = scale * 0.085
        key_height = scale * 0.085
        for row in shape["rows"]:
            for center in row:
                if self.side == "Right":
                    center = (1.0 - center[0], center[1])
                x, y = point(center)
                painter.drawRoundedRect(
                    x - key_width / 2,
                    y - key_height / 2,
                    key_width,
                    key_height,
                    2.5,
                    2.5,
                )
        painter.end()


class BatteryCard(QFrame):
    def __init__(self, side: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("batteryCard")
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setMinimumWidth(245)

        layout = QVBoxLayout(self)
        self.title = QLabel(f"{side.upper()} HALF")
        self.title.setObjectName("cardTitle")
        self.outline = KeyboardOutline(side)
        self.level = QLabel("--%")
        self.level.setObjectName("batteryLevel")
        self.level.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.outline.set_level(None)

        layout.addWidget(self.title)
        layout.addWidget(self.outline, 1)
        layout.addWidget(self.level)

    def set_profile(self, profile: str) -> None:
        self.outline.set_profile(profile)

    def set_level(self, level: int | None) -> None:
        self.outline.set_level(level)
        if level is None:
            self.level.setText("--%")
            self.level.setStyleSheet("")
        else:
            self.level.setText(f"{level}%")
            color = "#e76f74" if level <= 20 else "#e7edf2"
            self.level.setStyleSheet(f"color: {color};")


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.settings = QSettings("sbaek293", "ZmkDongleBattery")
        self.worker: BatteryReader | None = None
        self._quitting = False
        self._tray: QSystemTrayIcon | None = None

        self.setWindowTitle("ZMK Dongle Battery")
        self.setMinimumSize(610, 610)
        self._build_ui()
        if QSystemTrayIcon.isSystemTrayAvailable():
            self._setup_tray()
        self._load_settings()
        self._scan_ports()

        self.poll_timer = QTimer(self)
        self.poll_timer.timeout.connect(self.refresh)
        self._schedule_poll()
        QTimer.singleShot(250, self.refresh)

    def _build_ui(self) -> None:
        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(24, 22, 24, 20)
        root.setSpacing(14)

        title = QLabel("ZMK Split Keyboard Battery")
        title.setObjectName("mainTitle")
        subtitle = QLabel("Battery history from the left and right keyboard halves")
        subtitle.setObjectName("subtitle")
        root.addWidget(title)
        root.addWidget(subtitle)

        connection_row = QHBoxLayout()
        connection_label = QLabel("USB dongle")
        self.port_combo = QComboBox()
        self.port_combo.setMinimumWidth(270)
        self.port_combo.currentIndexChanged.connect(self._port_changed)
        self.scan_button = QPushButton("Rescan")
        self.scan_button.clicked.connect(self._scan_ports)
        self.refresh_button = QPushButton("Refresh now")
        self.refresh_button.setObjectName("primaryButton")
        self.refresh_button.clicked.connect(self.refresh)
        connection_row.addWidget(connection_label)
        connection_row.addWidget(self.port_combo, 1)
        connection_row.addWidget(self.scan_button)
        connection_row.addWidget(self.refresh_button)
        root.addLayout(connection_row)

        controls_row = QHBoxLayout()
        controls_row.addWidget(QLabel("Keyboard layout"))
        self.profile_combo = QComboBox()
        self.profile_combo.addItems(SHAPES.keys())
        self.profile_combo.currentTextChanged.connect(self._set_profile)
        controls_row.addWidget(self.profile_combo)
        controls_row.addSpacing(18)
        controls_row.addWidget(QLabel("Refresh every"))
        self.interval_spin = QSpinBox()
        self.interval_spin.setRange(1, 10080)
        self.interval_combo = QComboBox()
        self.interval_combo.addItem("minutes", "minutes")
        self.interval_combo.addItem("hours", "hours")
        self.interval_spin.valueChanged.connect(self._interval_changed)
        self.interval_combo.currentIndexChanged.connect(self._interval_changed)
        controls_row.addWidget(self.interval_spin)
        controls_row.addWidget(self.interval_combo)
        controls_row.addStretch(1)
        root.addLayout(controls_row)

        cards = QHBoxLayout()
        cards.setSpacing(14)
        self.left_card = BatteryCard("Left")
        self.right_card = BatteryCard("Right")
        cards.addWidget(self.left_card, 1)
        cards.addWidget(self.right_card, 1)
        root.addLayout(cards, 1)

        self.status_label = QLabel("Choose the dongle's USB serial port.")
        self.status_label.setObjectName("status")
        self.status_label.setWordWrap(True)
        root.addWidget(self.status_label)
        self.setCentralWidget(central)

        self.setStyleSheet(
            """
            QMainWindow, QWidget { background: #151a20; color: #e7edf2; }
            QLabel#mainTitle { font-size: 23px; font-weight: 700; }
            QLabel#subtitle { color: #a7b3bd; font-size: 13px; }
            QLabel#cardTitle { color: #a7b3bd; font-size: 12px; font-weight: 700; }
            QLabel#batteryLevel { font-size: 30px; font-weight: 700; padding: 2px; }
            QLabel#status { color: #a7b3bd; padding-top: 4px; }
            QFrame#batteryCard { background: #1d242c; border: 1px solid #343e48; border-radius: 12px; }
            QComboBox, QSpinBox { background: #202932; border: 1px solid #46525e; border-radius: 5px; padding: 6px; }
            QPushButton { background: #303b46; border: 0; border-radius: 6px; padding: 8px 12px; }
            QPushButton:hover { background: #3c4a57; }
            QPushButton:disabled { color: #7e8992; }
            QPushButton#primaryButton { background: #3b82a0; color: white; font-weight: 600; }
            QPushButton#primaryButton:hover { background: #4a93b1; }
            """
        )

    def _setup_tray(self) -> None:
        self._tray = QSystemTrayIcon(self)
        self._tray.setIcon(
            QApplication.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon)
        )
        self._tray.setToolTip("ZMK Dongle Battery")
        menu = QMenu(self)
        open_action = menu.addAction("Open")
        open_action.triggered.connect(self._show_window)
        refresh_action = menu.addAction("Refresh now")
        refresh_action.triggered.connect(self.refresh)
        menu.addSeparator()
        quit_action = menu.addAction("Quit")
        quit_action.triggered.connect(self._quit)
        self._tray.setContextMenu(menu)
        self._tray.activated.connect(self._tray_activated)
        self._tray.show()

    def _load_settings(self) -> None:
        profile = str(self.settings.value("keyboard_layout", "Corne"))
        if profile not in SHAPES:
            profile = "Corne"
        self.profile_combo.setCurrentText(profile)
        self._set_profile(profile)

        unit = str(self.settings.value("interval_unit", "hours"))
        unit_index = self.interval_combo.findData(unit)
        self.interval_combo.blockSignals(True)
        self.interval_spin.blockSignals(True)
        self.interval_combo.setCurrentIndex(unit_index if unit_index >= 0 else 1)
        self.interval_spin.setMaximum(
            596 if self.interval_combo.currentData() == "hours" else 10080
        )
        default_value = 1 if unit == "hours" else 60
        self.interval_spin.setValue(
            self.settings.value("interval_value", default_value, type=int)
        )
        self.interval_combo.blockSignals(False)
        self.interval_spin.blockSignals(False)
        selected_port = str(self.settings.value("port", ""))
        if selected_port:
            self.port_combo.setProperty("preferredPort", selected_port)

    def _scan_ports(self) -> None:
        previous = self.port_combo.currentData()
        preferred = self.port_combo.property("preferredPort") or previous
        available = list(list_ports.comports())
        self.port_combo.blockSignals(True)
        self.port_combo.clear()
        for port in available:
            description = port.description or "USB serial device"
            if port.manufacturer:
                description = f"{description} — {port.manufacturer}"
            self.port_combo.addItem(f"{port.device} — {description}", port.device)

        if not available:
            self.port_combo.addItem("No USB serial ports detected", "")
        elif preferred:
            index = self.port_combo.findData(preferred)
            if index >= 0:
                self.port_combo.setCurrentIndex(index)
            else:
                self._select_likely_dongle(available)
        else:
            self._select_likely_dongle(available)

        self.port_combo.blockSignals(False)
        if available:
            self.status_label.setText("Select the ZMK dongle port, then refresh.")
        else:
            self.status_label.setText("No serial ports found. Connect the dongle and rescan.")

    def _select_likely_dongle(self, ports) -> None:
        for index, port in enumerate(ports):
            hint = " ".join(
                value or ""
                for value in (port.description, port.manufacturer, port.product, port.hwid)
            ).lower()
            if "zmk" in hint:
                self.port_combo.setCurrentIndex(index)
                return

    def _set_profile(self, profile: str) -> None:
        if profile not in SHAPES:
            return
        self.left_card.set_profile(profile)
        self.right_card.set_profile(profile)
        self.settings.setValue("keyboard_layout", profile)

    def _port_changed(self, *_args) -> None:
        port = self.port_combo.currentData()
        if port:
            self.port_combo.setProperty("preferredPort", port)
            self.settings.setValue("port", port)

    def _interval_changed(self, *_args) -> None:
        self.interval_spin.setMaximum(
            596 if self.interval_combo.currentData() == "hours" else 10080
        )
        value = self.interval_spin.value()
        unit = self.interval_combo.currentData()
        self.settings.setValue("interval_value", value)
        self.settings.setValue("interval_unit", unit)
        self._schedule_poll()

    def _schedule_poll(self) -> None:
        if not hasattr(self, "poll_timer"):
            return
        minutes = self.interval_spin.value()
        if self.interval_combo.currentData() == "hours":
            minutes *= 60
        self.poll_timer.start(minutes * 60 * 1000)

    def refresh(self) -> None:
        if self.worker and self.worker.isRunning():
            return
        port = self.port_combo.currentData()
        if not port:
            self.status_label.setText("Select a USB serial port before refreshing.")
            return
        display_name = self.port_combo.currentText()
        self.refresh_button.setEnabled(False)
        self.scan_button.setEnabled(False)
        self.status_label.setText("Reading battery history from the dongle…")
        self.worker = BatteryReader(port, display_name)
        self.worker.succeeded.connect(self._read_succeeded)
        self.worker.failed.connect(self._read_failed)
        self.worker.finished.connect(self._read_finished)
        self.worker.start()

    def _read_succeeded(self, levels: dict, device_name: str) -> None:
        self.left_card.set_level(levels.get(1, {}).get("level"))
        self.right_card.set_level(levels.get(2, {}).get("level"))
        self.status_label.setText(f"Updated just now — {device_name}")

    def _read_failed(self, error: str) -> None:
        self.status_label.setText(f"Could not read the dongle: {error}")

    def _read_finished(self) -> None:
        self.refresh_button.setEnabled(True)
        self.scan_button.setEnabled(True)

    def _tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self._show_window()

    def _show_window(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt override
        if self._tray and self._tray.isVisible() and not self._quitting:
            self.hide()
            event.accept()
            return
        if self.worker and self.worker.isRunning():
            self.worker.cancel()
            self.worker.wait(2500)
        self._quitting = True
        event.accept()
        QApplication.quit()

    def _quit(self) -> None:
        self._quitting = True
        if self.worker and self.worker.isRunning():
            self.worker.cancel()
            self.worker.wait(2500)
        if self._tray:
            self._tray.hide()
        QApplication.quit()


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("ZMK Dongle Battery")
    app.setOrganizationName("sbaek293")
    app.setQuitOnLastWindowClosed(False)
    window = MainWindow()
    window.show()
    return app.exec()
