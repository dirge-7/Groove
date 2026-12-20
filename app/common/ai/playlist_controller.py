# coding:utf-8
from PyQt5.QtCore import QObject, pyqtSignal

from common.thread.ai_playlist_worker import AIPlaylistWorker
from .playlist_service import prepareRequest, validateResult


class AIPlaylistController(QObject):
    """ Manage one background operation and validate its result on the GUI thread. """

    busyChanged = pyqtSignal(bool)
    previewReady = pyqtSignal(object)
    connectionReady = pyqtSignal()
    failed = pyqtSignal(bool, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.worker = None
        self.requestId = 0
        self.request = None
        self.apiKey = ''

    @property
    def busy(self):
        return self.worker is not None

    def generate(self, text, songs, limit, options):
        if self.busy:
            return
        self.request = prepareRequest(text, songs, limit, options.apiKey)
        if not self.request.candidates:
            self.request = None
            self.failed.emit(False, 'no_candidates')
            return
        self._start(options, self.request.messages)

    def testConnection(self, options):
        if self.busy:
            return
        self._start(options, [{'role': 'user', 'content': 'Reply with a JSON object: {"ok": true}'}])

    def _start(self, options, messages):
        self.requestId += 1
        self.apiKey = options.apiKey
        self.worker = AIPlaylistWorker(self.requestId, options, messages, self)
        self.worker.succeeded.connect(self._onSuccess)
        self.worker.failed.connect(self._onFailure)
        self.worker.finished.connect(self._onFinished)
        self.busyChanged.emit(True)
        self.worker.start()

    def _onSuccess(self, requestId, content):
        if requestId != self.requestId:
            return
        if self.request is None:
            self.connectionReady.emit()
            return
        preview = validateResult(content, self.request, self.apiKey)
        if preview is None:
            self.failed.emit(False, 'response')
        elif not preview.songs:
            self.failed.emit(False, 'empty')
        else:
            self.previewReady.emit(preview)

    def _onFailure(self, requestId, code):
        if requestId == self.requestId:
            self.failed.emit(self.request is None, code)

    def _onFinished(self):
        if self.sender() is not self.worker:
            return
        self.worker.deleteLater()
        self.worker = self.request = None
        self.apiKey = ''
        self.busyChanged.emit(False)

    def shutdown(self):
        self.requestId += 1
        if self.worker is not None:
            self.worker.requestInterruption()
            self.worker.wait()
