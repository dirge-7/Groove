# coding:utf-8
from PyQt5.QtCore import QThread, pyqtSignal

from common.ai.llm_client import ModelError, requestCompletion


class AIPlaylistWorker(QThread):
    """ Send one request using a snapshot of messages and model settings. """

    succeeded = pyqtSignal(int, str)
    failed = pyqtSignal(int, str)

    def __init__(self, requestId, options, messages, parent=None):
        super().__init__(parent)
        self.requestId = requestId
        self.options = options
        self.messages = messages

    def run(self):
        try:
            content = requestCompletion(self.options, self.messages, self.isInterruptionRequested)
        except ModelError as error:
            self.failed.emit(self.requestId, str(error))
        except Exception:
            self.failed.emit(self.requestId, 'response')
        else:
            if not self.isInterruptionRequested():
                self.succeeded.emit(self.requestId, content)
        finally:
            self.options = None
            self.messages = None
