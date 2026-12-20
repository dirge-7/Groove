import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

from PyQt5.QtCore import QRect, QSize
from PyQt5.QtTest import QSignalSpy
from PyQt5.QtWidgets import QApplication, QSystemTrayIcon, QWidget

from common.config import config
from common.database.entity import SongInfo
from common.lyric import Lyric
from common.thread.get_lyric_thread import GetLyricThread
from components.buttons.play_bar_buttons import DesktopLyricButton
from components.system_tray_icon.system_tray_icon import SystemTrayIcon
from View.desktop_lyric_interface import DesktopLyricInterface
from View.main_window.window_modes import WindowModes, visible_rect
from View.smallest_play_interface import SmallestPlayInterface


class TestGeometry(TestCase):
    def fit(self, saved, areas=None):
        return visible_rect(saved, areas or [QRect(0, 0, 1024, 768)],
                            QSize(175, 175), QSize(800, 800))

    def test_negative_monitor(self):
        left = QRect(-1600, -80, 1600, 900)
        values = [-600, -50, 500, 400]
        self.assertEqual(self.fit(values, [QRect(0, 0, 1024, 768), left]), QRect(*values))

    def test_unplugged_or_smaller_display(self):
        for values in ([-900, 0, 350, 350], [980, 740, 600, 500], [100, 20, 2000, 900]):
            self.assertTrue(QRect(0, 0, 1024, 768).contains(self.fit(values)))

    def test_bad_values_and_size_limits(self):
        for values in ([], {}, None, [1, 2, '3', 4], [1, 2, -1, 0]):
            self.assertEqual(self.fit(values).size(), QSize(175, 175))
        self.assertEqual(self.fit([0, 0, 10, 1200]).size(), QSize(175, 768))


