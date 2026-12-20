"""Private, tenant-namespaced file storage for student identity records."""

from __future__ import annotations

import os
import re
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


def create_private_storage(*, testing: bool = False, config: dict | None = None) -> PrivateFileStorage:
    """Select storage explicitly; production never falls back to local files."""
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
    raise PrivateStorageError('Unsupported student file storage backend.')
