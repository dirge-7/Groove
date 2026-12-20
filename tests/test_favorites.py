import sys
import tempfile
from pathlib import Path
from unittest import TestCase

from PyQt5.QtSql import QSqlDatabase, QSqlQuery

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

from common.database.entity import SongInfo
from common.database.service.favorite_service import FavoriteService


class TestFavorites(TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.songs = [SongInfo(file=str(Path(tmp.name) / (name + '.wav')), title='Same')
                      for name in 'ABC']
        for song in self.songs:
            Path(song.file).write_bytes(b'test')
        self.db = QSqlDatabase.addDatabase('QSQLITE', self.id())
        self.addCleanup(self.closeDatabase)
        self.db.setDatabaseName(str(Path(tmp.name) / 'favorites.db'))
        self.assertTrue(self.db.open())
        self.service = FavoriteService(self.db)
        self.assertTrue(self.service.createTable())
        a, b, c = self.songs
        for song in (b, b, a, c):
            self.assertTrue(self.service.setFavorite(song.file, True))
        self.expected = [b, a, c]

    def closeDatabase(self):
        self.service = None
        self.db.close()
        self.db = None
        QSqlDatabase.removeDatabase(self.id())

    def test_unique_paths_in_insertion_order(self):
        self.assertEqual(self.service.listSongs(self.songs), self.expected)

    def test_missing_song_keeps_relation(self):
        a, b, c = self.songs
        self.assertEqual(self.service.listSongs([a, c]), [a, c])
        self.assertTrue(self.service.contains(b.file))
        self.assertEqual(self.service.listSongs(self.songs), self.expected)

    def test_reopen_database(self):
        self.service = None
        self.db.close()
        self.assertTrue(self.db.open())
        self.service = FavoriteService(self.db)
        self.assertEqual(self.service.listSongs(self.songs), self.expected)

    def test_read_only_rejection_keeps_favorites(self):
        self.assertTrue(QSqlQuery(self.db).exec('PRAGMA query_only=ON'))
        self.assertFalse(self.service.remove([song.file for song in self.songs[:2]]))
        self.assertEqual(self.service.listSongs(self.songs), self.expected)

    def test_remove_multiple_preserves_files(self):
        self.assertTrue(self.service.remove([song.file for song in self.songs[:2]]))
        self.assertEqual(self.service.listSongs(self.songs), self.songs[2:])
        for song in self.songs:
            self.assertEqual(Path(song.file).read_bytes(), b'test')
