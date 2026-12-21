import io
import os
import stat
import sys
import time
import types

import pytest

from core.private_file_storage import (
    PrivateStorageError, SFTPPrivateStorage, create_private_storage,
)


KEY = 'schools/3/students/01234567-89ab-cdef-0123-456789abcdef/student_photo'
ROOT = '/home/u80655/skooltrack_storage/staging'


class FakeHostKey:
    def get_name(self):
        return 'ssh-ed25519'


class FakeHostKeys:
    def __init__(self):
        self.entries = {}

    def add(self, hostname, keytype, key):
        self.entries.setdefault(hostname, {})[keytype] = key

    def lookup(self, hostname):
        return self.entries.get(hostname)

    def load(self, filename):
        self.add('dionysus.hostns.io', 'ssh-ed25519', FakeHostKey())


class FakeHostKeyEntry:
    @staticmethod
    def from_line(line, line_no):
        parts = line.split()
        if len(parts) < 3:
            return None
        return types.SimpleNamespace(hostnames=parts[0].split(','), key=FakeHostKey())


class FakeChannel:
    def __init__(self):
        self.timeout = None

    def settimeout(self, timeout):
        self.timeout = timeout


class FakeRemoteFile:
    def __init__(self, sftp, path, mode):
        self.sftp, self.path, self.mode = sftp, path, mode
        self.buffer = io.BytesIO()
        self.closed = False
        if 'r' in mode:
            self.buffer.write(sftp.files[path])
            self.buffer.seek(0)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, *_):
        self.closed = True
        if 'w' in self.mode or 'x' in self.mode:
            self.sftp.files[self.path] = self.buffer.getvalue()
            self.sftp.modes[self.path] = stat.S_IFREG | 0o600
            self.sftp.mtimes[self.path] = time.time()
        return False

    def write(self, data):
        if self.sftp.fail_write:
            self.buffer.write(data[:2])
            self.sftp.files[self.path] = self.buffer.getvalue()
            self.sftp.modes[self.path] = stat.S_IFREG | 0o600
            self.sftp.mtimes[self.path] = time.time()
            raise OSError('synthetic write failure')
        return self.buffer.write(data)

    def flush(self):
        return None

    def read(self):
        return self.buffer.read()


class FakeSFTP:
    def __init__(self, fail_write=False):
        self.dirs = {'/'}
        self.files = {}
        self.modes = {'/': stat.S_IFDIR | 0o700}
        self.mtimes = {'/': time.time()}
        self.fail_write = fail_write
        self.closed = False
        self.renames = []
        self.posix_renames = []
        self.open_modes = []
        self.channel = FakeChannel()
        self.removes = []
        self.race_target_on_rename = None
        self.commit_then_lose_rename_reply = False

    def _exists(self, path):
        return path in self.dirs or path in self.files or path in self.modes

    def lstat(self, path):
        if path not in self.modes:
            raise FileNotFoundError(path)
        return types.SimpleNamespace(st_mode=self.modes[path], st_mtime=self.mtimes.get(path, time.time()))

    def mkdir(self, path, mode=0o777):
        self.dirs.add(path)
        self.modes[path] = stat.S_IFDIR | mode
        self.mtimes[path] = time.time()

    def chmod(self, path, mode):
        kind = stat.S_IFDIR if path in self.dirs else stat.S_IFREG
        self.modes[path] = kind | mode

    def file(self, path, mode):
        self.open_modes.append((path, mode))
        if 'x' in mode and self._exists(path):
            raise FileExistsError(path)
        if mode == 'rb' and path not in self.files:
            raise FileNotFoundError(path)
        return FakeRemoteFile(self, path, mode)

    def posix_rename(self, old, new):
        self.posix_renames.append((old, new))
        self.renames.append(('posix', old, new))
        self.files[new] = self.files.pop(old)
        self.modes[new] = self.modes.pop(old)

    def rename(self, old, new):
        self.renames.append(('standard', old, new))
        if self.race_target_on_rename is not None:
            payload = self.race_target_on_rename
            self.files[new] = payload
            self.modes[new] = stat.S_IFREG | 0o600
            self.mtimes[new] = time.time()
            self.race_target_on_rename = None
        if new in self.files or new in self.dirs:
            raise FileExistsError(new)
        self.files[new] = self.files.pop(old)
        self.modes[new] = self.modes.pop(old)
        self.mtimes[new] = self.mtimes.pop(old, time.time())
        if self.commit_then_lose_rename_reply:
            self.commit_then_lose_rename_reply = False
            raise TimeoutError('rename reply lost after server commit')

    def listdir_iter(self, path, read_aheads=50):
        prefix = path.rstrip('/') + '/'
        found = set()
        for candidate, mode in self.modes.items():
            if candidate.startswith(prefix):
                tail = candidate[len(prefix):]
                if tail and '/' not in tail:
                    found.add(tail)
        for name in sorted(found):
            candidate = prefix + name
            yield types.SimpleNamespace(
                filename=name, st_mode=self.modes[candidate],
                st_mtime=self.mtimes.get(candidate, time.time()),
            )

    def remove(self, path):
        self.removes.append(path)
        if getattr(self, 'fail_remove', False):
            raise OSError('synthetic cleanup failure')
        self.files.pop(path, None)
        self.modes.pop(path, None)

    def get_channel(self):
        return self.channel

    def close(self):
        self.closed = True


