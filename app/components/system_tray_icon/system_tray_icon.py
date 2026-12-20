# coding:utf-8
from common.icon import getIconColor
from common.database.entity import SongInfo
from common.signal_bus import signalBus
from components.widgets.menu import MIF, DWMMenu
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QIcon
from PyQt5.QtWidgets import QAction, QProxyStyle, QStyle, QSystemTrayIcon


class TrayMenuStyle(QProxyStyle):
    """Keep tray icons in logical pixels on high-DPI Windows displays."""

    def pixelMetric(self, metric, option=None, widget=None):
        if metric == QStyle.PM_SmallIconSize:
            return 16
        return super().pixelMetric(metric, option, widget)


class SystemTrayIcon(QSystemTrayIcon):
    """ System tray icon """

    exitSignal = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent=parent)
        self.isPlay = False
        self.menu = SystemTrayMenu(parent)
        self.setContextMenu(self.menu)
        self.setIcon(QIcon(':/images/logo/logo_tray.png'))
        self.clearPlaylist()
        self.__connectSignalToSlot()

    def __connectSignalToSlot(self):
        """ connect signal to slot """
        self.activated.connect(self.__onActivated)
        self.menu.exitAct.triggered.connect(self.exitSignal)
        self.menu.lastSongAct.triggered.connect(signalBus.lastSongSig)
        self.menu.nextSongAct.triggered.connect(signalBus.nextSongSig)
        self.menu.songAct.triggered.connect(signalBus.switchToPlayingInterfaceSig)
        self.menu.playAct.triggered.connect(self.__onPlayActionTriggered)
        self.menu.settingsAct.triggered.connect(
            signalBus.switchToSettingInterfaceSig)

    def __onActivated(self, reason: QSystemTrayIcon.ActivationReason):
        """ system tray icon activated slot """
        if reason == self.Trigger:
            signalBus.showMainWindowSig.emit()

    def setPlay(self, isPlay: bool):
        """ set play state """
        if self.isPlay == isPlay:
            return

        self.isPlay = isPlay
        c = getIconColor()
        if isPlay:
            self.menu.playAct.setIcon(MIF.icon(MIF.PAUSE))
            self.menu.playAct.setText(self.tr('Pause'))
        else:
            self.menu.playAct.setIcon(MIF.icon(MIF.PLAY))
            self.menu.playAct.setText(self.tr('Play'))

    def __onPlayActionTriggered(self):
        """ play action triggered slot """
        self.setPlay(not self.isPlay)
        signalBus.togglePlayStateSig.emit()

    def updateWindow(self, songInfo: SongInfo):
        """ update window """
        singer = songInfo.singer or ''
        songName = songInfo.title or ''
        text = singer + ' - ' + songName
        self.setToolTip(text)

        self.menu.songAct.setText(
            self.menu.fontMetrics().elidedText(text, Qt.ElideRight, 144).replace('&', '&&'))

    def clearPlaylist(self):
        """ clear playlist """
        text = self.tr('No songs are playing')
        self.setToolTip(text)
        self.menu.songAct.setText(text)


class SystemTrayMenu(DWMMenu):
    """ System tray menu """

    def __init__(self, parent=None):
        super().__init__(parent=parent)
        self.songAct = QAction(
            MIF.icon(MIF.MUSIC_NOTE), self.tr('No songs are playing'), self)
        self.playAct = QAction(
            MIF.icon(MIF.PLAY), self.tr('Play'), self)
        self.lastSongAct = QAction(
            MIF.icon(MIF.PREVIOUS), self.tr('Last song'), self)
        self.nextSongAct = QAction(
            MIF.icon(MIF.NEXT), self.tr('Next song'), self)
        self.settingsAct = QAction(
            MIF.icon(MIF.SETTINGS), self.tr('Settings'), self)
        self.exitAct = QAction(
            MIF.icon(MIF.SIGN_OUT), self.tr('Exit'), self)
        self.addActions([
            self.songAct, self.playAct, self.lastSongAct, self.nextSongAct])
        self.addSeparator()
        self.restoreAct = self.addAction(self.tr("显示主窗口"))
        self.miniAct = self.addAction(self.tr("迷你播放器"))
        self.lyricAct = self.addAction(self.tr("桌面歌词"))
        self.lyricAct.setCheckable(True)
        self.hidePlayerAct = self.addAction(self.tr("隐藏播放器"))
        self.addSeparator()
        self.addAction(self.settingsAct)
        self.addSeparator()
        self.addAction(self.exitAct)
        self.setObjectName('systemTrayMenu')
        self.trayStyle = TrayMenuStyle()
        self.trayStyle.setParent(self)
        self.setStyle(self.trayStyle)
        self.setStyleSheet(self.styleSheet() + """
            QMenu#systemTrayMenu {
                font: 12px 'Microsoft YaHei UI';
                width: 198px;
                padding: 4px 0;
            }
            QMenu#systemTrayMenu::item { padding: 5px 12px 5px 14px; }
            QMenu#systemTrayMenu::icon { padding: 0 0 0 12px; }
            QMenu#systemTrayMenu::separator { margin: 3px 0; }
        """)
        self.ensurePolished()
