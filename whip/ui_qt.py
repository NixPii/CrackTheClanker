"""Windows, macOS, X11 and XWayland overlay: one focus-less Qt window per screen."""

import os
import signal
import sys

try:
    from PySide6.QtCore import QElapsedTimer, QPointF, QSocketNotifier, Qt, QTimer
    from PySide6.QtGui import QActionGroup, QColor, QCursor, QFont, QIcon, QPainter, QPainterPath, QPen, QPixmap
    from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon, QWidget
except ImportError:  # the same API, and packaged by more distributions
    from PyQt6.QtCore import QElapsedTimer, QPointF, QSocketNotifier, Qt, QTimer
    from PyQt6.QtGui import QActionGroup, QColor, QCursor, QFont, QIcon, QPainter, QPainterPath, QPen, QPixmap
    from PyQt6.QtWidgets import QApplication, QMenu, QSystemTrayIcon, QWidget

from . import core, menu as tray_menu

if sys.platform == "darwin":
    from . import mac


def draw_lines(painter, lines):
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    for x1, y1, x2, y2, width, color in lines:
        painter.setPen(QPen(QColor.fromRgbF(*color), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawLine(QPointF(x1, y1), QPointF(x2, y2))


class Window(QWidget):
    def __init__(self, app, screen):
        super().__init__()
        self.app = app
        flags = (Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool | Qt.WindowType.WindowDoesNotAcceptFocus)
        if sys.platform.startswith("linux"):
            flags |= Qt.WindowType.X11BypassWindowManagerHint
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)
        self.setCursor(Qt.CursorShape.BlankCursor)
        self.setGeometry(screen.geometry())

    def mousePressEvent(self, _event):
        self.app.drop()

    def paintEvent(self, _event):
        painter = QPainter(self)
        # Fully transparent pixels let clicks through on Windows and macOS.
        painter.fillRect(self.rect(), QColor(0, 0, 0, 1))
        painter.translate(-self.geometry().topLeft())
        draw_lines(painter, self.app.whip.lines())
        for text, x, y, size, color in self.app.whip.labels():
            font = QFont()
            font.setBold(True)
            font.setPixelSize(int(size))
            path = QPainterPath()
            path.addText(0, 0, font, text)
            path.translate(x - path.boundingRect().width() / 2, y)
            painter.strokePath(path, QPen(QColor.fromRgbF(0, 0, 0, color[3]), size / 6))
            painter.fillPath(path, QColor.fromRgbF(*color))


class Overlay:
    def __init__(self, app, qt):
        self.app, self.qt = app, qt
        app.ui = self
        if sys.platform != "darwin":
            app.native = self._native
        else:
            self.front = mac.front_at_start
        self.windows = []
        self.clock = QElapsedTimer()
        self.timer = QTimer()
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self._frame)

    def show(self):
        self.windows = [Window(self.app, screen) for screen in self.qt.screens()]
        for window in self.windows:
            if sys.platform == "darwin":
                mac.float_above_all(int(window.winId()))
            window.show()
        self.clock.start()
        self.timer.start(8)
        if sys.platform == "darwin":
            if mac.front_pid() != os.getpid():
                self.front = mac.front_pid()
            for moment in (100, 500, 1500):
                QTimer.singleShot(moment, lambda: mac.give_focus_back(self.front))

    def hide(self):
        self.timer.stop()
        for window in self.windows:
            window.close()
            window.deleteLater()
        self.windows = []

    def quit(self):
        self.qt.quit()

    def _native(self, x, y):
        """Qt scales sizes on high-DPI screens, but not where each screen starts. None outside every screen."""
        for screen in self.qt.screens():
            area, ratio = screen.geometry(), screen.devicePixelRatio()
            if area.left() <= x < area.left() + area.width() and area.top() <= y < area.top() + area.height():
                return area.left() + (x - area.left()) * ratio, area.top() + (y - area.top()) * ratio
        return None

    def _frame(self):
        cursor = QCursor.pos()
        floor = max(screen.geometry().bottom() for screen in self.qt.screens())
        self.app.frame(cursor.x(), cursor.y(), self.clock.restart() / 1000, floor)
        for window in self.windows:
            window.update()


def fill_menu(menu, app, changed):
    """Fill the tray menu, and call changed now and after every click."""
    actions = []

    def refresh():
        for item, action in actions:
            action.setChecked(item.checked())
        changed()

    def click(item):
        item.action()
        refresh()

    for item in tray_menu.build(app):
        if item is None:
            menu.addSeparator()
            continue
        action = menu.addAction(item.label)
        action.triggered.connect(lambda *_, item=item: click(item))
        if item.checked:
            action.setCheckable(True)
            if item.radio:
                group = QActionGroup(action)  # only makes it look like one of several choices
                group.setExclusionPolicy(QActionGroup.ExclusionPolicy.None_)
                group.addAction(action)
            actions.append((item, action))
    refresh()


def run(app):
    if sys.platform == "darwin":  # or Qt takes the focus and a place in the Dock
        os.environ["QT_MAC_DISABLE_FOREGROUND_APPLICATION_TRANSFORM"] = "1"
    qt = QApplication(sys.argv[:1])
    qt.setApplicationName("whip")
    qt.setQuitOnLastWindowClosed(False)
    overlay = Overlay(app, qt)

    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    draw_lines(painter, core.icon_lines(64))
    painter.end()
    tray = QSystemTrayIcon(QIcon(pixmap))
    menu = QMenu()
    fill_menu(menu, app, lambda: tray.setToolTip(
        "CrackTheClanker: whips ANY window" if app.any else "CrackTheClanker"))
    tray.setContextMenu(menu)
    if sys.platform != "darwin":  # there, a click already opens the menu
        tray.activated.connect(
            lambda reason: app.toggle() if reason == QSystemTrayIcon.ActivationReason.Trigger else None)
    tray.show()

    notifier = QSocketNotifier(app.control.fileno(), QSocketNotifier.Type.Read)
    notifier.activated.connect(lambda *_: app.read_control())
    signal.signal(signal.SIGINT, lambda *_: qt.quit())
    heartbeat = QTimer()  # lets Python notice Ctrl+C while the whip is away
    heartbeat.timeout.connect(lambda: None)
    heartbeat.start(500)

    if sys.platform == "darwin":
        mac.hide_from_dock()
        QTimer.singleShot(0, lambda: mac.on_reopen(app.toggle))  # once Qt's own handler is there
    app.started()
    qt.exec()
    overlay.hide()
    tray.hide()
    if sys.platform == "darwin":
        # PySide crashes there while it takes the tray icon apart, and macOS would tell the user.
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(0)
