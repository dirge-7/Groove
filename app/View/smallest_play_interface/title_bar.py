# coding:utf-8
import sys

from common.utils import startSystemMove

from components.title_bar import TitleBarButton
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QResizeEvent
from PyQt5.QtWidgets import QPushButton, QWidget


class TitleBar(QWidget):
    """ Title bar """

    def __new__(cls, *args, **kwargs):
        cls = WindowsTitleBar if sys.platform == "win32" else LinuxTitleBar
        return super().__new__(cls, *args, **kwargs)

    def __init__(self, parent):
        super().__init__(parent)
        self.closeButton = TitleBarButton((38, 30), parent=self)
        self.closeButton.setObjectName('closeButton')
        self.resize(175, 34)
        self.setFixedHeight(34)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.lyricButton = QPushButton("词", self)
        self.lyricButton.setCheckable(True)
        self.lyricButton.setAccessibleName("桌面歌词")
        self.lyricButton.setGeometry(7, 6, 25, 24)
        self.hidePlayerButton = QPushButton("后台播放", self)
        self.hidePlayerButton.setGeometry(37, 6, 65, 24)
        for button in (self.lyricButton, self.hidePlayerButton):
            button.setCursor(Qt.PointingHandCursor)
            button.setStyleSheet("""
                QPushButton { color: white; background: rgba(0,0,0,115);
                              font: 12px "Microsoft YaHei"; padding: 0; margin: 0;
                              border: 1px solid rgba(255,255,255,80); border-radius: 6px; }
                QPushButton:hover { background: rgba(0,0,0,175); }
                QPushButton:checked { background: white; color: #222; }
            """)
        self.closeButton.setToolTip("隐藏播放器，保留当前歌词设置")
        self.closeButton.clicked.connect(parent.hidePlayerRequested)

    def resizeEvent(self, e: QResizeEvent):
        self.closeButton.move(self.width() - self.closeButton.width(), 0)

    def _isDragRegion(self, pos):
        return not self.closeButton.isPressed and self.childAt(pos) is None


class WindowsTitleBar(TitleBar):

    def mouseMoveEvent(self, event):
        if not self._isDragRegion(event.pos()):
            return

        startSystemMove(self.window(), event.globalPos())


class LinuxTitleBar(TitleBar):
    """ Title bar for Linux system """

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton or not self._isDragRegion(event.pos()):
            return

        startSystemMove(self.window(), event.globalPos())
