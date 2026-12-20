import io
import re
import shutil
import sys
import types
import uuid
from pathlib import Path

import pytest
from flask import Flask, session
from werkzeug.exceptions import Forbidden
from PIL import Image

from blueprints.students.documents import (
    StudentDocumentConsistencyError, StudentDocumentError, StudentDocumentService, normalize_upload,
)
from core.private_file_storage import (
    LocalPrivateStorage, PrivateStorageError, S3PrivateStorage, _validate_key, create_private_storage,
)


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


def valid_pdf_bytes():
    return b'%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\nstartxref\n0\n%%EOF\n'


def test_pdf_validation_requires_complete_structure_and_rejects_active_content():
    assert normalize_upload('record.pdf', valid_pdf_bytes())[2] == 'application/pdf'
    for payload in (
        b'%PDF-1.4',
        valid_pdf_bytes().replace(b'%%EOF', b'%%EOX'),
        valid_pdf_bytes().replace(b'/Catalog', b'/Catalog /OpenAction 2 0 R'),
        valid_pdf_bytes().replace(b'/Catalog', b'/Catalog /Type /ObjStm'),
    ):
        with pytest.raises(StudentDocumentError):
            normalize_upload('record.pdf', payload)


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


class FailingCleanupStorage(LocalPrivateStorage):
    def delete(self, object_key):
        raise PrivateStorageError('cleanup failed')


def test_upload_reports_cleanup_failure_instead_of_claiming_success(local_tmp_path):
    connection = FakeConnection()
    connection.last_cursor.execute = lambda query, params=(): (
        connection.last_cursor.calls.append((query, params)), setattr(connection.last_cursor, 'row', None)
    )
    storage = FailingCleanupStorage(local_tmp_path / 'private')
    service = StudentDocumentService(connection, 9, storage=storage, config={})
    with pytest.raises(StudentDocumentConsistencyError, match='cleanup failed'):
        service.upload(
            admno='A-15', category_code='STUDENT_PHOTO', title='Passport photograph',
            reference=None, filename='portrait.jpg', payload=jpeg_bytes(), actor_user_id=8,
        )
    assert connection.rolled_back


def test_uncertain_database_commit_keeps_uploaded_object_for_consistency(local_tmp_path):
    connection = FakeConnection()
    connection.commit = lambda: (_ for _ in ()).throw(RuntimeError('commit outcome unknown'))
    storage = LocalPrivateStorage(local_tmp_path / 'private')
    service = StudentDocumentService(connection, 3, storage=storage, config={})
    with pytest.raises(StudentDocumentConsistencyError, match='outcome could not be confirmed'):
        service.upload(
            admno='A-15', category_code='STUDENT_PHOTO', title='Passport photograph',
            reference=None, filename='portrait.jpg', payload=jpeg_bytes(), actor_user_id=8,
        )
    assert connection.rolled_back
    assert list((local_tmp_path / 'private').rglob('student_photo'))


def test_s3_adapter_encryption_modes_and_object_round_trip(monkeypatch):
    calls = []
    objects = {}

    class Body(io.BytesIO):
        pass

    class Client:
        def put_object(self, **params):
            calls.append(('put', params.copy()))
            objects[params['Key']] = params['Body']

        def get_object(self, **params):
            return {'Body': Body(objects[params['Key']])}

        def delete_object(self, **params):
            calls.append(('delete', params.copy()))
            objects.pop(params['Key'], None)

    client = Client()
    monkeypatch.setitem(sys.modules, 'boto3', types.SimpleNamespace(client=lambda *a, **k: client))
    key = 'schools/3/students/01234567-89ab-cdef-0123-456789abcdef/birth_certificate'
    encrypted = S3PrivateStorage(bucket='test-private', region='test-region')
    encrypted.put(key, b'first', 'application/pdf')
    assert calls[-1][1]['ServerSideEncryption'] == 'AES256'
    assert encrypted.get(key) == b'first'
    provider_managed = S3PrivateStorage(
        bucket='test-private', region='test-region', server_side_encryption='provider-managed'
    )
    provider_managed.put(key, b'replaced', 'application/pdf')
    assert 'ServerSideEncryption' not in calls[-1][1]
    assert provider_managed.get(key) == b'replaced'
    provider_managed.delete(key)
    assert key not in objects


def test_s3_adapter_rejects_kms_without_key(monkeypatch):
    monkeypatch.setitem(sys.modules, 'boto3', types.SimpleNamespace(client=lambda *a, **k: object()))
    with pytest.raises(PrivateStorageError, match='KMS key ID'):
        S3PrivateStorage(bucket='test-private', region='test-region', server_side_encryption='aws:kms')


@pytest.mark.parametrize('permission', ['view', 'upload', 'replace', 'verify', 'archive', 'download'])
def test_each_document_action_requires_its_explicit_school_grant(monkeypatch, permission):
    import blueprints.students.routes as routes

    class GrantService:
        school_id = 17

        def permissions_for_user(self, user_id):
            return {permission}

    monkeypatch.setattr(routes, '_student_profile_has_module_access', lambda *a, **k: True)
    app = Flask(__name__)
    app.secret_key = 'test-only-session-key'
    with app.test_request_context('/'):
        session['userNo'] = 9
        session['school_id'] = 17
        routes._require_student_document_permission(GrantService(), permission)
        with pytest.raises(Forbidden):
            routes._require_student_document_permission(GrantService(), 'download' if permission != 'download' else 'view')


def test_document_lookup_is_scoped_to_school_and_student():
    connection = FakeConnection()
    connection.last_cursor.execute = lambda query, params=(): (
        connection.last_cursor.calls.append((query, params)), setattr(connection.last_cursor, 'row', None)
    )
    service = StudentDocumentService(connection, 22, storage=object(), config={})
    with pytest.raises(StudentDocumentError, match='not found'):
        service.get_document_bytes(admno='S-1', document_id=8)
    query, params = connection.last_cursor.calls[-1]
    assert 'school_id = %s AND admno = %s' in query
    assert params == (8, 22, 'S-1')


def test_private_pdf_response_is_attachment_with_security_headers():
    import blueprints.students.routes as routes

    app = Flask(__name__)
    with app.test_request_context('/'):
        response = routes._private_response(
            valid_pdf_bytes(), 'application/pdf', download_name='record.pdf', inline=False
        )
        assert response.headers['Content-Disposition'].startswith('attachment;')
        assert response.headers['X-Content-Type-Options'] == 'nosniff'
        assert response.headers['X-Download-Options'] == 'noopen'
        assert response.headers['Cache-Control'] == 'private, no-store, max-age=0'
        assert response.headers['Content-Security-Policy'] == "sandbox; default-src 'none';"
