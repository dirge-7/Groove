# coding:utf-8
from .dao_base import DaoBase, finishQuery


class FavoriteDao(DaoBase):
    """ Store favorite paths in insertion order. """

    table = 'tbl_favorite'

    def createTable(self):
        return self.query.exec("""
            CREATE TABLE IF NOT EXISTS tbl_favorite(
                id INTEGER PRIMARY KEY,
                file TEXT NOT NULL UNIQUE
            )
        """)

    @finishQuery
    def listFiles(self):
        if not self.query.exec("SELECT file FROM tbl_favorite ORDER BY id"):
            return None

        files = []
        while self.query.next():
            files.append(self.query.value(0))
        return files

    @finishQuery
    def contains(self, file):
        if not self.query.prepare("SELECT 1 FROM tbl_favorite WHERE file = ?"):
            return None

        self.query.addBindValue(file)
        if not self.query.exec():
            return None
        return self.query.next()

    @finishQuery
    def add(self, file):
        if not self.query.prepare("INSERT OR IGNORE INTO tbl_favorite(file) VALUES (?)"):
            return False

        self.query.addBindValue(file)
        return self.query.exec()

    @finishQuery
    def remove(self, files):
        db = self.getDatabase()
        if not db.transaction():
            return False

        if self.query.prepare("DELETE FROM tbl_favorite WHERE file = ?"):
            for file in files:
                self.query.bindValue(0, file)
                if not self.query.exec():
                    break
            else:
                if db.commit():
                    return True

        db.rollback()
        return False
