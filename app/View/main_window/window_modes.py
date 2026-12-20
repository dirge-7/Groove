from PyQt5.QtCore import QEvent, QObject, QRect, QTimer
from PyQt5.QtWidgets import QApplication, QSystemTrayIcon

from common.config import config


def visible_rect(saved, areas, minimum, maximum):
    """Keep the largest intersection, including monitors left of the primary."""
    area = areas[0]
    if (isinstance(saved, list) and len(saved) == 4
            and all(type(n) is int and abs(n) < 1000000 for n in saved)
            and min(saved[2:]) > 0):
        rect = QRect(*saved)

        def overlap(screen):
            part = screen.intersected(rect)
            return part.width() * part.height()

        area = max(areas, key=overlap)
        if not overlap(area):
            rect.moveTopRight(area.topRight())
    else:
        rect = QRect(area.right() - 214, area.top() + 40, 175, 175)
    rect.setSize(rect.size().expandedTo(minimum).boundedTo(maximum).boundedTo(area.size()))
    rect.moveLeft(max(area.left(), min(rect.left(), area.right() - rect.width() + 1)))
    rect.moveTop(max(area.top(), min(rect.top(), area.bottom() - rect.height() + 1)))
    return rect


class WindowModes(QObject):
    """Coordinate visibility without changing the player's transport state."""

    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.mini = window.smallestPlayInterface
        self.desktop = window.playingInterface.desktopLyricInterface
        self.toggle = window.playingInterface.playBar.desktopLyricButton
        self.menu = window.systemTrayIcon.menu
        self.menu.restoreAct.triggered.connect(window.onShowMainWindow)
        self.menu.miniAct.triggered.connect(self.showMini)
        self.menu.hidePlayerAct.triggered.connect(self.hidePlayers)
        self.menu.lyricAct.triggered.connect(self.setLyrics)
        self.mini.titleBar.lyricButton.clicked.connect(self.setLyrics)
        self.mini.hidePlayerRequested.connect(self.hidePlayers)
        self.toggle.lyricVisibleChanged.connect(self.setLyrics)
        self.desktop.dismissed.connect(self.dismissLyrics)
        self.saveTimer = QTimer(self)
        self.saveTimer.setSingleShot(True)
        self.saveTimer.timeout.connect(self.save)
        self.mini.installEventFilter(self)
        app = QApplication.instance()
        app.screenAdded.connect(self.watchScreen)
        app.screenRemoved.connect(self.screenChanged)
        for screen in app.screens():
            self.watchScreen(screen)
        # Migrate the former default once, preserving later manual resizing.
        if not config.get(config.compactMiniLayout):
            saved = config.get(config.miniGeometry)
            if isinstance(saved, list) and len(saved) == 4 and saved[2:] == [350, 350]:
                config.miniGeometry.value = saved[:2] + [175, 175]
            config.set(config.compactMiniLayout, True)
        self.restore()
        self.setLyrics(config.get(config.desktopLyricEnabled))

    def watchScreen(self, screen):
        screen.availableGeometryChanged.connect(self.screenChanged)
        screen.geometryChanged.connect(self.screenChanged)
        self.screenChanged()

    def screenChanged(self):
        QTimer.singleShot(0, self.fitWindows)

    def fitWindows(self):
        if self.mini.isVisible() and not self.mini.isMinimized():
            self.restore(list(self.mini.geometry().getRect()))
        if self.desktop.isVisible():
            self.fitDesktop()

    def fitDesktop(self):
        areas = [s.availableGeometry() for s in QApplication.screens()]
        if areas:
            self.desktop.setGeometry(visible_rect(list(self.desktop.geometry().getRect()),
                                                  areas, self.desktop.minimumSize(),
                                                  self.desktop.maximumSize()))

    def restore(self, saved=None):
        areas = [s.availableGeometry() for s in QApplication.screens()]
        if areas:
            saved = config.get(config.miniGeometry) if saved is None else saved
            self.mini.setGeometry(visible_rect(saved, areas, self.mini.minimumSize(),
                                               self.mini.maximumSize()))

    def eventFilter(self, obj, event):
        if obj is self.mini:
            if event.type() in (QEvent.Move, QEvent.Resize) and obj.isVisible():
                self.saveTimer.start(400)
            elif event.type() == QEvent.Hide:
                self.save()
        return False

    def save(self):
        self.saveTimer.stop()
        if not self.mini.isMinimized() and not self.mini.isMaximized():
            config.set(config.miniGeometry, list(self.mini.geometry().getRect()))

    def showMini(self):
        if not self.mini.isVisible():
            self.restore()
            self.mini.setCurrentIndex(self.window.mediaPlaylist.currentIndex())
        self.window.hide()
        self.mini.showNormal()
        self.mini.raise_()
        self.mini.activateWindow()

    def hidePlayers(self):
        self.mini.hide()
        if QSystemTrayIcon.isSystemTrayAvailable() and self.window.systemTrayIcon.isVisible():
            self.window.hide()
        else:
            # Retain a taskbar entry when the desktop has no notification area.
            self.window.showMinimized()

    def dismissLyrics(self):
        self.setLyrics(False)

    def setLyrics(self, enabled):
        config.set(config.desktopLyricEnabled, enabled)
        self.toggle.setLyricVisible(enabled)
        self.menu.lyricAct.setChecked(enabled)
        bar = self.mini.titleBar
        bar.lyricButton.setChecked(enabled)
        bar.lyricButton.setToolTip("关闭桌面歌词" if enabled else "开启桌面歌词")
        bar.hidePlayerButton.setText("仅歌词" if enabled else "后台播放")
        self.menu.hidePlayerAct.setText("仅显示桌面歌词" if enabled else "后台播放（隐藏窗口）")
        if enabled:
            self.fitDesktop()
            self.desktop.setLocked(False)
            self.desktop.show()
            self.desktop.setCurrentTime(self.window.player.position(), self.window.player.duration())
        else:
            self.desktop.hide()
