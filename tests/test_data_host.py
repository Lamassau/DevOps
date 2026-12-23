import runpy
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

host = Path(__file__).resolve().parents[1] / 'infrastructure/host'
statements = runpy.run_path(str(host / 'databases.py'))['statements']
snapshot = runpy.run_path(str(host / 'backup.py'))['snapshot']


class HostTest(unittest.TestCase):
    def test_credentials(self):
        for engine in ['postgres', 'mariadb']:
            record = dict(engine=engine, password='A'*40)
            cmd, sql = statements('demo_api', record)
            self.assertNotIn(record['password'], ' '.join(cmd))
            self.assertIn('demo_api', sql)
            for bad in ['root', 'postgres', 'pg_test', 'a-b', "demo'"]:
                with self.assertRaises(ValueError):
                    statements(bad, record)
            with self.assertRaises(ValueError):
                statements('demo', dict(record, password="bad'"))

    def test_snapshot(self):
        with tempfile.TemporaryDirectory() as work:
            src, dst = Path(work)/'live', Path(work)/'backup'
            with self.assertRaises(sqlite3.OperationalError):
                snapshot(src, dst)
            self.assertFalse(src.exists())
            with closing(sqlite3.connect(src)) as db:
                db.execute('pragma journal_mode=wal')
                db.execute('create table demo as select 42 as value')
                db.commit()
                snapshot(src, dst)
            with closing(sqlite3.connect(dst)) as copy:
                self.assertEqual(copy.execute('select value from demo').fetchone(), (42,))