class FakeSSHClient:
    def __init__(self, state):
        self.state = state
        self.policy = None
        self.kwargs = None
        self.closed = False
        self.host_keys = FakeHostKeys()

    def set_missing_host_key_policy(self, policy):
        self.policy = policy
        self.state['policies'].append(policy)

    def get_host_keys(self):
        return self.host_keys

    def connect(self, **kwargs):
        self.kwargs = kwargs
        self.state['connections'].append(kwargs)
        if self.state.get('connect_error'):
            raise self.state['connect_error']

    def open_sftp(self):
        return self.state['sftp']

    def close(self):
        self.closed = True
        self.state['clients_closed'] += 1


class FakeRejectPolicy:
    pass


def install_paramiko(monkeypatch, *, fail_write=False, connect_error=None):
    state = {
        'sftp': FakeSFTP(fail_write=fail_write), 'connections': [], 'policies': [],
        'clients_closed': 0, 'connect_error': connect_error, 'key_loads': [],
    }

    class FakeEd25519Key:
        @staticmethod
        def from_private_key(file_obj, password=None):
            state['key_loads'].append(('inline', password, file_obj.read()))
            return 'parsed-private-key'

        @staticmethod
        def from_private_key_file(filename, password=None):
            state['key_loads'].append(('file', password, filename))
            return 'parsed-private-key'

    module = types.SimpleNamespace(
        HostKeys=FakeHostKeys, Ed25519Key=FakeEd25519Key,
        SSHClient=lambda: FakeSSHClient(state), RejectPolicy=FakeRejectPolicy,
        hostkeys=types.SimpleNamespace(HostKeyEntry=FakeHostKeyEntry),
    )
    monkeypatch.setitem(sys.modules, 'paramiko', module)
    return state


def make_storage(**overrides):
    values = {
        'host': 'dionysus.hostns.io', 'port': 22, 'username': 'sftp_test',
        'root': ROOT, 'private_key': 'encrypted-ed25519-private-key',
        'private_key_passphrase': 'secret-passphrase',
        'known_hosts': 'dionysus.hostns.io ssh-ed25519 AAAATESTKEY', 'timeout': 8,
    }
    values.update(overrides)
    return SFTPPrivateStorage(**values)


def seed_root(sftp):
    current = ''
    for part in [p for p in ROOT.split('/') if p]:
        current += '/' + part
        sftp.mkdir(current)


def test_sftp_requires_complete_config_and_strict_known_host(monkeypatch):
    install_paramiko(monkeypatch)
    with pytest.raises(PrivateStorageError, match='known-hosts'):
        make_storage(known_hosts='other.example ssh-ed25519 AAAA')
    with pytest.raises(PrivateStorageError, match='private key'):
        make_storage(private_key='', private_key_file='')
    with pytest.raises(PrivateStorageError, match='absolute path'):
        make_storage(root='/home/u80655/../outside')
    with pytest.raises(PrivateStorageError, match='timeout'):
        make_storage(timeout=121)


def test_sftp_passes_encrypted_ed25519_key_and_rejects_unknown_host_keys(monkeypatch):
    state = install_paramiko(monkeypatch)
    storage = make_storage()
    seed_root(state['sftp'])
    storage.put(KEY, b'protected', 'application/octet-stream')
    assert state['key_loads'][0][1] == 'secret-passphrase'
    assert state['connections'][0]['pkey'] == 'parsed-private-key'
    assert state['connections'][0]['allow_agent'] is False
    assert state['connections'][0]['look_for_keys'] is False
    assert state['connections'][0]['timeout'] == 8
    assert isinstance(state['policies'][0], FakeRejectPolicy)


def test_sftp_upload_download_delete_use_private_modes_and_atomic_rename(monkeypatch):
    state = install_paramiko(monkeypatch)
    storage = make_storage()
    seed_root(state['sftp'])
    storage.put(KEY, b'private bytes', 'image/jpeg')
    assert state['sftp'].files[ROOT + '/' + KEY] == b'private bytes'
    assert state['sftp'].modes[ROOT + '/' + KEY] == stat.S_IFREG | 0o600
    assert state['sftp'].renames[0][0] == 'standard'
    assert state['sftp'].open_modes[0][1] == 'wx'
    assert not any(path.endswith('.tmp') for path in state['sftp'].files)
    assert storage.get(KEY) == b'private bytes'
    storage.delete(KEY)
    assert ROOT + '/' + KEY not in state['sftp'].files
    assert state['sftp'].channel.timeout == 8
    assert state['clients_closed'] == 3


