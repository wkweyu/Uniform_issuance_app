"""Private, tenant-namespaced file storage for student identity records."""

from __future__ import annotations

import os
import io
import posixpath
import re
import stat
import time
import uuid
from contextlib import contextmanager
from pathlib import Path


class PrivateStorageError(RuntimeError):
    """Raised when private file storage cannot safely complete an operation."""


class PrivateFileStorage:
    backend_name = 'abstract'
    def put(self, object_key: str, content: bytes, content_type: str) -> None:
        raise NotImplementedError

    def get(self, object_key: str) -> bytes:
        raise NotImplementedError

    def delete(self, object_key: str) -> None:
        raise NotImplementedError

    def presigned_get_url(self, object_key: str, expires_seconds: int = 300) -> str | None:
        return None


def _validate_key(object_key: str) -> str:
    key = str(object_key or '')
    if (not key or key.startswith('/') or '\\' in key or '\x00' in key
            or any(part in ('', '.', '..') for part in key.split('/'))
            or not re.fullmatch(r"schools/[1-9][0-9]*/students/[0-9a-f-]{36}/[a-z0-9_-]{1,32}", key)):
        raise PrivateStorageError('Invalid private storage object key.')
    return key


class LocalPrivateStorage(PrivateFileStorage):
    """Explicit development/test backend. Files never live beneath static/."""

    backend_name = 'local'

    def __init__(self, root: str | Path):
        self.root = Path(root).expanduser().resolve()
        if os.name == 'nt':
            self.root.mkdir(parents=True, exist_ok=True)
        else:
            self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        if os.name != 'nt':
            os.chmod(self.root, 0o700)

    def _path(self, object_key: str) -> Path:
        key = _validate_key(object_key)
        path = (self.root / Path(*key.split('/'))).resolve()
        if not path.is_relative_to(self.root):
            raise PrivateStorageError('Invalid private storage object key.')
        return path

    def put(self, object_key: str, content: bytes, content_type: str) -> None:
        path = self._path(object_key)
        if os.name == 'nt':
            path.parent.mkdir(parents=True, exist_ok=True)
        else:
            path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        temporary = path.with_name(f'.{path.name}.tmp')
        try:
            with open(temporary, 'xb') as target:
                target.write(content)
                target.flush()
                os.fsync(target.fileno())
            os.replace(temporary, path)
            if os.name != 'nt':
                os.chmod(path, 0o600)
                parent = path.parent
                while parent == self.root or self.root in parent.parents:
                    os.chmod(parent, 0o700)
                    if parent == self.root:
                        break
                    parent = parent.parent
        except Exception as exc:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass
            raise PrivateStorageError('Private file storage write failed.') from exc

    def get(self, object_key: str) -> bytes:
        path = self._path(object_key)
        try:
            return path.read_bytes()
        except OSError as exc:
            raise PrivateStorageError('Private file was not found.') from exc

    def delete(self, object_key: str) -> None:
        path = self._path(object_key)
        try:
            path.unlink(missing_ok=True)
        except OSError as exc:
            raise PrivateStorageError('Private file storage delete failed.') from exc