class TestModes(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for name, path in [('CONFIG_FOLDER', Path(tmp.name)),
                           ('CONFIG_FILE', Path(tmp.name)/'config.json')]:
            p = patch('common.config.' + name, path)
            p.start()
            self.addCleanup(p.stop)
        for item, value in [(config.miniGeometry, [40, 40, 350, 350]),
                            (config.compactMiniLayout, False), (config.desktopLyricEnabled, False)]:
            self.addCleanup(setattr, item, 'value', item.value)
            item.value = value
        w = self.w = QWidget()
        w.onShowMainWindow = w.showNormal
        w.smallestPlayInterface = self.mini = SmallestPlayInterface(parent=w)
        w.systemTrayIcon = SystemTrayIcon(w)
        self.menu = w.systemTrayIcon.menu
        self.desktop = DesktopLyricInterface()
        self.button = DesktopLyricButton(w)
        w.playingInterface = SimpleNamespace(desktopLyricInterface=self.desktop,
                                             playBar=SimpleNamespace(desktopLyricButton=self.button))
        w.mediaPlaylist = SimpleNamespace(currentIndex=lambda: -1)
        w.player = SimpleNamespace(position=lambda: 0, duration=lambda: 5000)
        self.modes = WindowModes(w)
        w.show()
        self.addCleanup(self.cleanupWindows)

    def cleanupWindows(self):
        self.mini.hide()
        self.desktop.hide()
        self.w.hide()
        self.desktop.deleteLater()
        self.w.deleteLater()
        self.app.processEvents()

    def test_switching_with_tray_and_close(self):
        with patch.object(QSystemTrayIcon, 'isSystemTrayAvailable', return_value=True), \
                patch.object(self.w.systemTrayIcon, 'isVisible', return_value=True):
            self.menu.miniAct.trigger()
            self.assertTrue(self.mini.isVisible())
            self.assertFalse(self.desktop.isVisible())
            self.mini.titleBar.lyricButton.click()
            self.assertTrue(self.button.isSelected and self.menu.lyricAct.isChecked())
            self.mini.titleBar.hidePlayerButton.click()
            self.assertTrue(self.desktop.isVisible())
            self.assertFalse(self.w.isVisible() or self.mini.isVisible())
            self.desktop.closeButton.click()
            self.assertFalse(self.desktop.isVisible() or self.button.isSelected)
            self.assertFalse(self.menu.lyricAct.isChecked())
            self.menu.restoreAct.trigger()
            self.assertTrue(self.w.isVisible())
            self.menu.miniAct.trigger()
            self.mini.titleBar.closeButton.click()
            self.assertFalse(self.w.isVisible() or self.mini.isVisible() or self.desktop.isVisible())

    def test_taskbar_fallback(self):
        with patch.object(QSystemTrayIcon, 'isSystemTrayAvailable', return_value=False):
            self.modes.showMini()
            self.mini.close()
            self.assertTrue(self.w.isMinimized())
            self.menu.restoreAct.trigger()
            self.assertFalse(self.w.isMinimized())

    def test_compact_controls(self):
        self.modes.showMini()
        m = self.mini
        self.assertEqual(m.size(), QSize(175, 175))
        m.setPlaylist([SongInfo(title='麦恩莉', singer='方大同')])
        m.resize(1, 1)
        self.assertEqual(m.size(), m.minimumSize())
        controls = [m.titleBar, m.playButton, m.lastSongButton, m.nextSongButton,
                    m.exitButton, m.progressBar]
        for i, control in enumerate(controls):
            self.assertTrue(m.rect().contains(control.geometry()))
            for other in controls[:i]:
                self.assertFalse(other.geometry().intersects(control.geometry()))
        self.assertFalse(m.titleBar.hidePlayerButton.geometry().intersects(
            m.titleBar.closeButton.geometry()))
        self.assertTrue(m.currentCard.isVisible())
        self.assertFalse(m.currentCard.geometry().intersects(m.playButton.geometry()))
        self.assertFalse(m.currentCard.geometry().intersects(m.exitButton.geometry()))
        for label in (m.currentCard.songNameLabel, m.currentCard.singerNameLabel,
                      m.titleBar.hidePlayerButton, m.titleBar.lyricButton):
            self.assertLessEqual(label.fontMetrics().height(), label.height())
            self.assertLessEqual(label.fontMetrics().horizontalAdvance(label.text()), label.width())
        self.assertEqual(m.currentCard.songNameLabel.text(), '麦恩莉')
        self.assertEqual(m.currentCard.singerNameLabel.text(), '方大同')
        title = '长标题' * 20
        m.currentCard.updateCard(SongInfo(title=title))
        self.assertEqual(m.currentCard.songNameLabel.toolTip(), title)

    def test_config_roundtrip(self):
        self.modes.showMini()
        self.mini.setGeometry(40, 40, 360, 340)
        self.menu.lyricAct.trigger()
        self.mini.hide()
        config.miniGeometry.value = []
        config.desktopLyricEnabled.value = False
        config.load()
        self.assertTrue(config.desktopLyricEnabled.value)
        self.assertEqual(config.miniGeometry.value, [40, 40, 360, 340])
        self.mini.resize(270, 260)
        self.modes.showMini()
        self.assertEqual(self.mini.geometry(), QRect(40, 40, 360, 340))

    def test_lyrics_seek_and_missing(self):
        self.modes.setLyrics(True)
        d = self.desktop
        d.setLyric(Lyric({'3.0': ['B'], '1.0': ['A']}))
        for time, expected in [(3500, 'B'), (1500, 'A'), (0, ''), (3000, 'B')]:
            d.setCurrentTime(time, 5000)
            self.assertEqual(d.lyricWidget.lyric, [expected])
        d.setLyric(Lyric.new())
        self.assertEqual(d.lyricWidget.lyric, ['暂无歌词'])

    def test_latest_song_wins(self):
        worker = GetLyricThread()
        received = QSignalSpy(worker.crawlFinished)
        with patch.object(worker, '_read', side_effect=lambda song, *_: Lyric({'0': [song.title]})):
            for title in ('old', 'middle', 'latest'):
                worker.get(SongInfo(file=title, title=title))
            self.assertTrue(received.wait(3000))
            self.assertEqual(len(received), 1)
            self.assertEqual(received[0][0]['0'], ['latest'])
