# coding:utf-8
from ..dao.favorite_dao import FavoriteDao


class FavoriteService:
    """ Resolve saved favorites against the current local library. """

    def __init__(self, db=None):
        self.favoriteDao = FavoriteDao(db)

    def createTable(self):
        return self.favoriteDao.createTable()

    def setDatabase(self, db):
        self.favoriteDao.setDatabase(db)

    def listSongs(self, songInfos):
        files = self.favoriteDao.listFiles()
        if files is None:
            return None

        songsByFile = {song.file: song for song in songInfos}
        return [songsByFile[file] for file in files if file in songsByFile]

    def contains(self, file):
        return self.favoriteDao.contains(file)

    def setFavorite(self, file, favorite):
        if favorite:
            return self.favoriteDao.add(file)
        return self.remove([file])

    def remove(self, files):
        return self.favoriteDao.remove(files)