class S3PrivateStorage(PrivateFileStorage):
    """S3-compatible private bucket adapter, compatible with Render deployments."""

    backend_name = 's3'

    def __init__(self, *, bucket: str, region: str, endpoint_url: str | None = None,
                 access_key_id: str | None = None, secret_access_key: str | None = None,
                 session_token: str | None = None,
                 server_side_encryption: str = 'AES256', kms_key_id: str | None = None):
        if not bucket or not region:
            raise PrivateStorageError('Student S3 storage bucket and region are required.')
        try:
            import boto3
        except ImportError as exc:
            raise PrivateStorageError('S3 storage requires the boto3 package.') from exc
        self.bucket = bucket
        encryption = str(server_side_encryption or 'AES256').strip()
        if encryption not in {'AES256', 'aws:kms', 'aws:kms:dsse', 'provider-managed'}:
            raise PrivateStorageError('Unsupported student storage encryption mode.')
        if encryption == 'aws:kms' and not kms_key_id:
            raise PrivateStorageError('A KMS key ID is required for KMS-encrypted student storage.')
        self.server_side_encryption = encryption
        self.kms_key_id = kms_key_id
        self.client = boto3.client(
            's3', region_name=region, endpoint_url=endpoint_url or None,
            aws_access_key_id=access_key_id or None,
            aws_secret_access_key=secret_access_key or None,
            aws_session_token=session_token or None,
        )

    def put(self, object_key: str, content: bytes, content_type: str) -> None:
        key = _validate_key(object_key)
        try:
            params = {'Bucket': self.bucket, 'Key': key, 'Body': content, 'ContentType': content_type}
            if self.server_side_encryption != 'provider-managed':
                params['ServerSideEncryption'] = self.server_side_encryption
            if self.server_side_encryption == 'aws:kms':
                params['SSEKMSKeyId'] = self.kms_key_id
            self.client.put_object(**params)
        except Exception as exc:
            raise PrivateStorageError('Private file storage write failed.') from exc

    def get(self, object_key: str) -> bytes:
        key = _validate_key(object_key)
        try:
            response = self.client.get_object(Bucket=self.bucket, Key=key)
            with response['Body'] as body:
                return body.read()
        except Exception as exc:
            raise PrivateStorageError('Private file was not found.') from exc

    def delete(self, object_key: str) -> None:
        key = _validate_key(object_key)
        try:
            self.client.delete_object(Bucket=self.bucket, Key=key)
        except Exception as exc:
            raise PrivateStorageError('Private file storage delete failed.') from exc

    def presigned_get_url(self, object_key: str, expires_seconds: int = 300) -> str:
        key = _validate_key(object_key)
        try:
            return self.client.generate_presigned_url(
                'get_object', Params={'Bucket': self.bucket, 'Key': key},
                ExpiresIn=max(30, min(int(expires_seconds), 600)),
            )
        except Exception as exc:
            raise PrivateStorageError('Could not create a temporary private file link.') from exc


def _positive_timeout(value, name='SFTP timeout') -> float:
    try:
        timeout = float(value)
    except (TypeError, ValueError):
        raise PrivateStorageError(f'{name} must be a number between 1 and 120 seconds.') from None
    if not 1 <= timeout <= 120:
        raise PrivateStorageError(f'{name} must be a number between 1 and 120 seconds.')
    return timeout


def _validate_sftp_root(root: str) -> str:
    value = str(root or '').strip()
    if (not value.startswith('/') or '\\' in value or '\x00' in value
            or any(part in ('.', '..') for part in value.split('/'))):
        raise PrivateStorageError('Student SFTP storage root must be a safe absolute path.')
    normalized = posixpath.normpath(value)
    if normalized in {'', '/'} or normalized != value.rstrip('/'):
        raise PrivateStorageError('Student SFTP storage root must be a safe absolute path.')
    return normalized


