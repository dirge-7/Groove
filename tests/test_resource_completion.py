import io
import os
from pathlib import Path
import sys
import tempfile
from threading import Event
from unittest import TestCase
from unittest.mock import Mock, patch

import requests
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

from common.database.entity import SongInfo
from common.lyric import Lyric
from common.picture import Avatar, Cover
from common.resource_completion import Completion, parse_lrc, image_suffix
from common.resource_providers import Cancelled, choose, MusicBrainz
from common.thread.resource_worker import ResourceWorker


class TestResources(TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for p in (patch('common.lyric.lyricFolder', self.root / 'lyrics'),
                  patch.object(Avatar, 'parentFolder', self.root / 'avatars'),
                  patch.object(Cover, 'parentFolder', self.root / 'covers')):
            p.start()
            self.addCleanup(p.stop)
        self.file = self.root / 'track.test'
        self.file.write_bytes(b'original')
        self.song = SongInfo(file=str(self.file), title='Song', singer='Artist',
                             album='Album', duration=120)
        self.source = Mock()
        self.source.lyric.return_value = '[00:01.50]A\n[00:20.00]B'
        buf = io.BytesIO()
        Image.new('RGB', (40, 40)).save(buf, 'PNG')
        self.source.cover.return_value = buf.getvalue()
        self.source.avatar.return_value = buf.getvalue()
        self.stop = Event()
        self.service = Completion(self.stop, [self.source])
        self.addCleanup(self.service.client.session.close)
        self.path = Lyric.path('Artist', 'Song')

    def complete(self, kind):
        return self.service.complete(self.song, kind)

    def test_roundtrip_independent_and_reuse(self):
        self.assertEqual(self.complete('lyric'), '成功')
        self.source.cover.assert_not_called()
        self.assertEqual(Lyric.load(self.path)['20.0'], ['B'])
        self.assertEqual(self.complete('cover'), '成功')
        self.assertTrue(Cover('Artist', 'Album').isExists())
        for kind in ('cover', 'lyric'):
            self.assertEqual(self.complete(kind), '跳过')
            getattr(self.source, kind).assert_called_once()
        self.assertEqual(self.file.read_bytes(), b'original')

    def test_sidecars_and_corrupt_cache(self):
        self.path.parent.mkdir()
        self.path.write_text('{')
        self.file.with_suffix('.lrc').write_text('[00:02]Local')
        self.file.with_suffix('.png').write_bytes(self.source.cover.return_value)
        for kind in ('lyric', 'cover'):
            self.assertEqual(self.complete(kind), '成功')
        self.assertEqual(Lyric.load(self.path)['2.0'], ['Local'])
        self.assertFalse(self.source.mock_calls)

    def test_embedded_lyrics_preserved(self):
        with patch('common.resource_completion.LyricReader.read',
                   return_value=Lyric({'1.0': ['Original']})):
            self.assertEqual(self.complete('lyric'), '跳过')
        self.source.lyric.assert_not_called()

    def test_no_unreliable_match(self):
        row = ('Song', 'Artist', 'Album', 120, 1)
        for bad in [('Other', 'Artist', 'Album', 120, 2),
                    ('Song', 'Artist', 'Other', 120, 2),
                    ('Song', 'Artist', 'Album', 145, 2),
                    ('Song', 'Other', 'Album', 120, 2)]:
            self.assertIsNone(choose(self.song, [bad]))
            self.assertEqual(choose(self.song, [bad, row]), 1)
        self.assertIsNone(choose(self.song, [row, row[:-1] + (2,)]))

    def test_avatar_once_per_artist_and_cache_repair(self):
        target = Avatar(self.song.singer)
        target.folder.mkdir(parents=True)
        (target.folder / 'avatar.jpg').write_bytes(b'broken')
        other = self.song.copy()
        other.title = 'Another song'
        worker = ResourceWorker([self.song, other])
        with patch('common.thread.resource_worker.Completion', return_value=self.service):
            worker.run()
        self.assertEqual(sum(worker.counts.values()), 5)
        self.source.avatar.assert_called_once_with(self.service.client, 'Artist')
        self.assertEqual(Path(target.path()).read_bytes(), self.source.avatar.return_value)
        self.assertEqual(self.complete('avatar'), '跳过')
        self.assertEqual(self.service.avatar('未知歌手'), '跳过')
        self.assertEqual(self.source.avatar.call_count, 1)

    def test_avatar_exact_match_only(self):
        from common.resource_providers import KuwoArtist
        client = Mock()
        row = dict(ARTIST='方大同', ARTISTID='983', hts_PICPATH='https://img2.kuwo.cn/a.png')
        for rows in ([dict(row, ARTIST='方大同翻唱')], [row, dict(row, ARTISTID='2')],
                     [dict(row, hts_PICPATH='https://example.org/a.jpg')]):
            client.fetch.return_value = {'abslist': rows}
            self.assertIsNone(KuwoArtist().avatar(client, '方大同'))
        client.fetch.side_effect = [{'abslist': [dict(row, ARTIST='其他'), row]}, b'image']
        self.assertEqual(KuwoArtist().avatar(client, '方大同'), b'image')

    def test_ambiguous_album(self):
        client = Mock()
        client.fetch.return_value = {'release-groups': [
            {'title': 'Album', 'artist-credit': [{'name': 'Artist'}], 'id': str(i)*36}
            for i in (1, 2)]}
        self.assertIsNone(MusicBrainz().cover(client, self.song))
        client.fetch.assert_called_once()

    def test_invalid_content(self):
        for text in ['<html>', '[02:59]late', '[00:01]']:
            with self.assertRaises(ValueError):
                parse_lrc(text, 120)
        with self.assertRaises(ValueError):
            image_suffix(b'x' * 7000000)
        self.source.cover.return_value = b'not a picture'
        self.assertIn('格式', self.complete('cover'))
        self.assertFalse(Cover('Artist', 'Album').isExists())

    def test_retry_and_fallback(self):
        self.source.lyric.side_effect = requests.Timeout()
        self.assertEqual(self.complete('lyric'), '请求超时')
        self.assertFalse(self.path.exists())
        other = Mock()
        other.lyric.return_value = '[00:10]OK'
        self.service.providers.append(other)
        self.assertEqual(self.complete('lyric'), '成功')

    def test_cancel_during_lookup(self):
        def cancel(*args):
            self.stop.set()
            return '[00:01]cancel'
        self.source.lyric.side_effect = cancel
        with self.assertRaises(Cancelled):
            self.complete('lyric')
        self.assertFalse(self.path.exists())

    def test_failed_write_isolated(self):
        worker = ResourceWorker([self.song])
        with patch('common.thread.resource_worker.Completion', return_value=self.service), \
                patch.object(os, 'replace', side_effect=PermissionError):
            worker.run()
        self.assertEqual(worker.counts['失败'], 3)
        self.assertFalse(list(self.root.rglob('*.tmp')))
        self.assertEqual(self.file.read_bytes(), b'original')

    def test_settings_scan_import_and_cancel(self):
        from PyQt5.QtCore import QObject, pyqtSignal
        from PyQt5.QtWidgets import QApplication
        from common.config import config
        from View.main_window.resource_controller import ResourceController
        from View.setting_interface import SettingInterface

        class Window(QObject):
            fileAdded = pyqtSignal(list)
            fileRemoved = pyqtSignal(list)
            loadFromFilesFinished = pyqtSignal(list)

        app = QApplication.instance() or QApplication([])
        window = Window()
        window.library = window.libraryThread = window
        window.songInfos = [self.song]
        window.songInfoController = Mock(newSongInfos=[])
        window.mediaPlaylist = Mock(playlist=[])
        window.mediaPlaylist.currentIndex.return_value = -1
        window.myMusicInterface = Mock()
        window.myMusicInterface.albumCardView.albumCards = []
        self.addCleanup(setattr, config.autoCompleteResources, 'value', config.autoCompleteResources.value)
        config.autoCompleteResources.value = False
        with patch.object(config, 'save'), \
                patch('common.thread.resource_worker.Completion', return_value=self.service):
            settings = window.settingInterface = SettingInterface()
            controller = ResourceController(window)
            window.fileAdded.emit(window.songInfos)
            self.assertIsNone(controller.worker)
            settings.resourceScan.button.click()
            self.assertTrue(controller.worker.wait(3000))
            app.processEvents()
            self.assertIsNone(controller.worker)
            self.assertIn('成功 3', settings.resourceScan.contentLabel.text())
            config.set(config.autoCompleteResources, True)
            window.fileAdded.emit(window.songInfos)
            self.assertIsNotNone(controller.worker)
            settings.resourceScan.button.click()
            self.assertTrue(controller.worker.stop.is_set())
            controller.shutdown()
            app.processEvents()
            self.assertIn('已中止', settings.resourceScan.contentLabel.text())
