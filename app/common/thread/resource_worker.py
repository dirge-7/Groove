import logging
from collections import Counter
from threading import Event

from PyQt5.QtCore import QThread, pyqtSignal

from common.resource_completion import Cancelled, Completion


class ResourceWorker(QThread):
    progress = pyqtSignal(int, str, str)
    updated = pyqtSignal(object, str)

    def __init__(self, songs, parent=None):
        super().__init__(parent)
        self.songs = songs
        self.stop = Event()
        self.counts = Counter()
        self.failures = []

    def run(self):
        service = Completion(self.stop)
        singers = set()
        try:
            for index, song in enumerate(self.songs, 1):
                for kind, label in [('avatar', '歌手头像'), ('lyric', '歌词'), ('cover', '封面')]:
                    if kind == 'avatar':
                        if song.singer in singers:
                            continue
                        singers.add(song.singer)
                    service.client.check()
                    try:
                        status = service.complete(song, kind)
                    except Cancelled:
                        return
                    except OSError:
                        status = '文件读写失败'
                    except Exception:
                        logging.exception('Resource completion failed')
                        status = '处理异常'
                    if status == '成功':
                        self.updated.emit(song, kind)
                    elif status != '跳过':
                        name = song.singer if kind == 'avatar' else song.title
                        self.failures.append(f'{name} · {label} · {status}')
                    self.counts[status if status in ('成功', '跳过') else '失败'] += 1
                    self.progress.emit(index, label, status)
        except Cancelled:
            pass
        finally:
            service.client.session.close()