class SFTPPrivateStorage(PrivateFileStorage):
    """Strict-host-key-verified SFTP storage for private student documents.

    Application-level path checks protect this adapter's configured root. They do not
    replace server-side account confinement: the SSH account should be restricted to
    the intended storage tree before production credentials are installed.
    """

    backend_name = 'sftp'
    _TEMP_OBJECT_RE = re.compile(r'^\.[0-9a-f]{32}\.stp-upload$')

    def __init__(self, *, host: str, port: int, username: str, root: str,
                 private_key_file: str | None = None, private_key: str | None = None,
                 private_key_passphrase: str | None = None,
                 known_hosts_file: str | None = None, known_hosts: str | None = None,
                 timeout: float = 10):
        try:
            import paramiko
        except ImportError as exc:
            raise PrivateStorageError('SFTP storage requires the paramiko package.') from exc

        host = str(host or '').strip()
        username = str(username or '').strip()
        try:
            port = int(port)
        except (TypeError, ValueError):
            raise PrivateStorageError('Student SFTP host, port and username are required.') from None
        if not host or not username or not 1 <= port <= 65535:
            raise PrivateStorageError('Student SFTP host, port and username are required.')
        if any(ord(char) < 32 or char.isspace() for char in host + username):
            raise PrivateStorageError('Student SFTP host and username contain invalid characters.')
        self.root = _validate_sftp_root(root)
        key_file = str(private_key_file or '').strip()
        key_text = str(private_key or '')
        hosts_file = str(known_hosts_file or '').strip()
        hosts_text = str(known_hosts or '').strip()
        if bool(key_file) == bool(key_text):
            raise PrivateStorageError('Configure exactly one SFTP private key file or private key value.')
        if bool(hosts_file) == bool(hosts_text):
            raise PrivateStorageError('Configure exactly one SFTP known-hosts file or known-hosts value.')
        if key_file:
            key_path = Path(key_file)
            try:
                key_stat = key_path.lstat()
            except OSError:
                raise PrivateStorageError('The configured SFTP private key file is unavailable.') from None
            if not stat.S_ISREG(key_stat.st_mode):
                raise PrivateStorageError('The configured SFTP private key file must be a regular file.')
            if os.name != 'nt' and stat.S_IMODE(key_stat.st_mode) & 0o077:
                raise PrivateStorageError('The configured SFTP private key file permissions are too open.')
        if hosts_file:
            hosts_path = Path(hosts_file)
            try:
                hosts_stat = hosts_path.lstat()
            except OSError:
                raise PrivateStorageError('The configured SFTP known-hosts file is unavailable.') from None
            if not stat.S_ISREG(hosts_stat.st_mode):
                raise PrivateStorageError('The configured SFTP known-hosts file must be a regular file.')
        self.host = host
        self.port = port
        self.username = username
        self.private_key_file = key_file or None
        self.private_key = key_text or None
        self.private_key_passphrase = private_key_passphrase or None
        self.known_hosts_file = hosts_file or None
        self.known_hosts = hosts_text or None
        self.timeout = _positive_timeout(timeout)
        self._paramiko = paramiko

        try:
            if self.private_key_file:
                self._pkey = paramiko.Ed25519Key.from_private_key_file(
                    self.private_key_file, password=self.private_key_passphrase
                )
            else:
                self._pkey = paramiko.Ed25519Key.from_private_key(
                    io.StringIO(self.private_key), password=self.private_key_passphrase
                )
        except Exception as exc:
            raise PrivateStorageError('The SFTP ED25519 private key could not be loaded.') from exc

        self._host_keys = paramiko.HostKeys()
        try:
            if self.known_hosts_file:
                self._host_keys.load(self.known_hosts_file)
            else:
                self._load_known_hosts_text(hosts_text)
        except Exception as exc:
            raise PrivateStorageError('The SFTP known-hosts configuration is invalid.') from exc
        host_token = self.host if self.port == 22 else f'[{self.host}]:{self.port}'
        known_keys = self._host_keys.lookup(host_token)
        if not known_keys:
            raise PrivateStorageError('The SFTP known-hosts configuration does not contain the configured server.')
        if 'ssh-ed25519' not in known_keys:
            raise PrivateStorageError('The SFTP known-hosts configuration must pin an ED25519 server key.')
        self._host_token = host_token
        self._server_host_key = known_keys['ssh-ed25519']

    def _load_known_hosts_text(self, text: str) -> None:
        for line_number, line in enumerate(text.splitlines(), 1):
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            entry = self._paramiko.hostkeys.HostKeyEntry.from_line(line, line_number)
            if entry is None or not entry.hostnames:
                raise ValueError('Invalid known-hosts line.')
            for hostname in entry.hostnames:
                self._host_keys.add(hostname, entry.key.get_name(), entry.key)

    @contextmanager
    def _connected(self):
        client = self._paramiko.SSHClient()
        # Use Paramiko's public HostKeys accessor instead of reaching into the
        # SSHClient's private implementation state.
        client.get_host_keys().add(self._host_token, 'ssh-ed25519', self._server_host_key)
        client.set_missing_host_key_policy(self._paramiko.RejectPolicy())
        sftp = None
        try:
            client.connect(
                hostname=self.host, port=self.port, username=self.username,
                pkey=self._pkey, timeout=self.timeout, banner_timeout=self.timeout,
                auth_timeout=self.timeout, look_for_keys=False, allow_agent=False,
            )
            sftp = client.open_sftp()
            sftp.get_channel().settimeout(self.timeout)
            yield sftp
        finally:
            if sftp is not None:
                try:
                    sftp.close()
                except Exception:
                    pass
            try:
                client.close()
            except Exception:
                pass

    def _path(self, object_key: str) -> str:
        key = _validate_key(object_key)
        path = posixpath.join(self.root, key)
        if not path.startswith(self.root.rstrip('/') + '/'):
            raise PrivateStorageError('Invalid private storage object key.')
        return path

    def _check_existing_components(self, sftp, path: str, *, allow_missing: bool = False) -> bool:
        """Reject symlinks and non-directories at every existing path component."""
        parts = [part for part in path.split('/') if part]
        current = ''
        exists = True
        for index, part in enumerate(parts):
            current += '/' + part
            try:
                attrs = sftp.lstat(current)
            except OSError as exc:
                if not isinstance(exc, FileNotFoundError) and getattr(exc, 'errno', None) != 2:
                    raise
                exists = False
                if not allow_missing:
                    raise
                continue
            mode = getattr(attrs, 'st_mode', 0)
            if stat.S_ISLNK(mode):
                raise PrivateStorageError('SFTP storage path contains a symbolic link.')
            if index < len(parts) - 1 and not stat.S_ISDIR(mode):
                raise PrivateStorageError('SFTP storage path contains a non-directory component.')
        return exists

    def _ensure_parent(self, sftp, path: str) -> None:
        root_prefix = self.root.rstrip('/')
        if not path.startswith(root_prefix + '/'):
            raise PrivateStorageError('Invalid private storage object key.')
        self._check_existing_components(sftp, self.root)
        root_attrs = sftp.lstat(self.root)
        if not stat.S_ISDIR(getattr(root_attrs, 'st_mode', 0)):
            raise PrivateStorageError('Configured SFTP storage root is not a directory.')
        relative_parent = posixpath.dirname(path)[len(root_prefix):].strip('/')
        current = root_prefix
        for part in relative_parent.split('/') if relative_parent else []:
            current = posixpath.join(current, part)
            try:
                attrs = sftp.lstat(current)
            except OSError as exc:
                if not isinstance(exc, FileNotFoundError) and getattr(exc, 'errno', None) != 2:
                    raise
                sftp.mkdir(current, mode=0o700)
                attrs = sftp.lstat(current)
            mode = getattr(attrs, 'st_mode', 0)
            if stat.S_ISLNK(mode):
                raise PrivateStorageError('SFTP storage path contains a symbolic link.')
            if not stat.S_ISDIR(mode):
                raise PrivateStorageError('SFTP storage path contains an unsafe directory component.')
            sftp.chmod(current, 0o700)

    def put(self, object_key: str, content: bytes, content_type: str) -> None:
        del content_type  # Files are delivered through authenticated application routes.
        path = self._path(object_key)
        parent = posixpath.dirname(path)
        temporary = posixpath.join(parent, f'.{uuid.uuid4().hex}.stp-upload')
        temp_created = False
        promotion_attempted = False
        try:
            with self._connected() as sftp:
                self._ensure_parent(sftp, path)
                if self._check_existing_components(sftp, path, allow_missing=True):
                    raise PrivateStorageError('The immutable SFTP object key already exists.')
                # Paramiko maps `x` to CREATE|EXCL but not WRITE. `wx` adds
                # WRITE while retaining the exclusive-create flag.
                with sftp.file(temporary, 'wx') as remote_file:
                    temp_created = True
                    remote_file.write(content)
                    remote_file.flush()
                sftp.chmod(temporary, 0o600)
                # Standard SFTP RENAME is the server-side no-replace operation.
                # Do not use posix_rename: its documented semantics overwrite an
                # existing key, and a preceding lstat cannot close the race.
                promotion_attempted = True
                sftp.rename(temporary, path)
                temp_created = False
        except Exception as exc:
            # Once RENAME was sent, a timeout/disconnect may mean the server
            # committed it but its reply was lost. Never remove either path in
            # that ambiguous state; stale temporary objects are reconciled later.
            if temp_created and not promotion_attempted:
                try:
                    with self._connected() as sftp:
                        sftp.remove(temporary)
                except Exception as cleanup_exc:
                    raise PrivateStorageError(
                        'Private SFTP upload failed and temporary-file cleanup failed.'
                    ) from cleanup_exc
            if isinstance(exc, PrivateStorageError):
                raise
            if promotion_attempted:
                raise PrivateStorageError(
                    'SFTP object promotion result is uncertain; temporary-file reconciliation is required.'
                ) from exc
            raise PrivateStorageError('Private SFTP storage write failed.') from exc

    def reconcile_stale_uploads(self, *, min_age_seconds: int = 86400,
                                max_entries: int = 500,
                                directory: str | None = None) -> int:
        """Remove only old adapter-owned upload temporaries, never object keys.

        This is an operator-invoked maintenance action. The one-day minimum age
        keeps the cleanup window far beyond the bounded SFTP operation timeout.
        Final-key orphans from an ambiguous rename must be compared with document
        metadata separately; this method deliberately never removes final keys.
        """
        try:
            age = int(min_age_seconds)
            entry_limit = int(max_entries)
        except (TypeError, ValueError):
            raise PrivateStorageError('SFTP reconciliation limits are invalid.') from None
        if age < 86400 or age > 30 * 86400 or not 1 <= entry_limit <= 1000:
            raise PrivateStorageError('SFTP reconciliation limits are outside the safe range.')

        scan_root = self.root
        if directory is not None:
            scan_root = str(directory or '').rstrip('/')
            root_prefix = self.root.rstrip('/')
            if (not scan_root.startswith(root_prefix + '/') or '\\' in scan_root
                    or '\x00' in scan_root or posixpath.normpath(scan_root) != scan_root):
                raise PrivateStorageError('SFTP reconciliation directory must be beneath the configured root.')

        removed = 0
        inspected = 0
        cutoff = time.time() - age
        try:
            with self._connected() as sftp:
                self._check_existing_components(sftp, scan_root)
                if not stat.S_ISDIR(getattr(sftp.lstat(scan_root), 'st_mode', 0)):
                    raise PrivateStorageError('SFTP reconciliation directory is not a directory.')
                pending = [scan_root]
                while pending and inspected < entry_limit:
                    directory = pending.pop()
                    self._check_existing_components(sftp, directory)
                    iterator = sftp.listdir_iter(directory, read_aheads=1)
                    try:
                        for attrs in iterator:
                            inspected += 1
                            if inspected > entry_limit:
                                break
                            name = getattr(attrs, 'filename', '')
                            if (not name or name in {'.', '..'} or '/' in name or '\\' in name
                                    or '\x00' in name):
                                continue
                            candidate = posixpath.join(directory, name)
                            mode = getattr(attrs, 'st_mode', 0)
                            if stat.S_ISLNK(mode):
                                continue
                            if stat.S_ISDIR(mode):
                                pending.append(candidate)
                                continue
                            if (stat.S_ISREG(mode) and self._TEMP_OBJECT_RE.fullmatch(name)
                                    and float(getattr(attrs, 'st_mtime', cutoff + age)) <= cutoff):
                                # Re-stat immediately before removal and refuse links;
                                # the age threshold also excludes active normal uploads.
                                current = sftp.lstat(candidate)
                                if (stat.S_ISREG(getattr(current, 'st_mode', 0))
                                        and float(getattr(current, 'st_mtime', cutoff + age)) <= cutoff):
                                    sftp.remove(candidate)
                                    removed += 1
                            if inspected >= entry_limit:
                                break
                    finally:
                        close = getattr(iterator, 'close', None)
                        if close:
                            close()
            return removed
        except PrivateStorageError:
            raise
        except Exception as exc:
            raise PrivateStorageError('SFTP temporary-file reconciliation failed.') from exc

    def get(self, object_key: str) -> bytes:
        path = self._path(object_key)
        try:
            with self._connected() as sftp:
                self._check_existing_components(sftp, path)
                attrs = sftp.lstat(path)
                if not stat.S_ISREG(getattr(attrs, 'st_mode', 0)):
                    raise PrivateStorageError('SFTP storage object is not a regular file.')
                with sftp.file(path, 'rb') as remote_file:
                    return remote_file.read()
        except PrivateStorageError:
            raise
        except Exception as exc:
            raise PrivateStorageError('Private SFTP file was not found.') from exc

    def delete(self, object_key: str) -> None:
        path = self._path(object_key)
        try:
            with self._connected() as sftp:
                exists = self._check_existing_components(sftp, path, allow_missing=True)
                if not exists:
                    return
                attrs = sftp.lstat(path)
                if not stat.S_ISREG(getattr(attrs, 'st_mode', 0)):
                    raise PrivateStorageError('SFTP storage object is not a regular file.')
                sftp.remove(path)
        except FileNotFoundError:
            return
        except PrivateStorageError:
            raise
        except Exception as exc:
            raise PrivateStorageError('Private SFTP storage delete failed.') from exc


