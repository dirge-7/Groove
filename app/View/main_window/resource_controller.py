from PyQt5.QtCore import QObject, Qt

from common.config import config
from common.lyric import Lyric
from common.picture import Avatar, Cover
from common.signal_bus import signalBus
from common.resource_completion import cached_lyric
from common.thread.resource_worker import ResourceWorker


class ResourceController(QObject):
    """Serialize library imports and user scans on a single background worker."""
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.card = window.settingInterface.resourceScan
        self.card.contentLabel.setTextFormat(Qt.PlainText)
        self.worker = None
        self.pending = {}
        self.card.clicked.connect(self.scan)
        window.settingInterface.resourceSwitch.checkedChanged.connect(self.toggle)
        window.library.fileAdded.connect(self.imported)
        window.library.loadFromFilesFinished.connect(self.imported)
        window.library.fileRemoved.connect(self.removed)
        window.libraryThread.loadFromFilesFinished.connect(self.imported)
        self.reload()

    def reload(self):
        controller = self.window.libraryThread.library.songInfoController
        self.imported(controller.newSongInfos)
        controller.newSongInfos = []

    def removed(self, files):
        for path in files:
            self.pending.pop(path, None)

    def imported(self, songs):
        if config.get(config.autoCompleteResources):
            self.start(songs)

    def toggle(self, enabled):
        if not enabled:
            self.cancel()

    def scan(self):
        if self.worker:
            self.cancel()
        else:
            self.start(self.window.library.songInfos)

    def start(self, songs):
        for song in songs:
            if song.file and not song.file.startswith(('http:', 'https:')):
                self.pending[song.file] = song.copy()
        if self.worker:
            return
        if not self.pending:
            self.card.setContent('音乐库中没有本地歌曲')
            return
        self.worker = ResourceWorker(list(self.pending.values()), self)
        self.pending.clear()
        self.card.button.setText('中止')
        self.card.setContent(f'正在检查 {len(self.worker.songs)} 首歌曲…')
        self.card.setToolTip('')
        self.worker.progress.connect(self.progress)
        self.worker.updated.connect(self.refresh)
        self.worker.finished.connect(self.finished)
        self.worker.start()

    def progress(self, index, label, status):
        if self.worker and not self.worker.stop.is_set():
            self.card.setContent(f'{index}/{len(self.worker.songs)} 首 · {label} · {status}')

    def cancel(self):
        self.pending.clear()
        if self.worker:
            self.worker.stop.set()
            self.card.button.setEnabled(False)
            self.card.setContent('正在中止，等待当前请求结束…')

    def shutdown(self):
        self.cancel()
        if self.worker:
            self.worker.wait()

    def finished(self):
        worker = self.worker
        counts = worker.counts
        summary = '已中止' if worker.stop.is_set() else '已完成'
        summary += f" · 成功 {counts['成功']} 项 · 失败 {counts['失败']} 项 · 跳过 {counts['跳过']} 项"
        if worker.failures:
            summary += ' · 悬停查看原因'
        self.card.setToolTip('\n'.join(worker.failures[:30]))
        self.card.setContent(summary)
        self.card.button.setEnabled(True)
        self.card.button.setText('重新扫描' if worker.failures else '联网扫描')
        self.worker = None
        worker.deleteLater()
        if self.pending:
            self.start([])

    def refresh(self, song, kind):
        window = self.window
        if kind == 'avatar':
            signalBus.downloadAvatarFinished.emit(song.singer, Avatar(song.singer).path())
            return
        cover = Cover(song.singer, song.album)
        if kind == 'cover':
            for card in window.myMusicInterface.albumCardView.albumCards:
                if (card.singer, card.album) == (song.singer, song.album):
                    card.updateAlbumCover(cover.path())
        index = window.mediaPlaylist.currentIndex()
        playlist = window.mediaPlaylist.playlist
        if not 0 <= index < len(playlist):
            return
        current = playlist[index]
        playing = window.playingInterface
        if kind == 'lyric':
            if current.file == song.file:
                lyric = cached_lyric(Lyric.path(song.singer, song.title))
                if lyric:
                    playing.setLyric(lyric)
        elif (current.singer, current.album) == (song.singer, song.album):
            window.playBar.updateWindow(current)
            window.systemTrayIcon.updateWindow(current)
            playing.albumCoverLabel.setCover(cover)
            playing.songInfoCardChute.cards[1].updateCard(current)
            if window.smallestPlayInterface.isVisible():
                window.smallestPlayInterface.albumCoverLabel.setCover(cover)