def test_sftp_delete_of_missing_object_is_idempotent(monkeypatch):
    state = install_paramiko(monkeypatch)
    storage = make_storage()
    seed_root(state['sftp'])
    storage.delete(KEY)
    assert not state['sftp'].removes


def test_sftp_creates_school_directories_as_700(monkeypatch):
    state = install_paramiko(monkeypatch)
    storage = make_storage()
    seed_root(state['sftp'])
    storage.put(KEY, b'x', 'application/octet-stream')
    assert state['sftp'].modes[ROOT + '/schools'] == stat.S_IFDIR | 0o700
    assert state['sftp'].modes[ROOT + '/schools/3/students'] == stat.S_IFDIR | 0o700


def test_sftp_rejects_remote_symlink_and_does_not_follow_it(monkeypatch):
    state = install_paramiko(monkeypatch)
    storage = make_storage()
    seed_root(state['sftp'])
    link = ROOT + '/schools'
    state['sftp'].modes[link] = stat.S_IFLNK | 0o777
    with pytest.raises(PrivateStorageError, match='symbolic link'):
        storage.put(KEY, b'x', 'application/octet-stream')


def test_sftp_rejects_traversal_before_opening_connection(monkeypatch):
    state = install_paramiko(monkeypatch)
    storage = make_storage()
    with pytest.raises(PrivateStorageError, match='Invalid private storage object key'):
        storage.get('../secret')
    assert not state['connections']


def test_sftp_timeout_and_connection_failures_are_wrapped_and_closed(monkeypatch):
    state = install_paramiko(monkeypatch, connect_error=TimeoutError('timeout'))
    storage = make_storage()
    with pytest.raises(PrivateStorageError, match='write failed'):
        storage.put(KEY, b'x', 'application/octet-stream')
    assert state['clients_closed'] == 1


def test_sftp_failed_upload_cleans_temporary_file(monkeypatch):
    state = install_paramiko(monkeypatch, fail_write=True)
    storage = make_storage()
    seed_root(state['sftp'])
    with pytest.raises(PrivateStorageError, match='write failed'):
        storage.put(KEY, b'partial payload', 'application/octet-stream')
    assert state['sftp'].removes
    assert not state['sftp'].files


def test_sftp_reports_temporary_cleanup_failure(monkeypatch):
    state = install_paramiko(monkeypatch, fail_write=True)
    state['sftp'].fail_remove = True
    storage = make_storage()
    seed_root(state['sftp'])
    with pytest.raises(PrivateStorageError, match='cleanup failed'):
        storage.put(KEY, b'partial payload', 'application/octet-stream')


def test_sftp_uses_no_replace_standard_rename_not_posix_extension(monkeypatch):
    state = install_paramiko(monkeypatch)
    storage = make_storage()
    seed_root(state['sftp'])
    storage.put(KEY, b'private bytes', 'application/octet-stream')
    assert state['sftp'].renames[0][0] == 'standard'
    assert state['sftp'].posix_renames == []


def test_sftp_existing_immutable_key_is_rejected_without_modification(monkeypatch):
    state = install_paramiko(monkeypatch)
    storage = make_storage()
    seed_root(state['sftp'])
    target = ROOT + '/' + KEY
    state['sftp'].files[target] = b'original document'
    state['sftp'].modes[target] = stat.S_IFREG | 0o600

    with pytest.raises(PrivateStorageError, match='immutable SFTP object key already exists'):
        storage.put(KEY, b'replacement bytes', 'application/octet-stream')

    assert state['sftp'].files[target] == b'original document'
    assert state['sftp'].renames == []


def test_sftp_duplicate_key_race_preserves_existing_document(monkeypatch):
    state = install_paramiko(monkeypatch)
    storage = make_storage()
    seed_root(state['sftp'])
    target = ROOT + '/' + KEY
    state['sftp'].race_target_on_rename = b'previous committed document'

    with pytest.raises(PrivateStorageError, match='promotion result is uncertain'):
        storage.put(KEY, b'new document bytes', 'application/octet-stream')

    assert state['sftp'].files[target] == b'previous committed document'
    assert len(state['sftp'].renames) == 1
    assert state['sftp'].renames[0][0] == 'standard'
    assert state['sftp'].removes == []


