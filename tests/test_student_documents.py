import io
import re
import shutil
import uuid
from pathlib import Path

import pytest
from flask import Flask
from PIL import Image

from blueprints.students.documents import StudentDocumentError, StudentDocumentService, normalize_upload
from core.private_file_storage import LocalPrivateStorage, PrivateStorageError, _validate_key, create_private_storage


@pytest.fixture
def local_tmp_path():
    path = Path(__file__).resolve().parent / f'.student-doc-test-{uuid.uuid4().hex}'
    path.mkdir()
    try:
        yield path
    finally:
        shutil.rmtree(path, ignore_errors=True)


def jpeg_bytes():
    image = Image.new('RGB', (2400, 1200), 'navy')
    target = io.BytesIO()
    image.save(target, 'JPEG')
    return target.getvalue()


def test_photo_normalization_resizes_and_removes_non_jpeg_format():
    name, payload, content_type = normalize_upload('portrait.PNG', jpeg_bytes(), is_photo=True)
    with Image.open(io.BytesIO(payload)) as image:
        assert image.format == 'JPEG'
        assert image.size == (1600, 800)
    assert name.endswith('.jpg')
    assert content_type == 'image/jpeg'


@pytest.mark.parametrize('filename,payload,is_photo', [
    ('photo.jpg', b'not an image', True),
    ('photo.pdf', b'%PDF-1.4', True),
    ('record.pdf', b'not a pdf', False),
])
def test_upload_validation_rejects_invalid_content(filename, payload, is_photo):
    with pytest.raises(StudentDocumentError):
        normalize_upload(filename, payload, is_photo=is_photo)


def test_private_storage_key_is_tenant_and_student_scoped():
    key = 'schools/3/students/01234567-89ab-cdef-0123-456789abcdef/student_photo'
    assert _validate_key(key) == key
    for unsafe in ('../secret', '/schools/3/x', 'schools/3/students/../photo',
                   'schools/3/students/01234567-89ab-cdef-0123-456789abcdef/../../x'):
        with pytest.raises(PrivateStorageError):
            _validate_key(unsafe)


def test_local_private_storage_round_trips_without_public_static_path(local_tmp_path):
    storage = LocalPrivateStorage(local_tmp_path / 'private')
    key = 'schools/3/students/01234567-89ab-cdef-0123-456789abcdef/student_photo'
    storage.put(key, b'private bytes', 'image/jpeg')
    assert storage.get(key) == b'private bytes'
    assert 'static' not in str(storage._path(key)).lower()
    storage.delete(key)
    with pytest.raises(PrivateStorageError):
        storage.get(key)


@pytest.mark.parametrize('marker,value', [('RENDER', 'true'), ('APP_ENV', 'staging'), ('ENVIRONMENT', 'production')])
def test_production_storage_never_falls_back_to_local(monkeypatch, marker, value):
    app = Flask(__name__)
    monkeypatch.delenv('RENDER', raising=False)
    monkeypatch.delenv('APP_ENV', raising=False)
    monkeypatch.delenv('ENVIRONMENT', raising=False)
    monkeypatch.setenv(marker, value)
    config = {'STUDENT_STORAGE_BACKEND': 'local', marker: True if marker == 'RENDER' else value}
    with app.app_context(), pytest.raises(PrivateStorageError, match='disabled in production'):
        create_private_storage(config=config)


class FakeCursor:
    def __init__(self):
        self.row = None
        self.lastrowid = 21
        self.calls = []

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def execute(self, query, params=()):
        self.calls.append((query, params))
        if 'SELECT AdmNo FROM studentinfo' in query:
            self.row = {'AdmNo': params[0]}
        elif 'SELECT 1 FROM student_document_categories' in query:
            self.row = {'1': 1}
        elif 'SELECT id, document_series_id, version_no, document_status' in query:
            self.row = None
        else:
            self.row = None

    def fetchone(self):
        return self.row

    def fetchall(self):
        return []


class FakeConnection:
    def __init__(self):
        self.last_cursor = FakeCursor()
        self.committed = False
        self.rolled_back = False

    def cursor(self):
        return self.last_cursor

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True


def test_photo_upload_is_school_scoped_versioned_and_committed(local_tmp_path):
    connection = FakeConnection()
    storage = LocalPrivateStorage(local_tmp_path / 'private')
    service = StudentDocumentService(connection, 3, storage=storage, config={})
    document_id = service.upload(
        admno='A-15', category_code='STUDENT_PHOTO', title='Passport photograph',
        reference=None, filename='portrait.jpg', payload=jpeg_bytes(), actor_user_id=8,
    )
    assert document_id == 21
    assert connection.committed
    student_lookup = next(params for sql, params in connection.last_cursor.calls
                          if 'SELECT AdmNo FROM studentinfo' in sql)
    assert student_lookup == ('A-15', 3)
    insert = next((sql, params) for sql, params in connection.last_cursor.calls
                  if 'INSERT INTO student_documents' in sql)
    assert insert[1][0] == 3
    assert insert[1][1] == 'A-15'
    assert re.fullmatch(r'[0-9a-f]{64}', insert[1][13])
    assert insert[1][8] == 'local'
    assert storage.get(insert[1][9]).startswith(b'\xff\xd8')


def test_upload_rolls_back_and_cleans_object_when_student_is_outside_school(local_tmp_path):
    connection = FakeConnection()
    connection.last_cursor.execute = lambda query, params=(): (
        connection.last_cursor.calls.append((query, params)), setattr(connection.last_cursor, 'row', None)
    )
    storage = LocalPrivateStorage(local_tmp_path / 'private')
    service = StudentDocumentService(connection, 9, storage=storage, config={})
    with pytest.raises(StudentDocumentError, match='Student not found'):
        service.upload(
            admno='A-15', category_code='STUDENT_PHOTO', title='Passport photograph',
            reference=None, filename='portrait.jpg', payload=jpeg_bytes(), actor_user_id=8,
        )
    assert connection.rolled_back
    assert not list((local_tmp_path / 'private').rglob('student_photo'))
