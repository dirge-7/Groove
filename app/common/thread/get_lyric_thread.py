# coding:utf-8
from common.cache import lyricFolder
from common.config import config
from common.crawler import (KuGouMusicCrawler, KuWoMusicCrawler,
                            QQMusicCrawler, WanYiMusicCrawler)
from common.meta_data.reader import LyricReader
from common.database.entity import SongInfo
from common.lyric import Lyric
from common.resource_completion import cached_lyric
from PyQt5.QtCore import QThread, pyqtSignal


class GetLyricThread(QThread):
    """ Get lyrics thread """

    crawlFinished = pyqtSignal(Lyric)

    def __init__(self, parent=None):
        super().__init__(parent=parent)
        self.songInfo = None
        self.manualReload = False
        self._active = None
        self._revision = 0
        self.finished.connect(self._deliver)
        self.singer = ''
        self.songName = ''
        self.crawlers = [
            WanYiMusicCrawler(),
            KuWoMusicCrawler(),
            KuGouMusicCrawler(),
            QQMusicCrawler()
        ]

    def run(self):
        """ start to get lyric """
        song, manual, revision = self._active
        self._result = Lyric.new()
        try:
            self._result = self._read(song, manual, revision)
        except (OSError, ValueError):
            self._result = Lyric.error()

    def _read(self, song, manual, revision):
        lyricFolder.mkdir(exist_ok=True, parents=True)

        if config.get(config.preferEmbedLyric):
            # use embedded lyrics
            lyric = LyricReader.read(song.file)
            if not lyric.isValid():
                lyric = self.__getLyrics(song, manual, revision)
        else:
            # use online/local lyrics
            lyric = self.__getLyrics(song, manual, revision)
            if not lyric.isValid():
                lyric = LyricReader.read(song.file)
        return lyric

    def _schedule(self):
        self._revision += 1
        if self._active is None:
            self._launch()

    def _launch(self):
        self._active = (self.songInfo.copy(), self.manualReload, self._revision)
        self.start()

    def _deliver(self):
        # A slow reply must never replace lyrics for a newer track.
        revision = self._active[2]
        self._active = None
        if revision != self._revision:
            self._launch()
        else:
            self.crawlFinished.emit(self._result)

    def get(self, songInfo: SongInfo):
        """ get lyrics """
        self.manualReload = False
        self.songInfo = songInfo
        self.singer = songInfo.singer
        self.songName = songInfo.title
        self._schedule()

    def reload(self):
        """ reload lyrics """
        self.manualReload = True
        path = self.getLyricPath()
        if path.exists():
            path.unlink()

        self._schedule()

    def getLyricPath(self):
        """ get lyric file path """
        return Lyric.path(self.singer, self.songName)

    def __getLyrics(self, song, manual, revision):
        """ get lyrics from local lyrics file or online source """
        # search lyrics in local cached files
        path = Lyric.path(song.singer, song.title)
        cached = cached_lyric(path)
        if cached:
            return cached

        # Let the validated library job own automatic lookups for local songs.
        if (config.get(config.autoCompleteResources) and not manual
                and not song.file.startswith('http')):
            return Lyric.new()

        # search lyrics online
        lyric = Lyric.new()
        keyWord = (song.singer or '') + ' ' + (song.title or '')
        for crawler in self.crawlers:
            if revision != self._revision:
                break
            lyric_ = Lyric.parse(crawler.getLyric(keyWord))
            if lyric_.isValid():
                lyric_.save(path)
                lyric = lyric_
                break

        return lyric
