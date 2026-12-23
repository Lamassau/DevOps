"""Run as root on a dedicated Ubuntu database host. Read a protected JSON file on stdin."""
import ipaddress
import json
import os
import re
import subprocess
import sys
from pathlib import Path


def statements(name, record):
    if not re.fullmatch('[a-z][a-z0-9_]{1,29}', name) or name in {
        'root', 'postgres', 'mysql', 'template0', 'template1', 'sys', 'information_schema', 'performance_schema'
    } or name.startswith('pg_'):
        raise ValueError('Invalid application database identifier')
    password = record['password']
    if not re.fullmatch('[a-zA-Z0-9_-]{32,128}', password):
        raise ValueError('Expected a 32-128 character base64url database password')
    if record['engine'] == 'mariadb':
        return ('mariadb', '--protocol=socket'), f"""
CREATE DATABASE IF NOT EXISTS `{name}` CHARACTER SET utf8mb4;
CREATE USER IF NOT EXISTS '{name}'@'%' IDENTIFIED BY '{password}';
GRANT ALL ON `{name}`.* TO '{name}'@'%';
"""
    if record['engine'] != 'postgres':
        raise ValueError('Expected postgres or mariadb')
    return ('runuser', '-u', 'postgres', '--', 'psql', '-X', '-v', 'ON_ERROR_STOP=1'), f"""
SELECT 'CREATE ROLE "{name}" LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD ''{password}'''
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname='{name}') \\gexec
SELECT 'CREATE DATABASE "{name}" OWNER "{name}"'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname='{name}') \\gexec
REVOKE CONNECT ON DATABASE "{name}" FROM PUBLIC;
GRANT CONNECT ON DATABASE "{name}" TO "{name}";
"""


def main():
    os.umask(0o077)
    settings = json.load(sys.stdin)
    address = ipaddress.IPv4Address(settings['address'])
    if not address.is_private or address.is_loopback:
        raise ValueError('Expected private database address')
    records = settings['databases']
    commands = [statements(k, v) for k, v in records.items()]
    if not commands:
        raise ValueError('No databases selected')
    networks = [ipaddress.IPv4Network(c) for c in settings['clients']]
    if not networks or not all(n.is_private for n in networks):
        raise ValueError('Expected private clients')
    conf = Path('/etc/mysql/mariadb.conf.d/90-groma.cnf')
    conf.write_text(f'[mysqld]\nbind-address={address}\n')
    conf.chmod(0o644)
    postgres = next(Path('/etc/postgresql').glob('*/main'))
    pgconf = postgres / 'conf.d/90-groma.conf'
    pgconf.write_text(f"listen_addresses = 'localhost,{address}'\n")
    pgconf.chmod(0o644)
    hba = postgres / 'pg_hba.conf'
    lines = [line for line in hba.read_text().splitlines() if not line.endswith('# groma')]
    for name, record in records.items():
        if record['engine'] == 'postgres':
            lines.extend(f'host {name} {name} {net} scram-sha-256 # groma' for net in networks)
    hba.write_text('\n'.join(lines)+'\n')
    subprocess.run(['systemctl', 'restart', 'mariadb', 'postgresql'], check=True)
    for cmd, sql in commands:
        result = subprocess.run(cmd, input=sql.encode(), capture_output=True)
        if result.returncode:
            raise RuntimeError('Database bootstrap failed. Inspect local database logs.')
    Path('/etc/groma/databases.json').write_text(json.dumps({k:v['engine'] for k,v in records.items()}))


if __name__ == '__main__':
    main()
