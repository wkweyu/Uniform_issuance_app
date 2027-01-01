#!/usr/bin/env python3
"""Run a synthetic, non-production SFTP storage acceptance check.

Set the STUDENT_STORAGE_SFTP_* variables, STUDENT_STORAGE_BACKEND=sftp, and
point STUDENT_STORAGE_SFTP_ROOT at a restricted staging directory ending in
`/staging`. No student or database data is read or changed.
"""

from __future__ import annotations

import hashlib
import os
import posixpath
import stat
import sys
import time
import uuid

from core.private_file_storage import (
    PrivateStorageError,
    SFTPPrivateStorage,
    create_private_storage,
)


def main() -> int:
    settings = dict(os.environ)
    if str(settings.get('STUDENT_STORAGE_BACKEND', '')).lower() != 'sftp':
        raise SystemExit('Set STUDENT_STORAGE_BACKEND=sftp.')
    root = str(settings.get('STUDENT_STORAGE_SFTP_ROOT', '')).rstrip('/')
    if not root.endswith('/staging'):
        raise SystemExit('Refusing to run unless STUDENT_STORAGE_SFTP_ROOT ends with /staging.')

    school_id = str(settings.get('SM21_SFTP_TEST_SCHOOL_ID', '999999'))
    if not school_id.isdigit() or int(school_id) < 1:
        raise SystemExit('SM21_SFTP_TEST_SCHOOL_ID must be a positive integer.')

    storage = create_private_storage(config=settings)
    if not isinstance(storage, SFTPPrivateStorage):
        raise SystemExit('SFTP backend was not selected.')
    object_key = (
        f'schools/{school_id}/students/{uuid.uuid4()}/other'
    )
    payload = f'SM2.1 staging acceptance {uuid.uuid4()}\n'.encode()
    digest = hashlib.sha256(payload).hexdigest()
    uploaded = False

    try:
        storage.put(object_key, payload, 'application/octet-stream')
        uploaded = True
        retrieved = storage.get(object_key)
        if hashlib.sha256(retrieved).hexdigest() != digest:
            raise RuntimeError('Downloaded bytes do not match the uploaded SHA256.')

        with storage._connected() as sftp:
            target = storage._path(object_key)
            attrs = sftp.lstat(target)
            if not stat.S_ISREG(attrs.st_mode) or stat.S_IMODE(attrs.st_mode) != 0o600:
                raise RuntimeError('Uploaded object does not have regular-file mode 0600.')
            directory = posixpath.dirname(target)
            while directory != storage.root:
                attrs = sftp.lstat(directory)
                if not stat.S_ISDIR(attrs.st_mode) or stat.S_IMODE(attrs.st_mode) != 0o700:
                    raise RuntimeError(f'Student storage directory is not mode 0700: {directory}')
                directory = posixpath.dirname(directory)

            temporary = posixpath.join(
                posixpath.dirname(target), f'.{uuid.uuid4().hex}.stp-upload'
            )
            with sftp.file(temporary, 'wx') as remote_file:
                remote_file.write(b'synthetic stale temporary')
                remote_file.flush()
            sftp.chmod(temporary, 0o600)
            old = int(time.time()) - 2 * 86400
            sftp.utime(temporary, (old, old))

        try:
            storage.put(object_key, b'duplicate must not overwrite', 'application/octet-stream')
        except PrivateStorageError:
            pass
        else:
            raise RuntimeError('Duplicate object key was unexpectedly accepted.')
        if storage.get(object_key) != payload:
            raise RuntimeError('Duplicate attempt changed the original object bytes.')

        removed = storage.reconcile_stale_uploads(
            directory=posixpath.dirname(target), max_entries=25
        )
        if removed < 1:
            raise RuntimeError('Stale synthetic temporary file was not reconciled.')
        with storage._connected() as sftp:
            try:
                sftp.lstat(temporary)
            except OSError:
                pass
            else:
                raise RuntimeError('Stale synthetic temporary file still exists.')

        storage.delete(object_key)
        uploaded = False
        try:
            storage.get(object_key)
        except PrivateStorageError:
            pass
        else:
            raise RuntimeError('Deleted object can still be read.')

        print('SSH authentication and pinned host-key verification: passed')
        print('Directory creation and mode 0700: passed')
        print('Upload/download SHA256 integrity: passed')
        print('Duplicate-key rejection and original-object preservation: passed')
        print('Uploaded file mode 0600: passed')
        print('Synthetic stale temporary-file cleanup: passed')
        print('Object deletion and post-delete access: passed')
        return 0
    finally:
        # Only remove the unique object after put returned successfully. If the
        # rename result is ambiguous, preserve it for normal reconciliation.
        if uploaded:
            try:
                storage.delete(object_key)
            except PrivateStorageError:
                print('Cleanup warning: the unique synthetic object requires operator cleanup.', file=sys.stderr)


if __name__ == '__main__':
    raise SystemExit(main())
