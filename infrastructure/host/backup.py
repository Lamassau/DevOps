"""Root-only timer. Back up logical databases and SQLite snapshots with restic."""
import json
import os
import re
import sqlite3
import subprocess
import tempfile
from contextlib import closing
from pathlib import Path


def dump_sql(name, engine, destination):
    if not re.fullmatch('[a-z][a-z0-9_]{1,29}', name):
        raise ValueError('Bad database name')
    commands = {
        'postgres': ['runuser', '-u', 'postgres', '--', 'pg_dump', '-Fc', name],
        'mariadb': ['mariadb-dump', '--single-transaction', '--quick', '--routines', '--events', '--triggers', name]
    }
    with (destination / (name + '.dump')).open('wb') as out:
        subprocess.run(commands[engine], stdout=out, check=True)


def snapshot(source, target):
    with closing(sqlite3.connect(source.resolve().as_uri() + '?mode=ro', uri=True)) as db, closing(sqlite3.connect(target)) as copy:
        db.backup(copy)
        if copy.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
            raise RuntimeError('SQLite integrity check failed')


def main():
    os.umask(0o077)
    config = Path('/etc/groma')
    with tempfile.TemporaryDirectory(prefix='groma-') as tmp:
        target = Path(tmp)
        if (config/'databases.json').exists():
            for name, engine in json.loads((config/'databases.json').read_text()).items():
                dump_sql(name, engine, target)
        if (config/'sqlite.json').exists():
            for name, file in json.loads((config/'sqlite.json').read_text()).items():
                if not re.fullmatch('[a-z][a-z0-9_-]+', name):
                    raise ValueError('Invalid snapshot name')
                snapshot(Path(file), target/(name+'.sqlite'))
        if not any(target.iterdir()) or any(p.stat().st_size == 0 for p in target.iterdir()):
            raise RuntimeError('Refusing an empty backup')
        subprocess.run(['restic', 'backup', '--tag', 'groma', '.'], cwd=target, check=True)
    subprocess.run(['restic', 'check'], check=True)
    subprocess.run(['restic', 'forget', '--group-by', 'host,tags', '--tag', 'groma',
                    '--host', os.uname().nodename, '--keep-daily', '30', '--keep-weekly', '8'], check=True)


if __name__ == '__main__':
    main()