def test_sftp_ambiguous_successful_rename_keeps_committed_object(monkeypatch):
    state = install_paramiko(monkeypatch)
    storage = make_storage()
    seed_root(state['sftp'])
    target = ROOT + '/' + KEY
    state['sftp'].commit_then_lose_rename_reply = True

    with pytest.raises(PrivateStorageError, match='promotion result is uncertain'):
        storage.put(KEY, b'committed but reply lost', 'application/octet-stream')

    assert state['sftp'].files[target] == b'committed but reply lost'
    assert state['sftp'].removes == []


def test_sftp_reconciles_only_old_adapter_temporary_files(monkeypatch):
    state = install_paramiko(monkeypatch)
    storage = make_storage()
    seed_root(state['sftp'])
    parent = ROOT + '/' + posix_key_parent(KEY)
    current = ROOT
    for part in posix_key_parent(KEY).split('/'):
        current += '/' + part
        state['sftp'].mkdir(current)
    stale = parent + '/.aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa.stp-upload'
    fresh = parent + '/.bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb.stp-upload'
    committed = parent + '/student_photo'
    state['sftp'].files[stale] = b'orphan temp'
    state['sftp'].files[fresh] = b'active temp'
    state['sftp'].files[committed] = b'valid document'
    for candidate in (stale, fresh, committed):
        state['sftp'].modes[candidate] = stat.S_IFREG | 0o600
        state['sftp'].mtimes[candidate] = time.time()
    state['sftp'].mtimes[stale] -= 2 * 86400

    assert storage.reconcile_stale_uploads(directory=parent) == 1
    assert stale not in state['sftp'].files
    assert state['sftp'].files[fresh] == b'active temp'
    assert state['sftp'].files[committed] == b'valid document'

    with pytest.raises(PrivateStorageError, match='beneath the configured root'):
        storage.reconcile_stale_uploads(directory='/outside/root')


def posix_key_parent(key):
    return '/'.join(key.split('/')[:-1])


def test_storage_factory_selects_sftp_and_existing_backends_remain_available(monkeypatch):
    install_paramiko(monkeypatch)
    settings = {
        'STUDENT_STORAGE_BACKEND': 'sftp', 'STUDENT_STORAGE_SFTP_HOST': 'dionysus.hostns.io',
        'STUDENT_STORAGE_SFTP_PORT': '22', 'STUDENT_STORAGE_SFTP_USERNAME': 'sftp_test',
        'STUDENT_STORAGE_SFTP_ROOT': ROOT, 'STUDENT_STORAGE_SFTP_PRIVATE_KEY': 'test-key',
        'STUDENT_STORAGE_SFTP_PRIVATE_KEY_PASSPHRASE': 'test-pass',
        'STUDENT_STORAGE_SFTP_KNOWN_HOSTS': 'dionysus.hostns.io ssh-ed25519 AAAATESTKEY',
    }
    storage = create_private_storage(config=settings)
    assert storage.backend_name == 'sftp'
    assert storage.timeout == 10
    with pytest.raises(PrivateStorageError, match='Unsupported'):
        create_private_storage(config={'STUDENT_STORAGE_BACKEND': 'unknown'})


def test_known_hosts_secret_file_and_key_secret_file_are_supported(monkeypatch):
    state = install_paramiko(monkeypatch)
    key_file = os.path.abspath(__file__)
    known_hosts_file = key_file
    storage = make_storage(
        private_key=None, private_key_file=key_file,
        known_hosts=None, known_hosts_file=known_hosts_file,
    )
    assert storage.private_key_file == key_file
    assert state['key_loads'][0][0] == 'file'


def test_document_retrieval_uses_recorded_storage_backend_and_keeps_tenant_scope(monkeypatch):
    import blueprints.students.documents as documents

    class Cursor:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def execute(self, query, params):
            self.query, self.params = query, params

        def fetchone(self):
            return {'object_key': KEY, 'storage_backend': 'sftp'}

    class Connection:
        def cursor(self):
            self.last_cursor = Cursor()
            return self.last_cursor

    class Storage:
        backend_name = 's3'

    class HistoricalStorage:
        def __init__(self):
            self.backend_name = 'sftp'
            self.requested = None

        def get(self, object_key):
            self.requested = object_key
            return b'old backend bytes'

    historical = HistoricalStorage()
    monkeypatch.setattr(
        documents, 'create_private_storage_for_backend',
        lambda backend, config=None: historical if backend == 'sftp' else None,
    )
    connection = Connection()
    service = documents.StudentDocumentService(connection, 42, storage=Storage(), config={})
    assert service.get_document_bytes(admno='A-9', document_id=17) == b'old backend bytes'
    assert historical.requested == KEY
    assert 'school_id = %s AND admno = %s' in connection.last_cursor.query
    assert connection.last_cursor.params == (17, 42, 'A-9')