def _storage_settings(config: dict | None):
    from flask import current_app

    values = config or current_app.config
    def setting(name, default=None):
        return values.get(name) or os.environ.get(name) or default

    backend = str(setting('STUDENT_STORAGE_BACKEND', '')).strip().lower()
    production = (
        bool(setting('RENDER'))
        or bool(setting('RENDER_SERVICE_ID'))
        or str(setting('APP_ENV', '')).lower() in {'production', 'prod', 'staging'}
        or str(setting('ENVIRONMENT', '')).lower() in {'production', 'prod', 'staging'}
        or str(setting('FLASK_ENV', '')).lower() == 'production'
    )
    if not backend:
        backend = 's3' if production else 'local'
    return values, setting, backend, production


def create_private_storage_for_backend(backend: str, *, testing: bool = False,
                                       config: dict | None = None) -> PrivateFileStorage:
    """Create a named backend, including the backend recorded on older rows."""
    _, setting, configured_backend, production = _storage_settings(config)
    backend = str(backend or configured_backend).strip().lower()
    if backend == 'local':
        if production:
            raise PrivateStorageError('Local student file storage is disabled in production.')
        if not testing and str(setting('STUDENT_STORAGE_ALLOW_LOCAL', 'true')).lower() not in {'1', 'true', 'yes'}:
            raise PrivateStorageError('Local student file storage is not enabled.')
        root = setting('STUDENT_STORAGE_LOCAL_ROOT') or Path(current_app.instance_path) / 'private_student_files'
        return LocalPrivateStorage(root)
    if backend == 's3':
        return S3PrivateStorage(
            bucket=setting('STUDENT_STORAGE_BUCKET'),
            region=setting('STUDENT_STORAGE_REGION'),
            endpoint_url=setting('STUDENT_STORAGE_ENDPOINT_URL'),
            access_key_id=setting('STUDENT_STORAGE_ACCESS_KEY_ID'),
            secret_access_key=setting('STUDENT_STORAGE_SECRET_ACCESS_KEY'),
            session_token=setting('STUDENT_STORAGE_SESSION_TOKEN'),
            server_side_encryption=setting('STUDENT_STORAGE_SSE', 'AES256'),
            kms_key_id=setting('STUDENT_STORAGE_KMS_KEY_ID'),
        )
    if backend == 'sftp':
        return SFTPPrivateStorage(
            host=setting('STUDENT_STORAGE_SFTP_HOST'),
            port=setting('STUDENT_STORAGE_SFTP_PORT', 22),
            username=setting('STUDENT_STORAGE_SFTP_USERNAME'),
            root=setting('STUDENT_STORAGE_SFTP_ROOT'),
            private_key_file=setting('STUDENT_STORAGE_SFTP_PRIVATE_KEY_FILE'),
            private_key=setting('STUDENT_STORAGE_SFTP_PRIVATE_KEY'),
            private_key_passphrase=setting('STUDENT_STORAGE_SFTP_PRIVATE_KEY_PASSPHRASE'),
            known_hosts_file=setting('STUDENT_STORAGE_SFTP_KNOWN_HOSTS_FILE'),
            known_hosts=setting('STUDENT_STORAGE_SFTP_KNOWN_HOSTS'),
            timeout=setting('STUDENT_STORAGE_SFTP_TIMEOUT_SECONDS', 10),
        )
    raise PrivateStorageError('Unsupported student file storage backend.')


def create_private_storage(*, testing: bool = False, config: dict | None = None) -> PrivateFileStorage:
    """Select storage explicitly; production never falls back to local files."""
    _, _, backend, _ = _storage_settings(config)
    return create_private_storage_for_backend(backend, testing=testing, config=config)
