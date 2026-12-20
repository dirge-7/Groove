# coding:utf-8
from PyQt5.QtCore import QObject, pyqtSignal

from ..service.favorite_service import FavoriteService


class FavoriteController(QObject):
    """ Expose favorite changes to the library views. """

    changed = pyqtSignal()

    def __init__(self, db=None, parent=None):
        super().__init__(parent)
        self.favoriteService = FavoriteService(db)

    def listSongs(self, songInfos):
        return self.favoriteService.listSongs(songInfos)

    def contains(self, file):
        return self.favoriteService.contains(file)

    def setFavorite(self, file, favorite):
        if not self.favoriteService.setFavorite(file, favorite):
            return False

        self.changed.emit()
        return True

    def remove(self, songInfos):
        if not self.favoriteService.remove([song.file for song in songInfos]):
            return False

        self.changed.emit()
        return True
