"""Student photo/document validation and transaction-safe metadata service."""

from __future__ import annotations

import hashlib
import io
import re
import uuid
import warnings

from PIL import Image, ImageOps, UnidentifiedImageError
from werkzeug.utils import secure_filename

from core.private_file_storage import (
    PrivateStorageError, create_private_storage, create_private_storage_for_backend,
)


DOCUMENT_PERMISSIONS = ('view', 'upload', 'replace', 'verify', 'archive', 'download')
DOCUMENT_CATEGORIES = {
    'STUDENT_PHOTO', 'BIRTH_CERTIFICATE', 'ADMISSION', 'PREVIOUS_SCHOOL',
    'TRANSFER', 'GUARDIAN_AUTHORIZATION', 'OTHER',
}
PHOTO_CATEGORY = 'STUDENT_PHOTO'
MAX_DEFAULT_BYTES = 10 * 1024 * 1024


class StudentDocumentError(ValueError):
    pass


class StudentDocumentConsistencyError(PrivateStorageError):
    """Storage/metadata work stopped in a state that needs operator attention."""


_PDF_ACTIVE_TOKENS = re.compile(
    rb"/(?:JavaScript|JS|OpenAction|AA|Launch|RichMedia|EmbeddedFiles?|Filespec|"
    rb"SubmitForm|ImportData|XFA|GoToR|Sound|Movie|3D)\b",
    re.IGNORECASE,
)


def _validate_pdf(payload: bytes) -> None:
    # Require a complete, conventional PDF envelope; a MIME or magic-byte claim alone
    # is insufficient. Object streams are rejected so active-action names cannot be
    # hidden from the conservative lexical safety scan below.
    if (not re.match(rb"\A.{0,1024}%PDF-[12]\.\d(?:\r\n|\r|\n)", payload, re.DOTALL)
            or not re.search(rb"startxref\s+\d+\s+%%EOF\s*\Z", payload)
            or re.search(rb"/ObjStm\b|/Type\s*/XRef\b", payload)
            or _PDF_ACTIVE_TOKENS.search(payload)):
        raise StudentDocumentError(
            'The PDF is incomplete or contains unsupported active content. Save a standard, non-interactive PDF and try again.'
        )


def _safe_original_filename(filename: str) -> str:
    raw = str(filename or '').replace('\\', '/').rsplit('/', 1)[-1]
    safe = secure_filename(raw)[:180]
    return safe or 'student-document'


def _max_upload_bytes(config=None) -> int:
    try:
        return max(1024, int((config or {}).get('STUDENT_FILE_MAX_BYTES', MAX_DEFAULT_BYTES)))
    except (TypeError, ValueError):
        return MAX_DEFAULT_BYTES


def normalize_upload(filename: str, payload: bytes, *, is_photo: bool = False, config=None):
    """Validate file contents and return metadata-safe bytes, MIME and name.

    Images are decoded and re-encoded, removing EXIF/GPS and other metadata.
    PDFs must have a complete conventional structure and cannot contain active
    actions. Compressed object/xref streams are rejected because this service does
    not have a full PDF parser. PDFs are delivered only as attachments.
    """
    original = _safe_original_filename(filename)
    raw = bytes(payload or b'')
    if not raw:
        raise StudentDocumentError('Select a non-empty file.')
    if len(raw) > _max_upload_bytes(config):
        raise StudentDocumentError('The selected file exceeds the configured size limit.')

    if raw.startswith(b'%PDF-'):
        if is_photo:
            raise StudentDocumentError('A passport photograph must be a supported image.')
        _validate_pdf(raw)
        return original, raw, 'application/pdf'

    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            image = Image.open(io.BytesIO(raw))
            image.verify()
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            image = Image.open(io.BytesIO(raw))
            image = ImageOps.exif_transpose(image)
            if image.width * image.height > 25_000_000:
                raise StudentDocumentError('The image dimensions exceed the supported limit.')
            image.thumbnail((1600, 2000) if is_photo else (4000, 4000), Image.Resampling.LANCZOS)
            if image.mode in ('RGBA', 'LA'):
                background = Image.new('RGB', image.size, 'white')
                background.paste(image, mask=image.getchannel('A'))
                image = background
            else:
                image = image.convert('RGB')
            output = io.BytesIO()
            image.save(output, format='JPEG', quality=88, optimize=True)
            normalized = output.getvalue()
    except StudentDocumentError:
        raise
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError,
            Image.DecompressionBombWarning) as exc:
        raise StudentDocumentError('The file content is not a supported PDF or valid image.') from exc

    stem = original.rsplit('.', 1)[0] if '.' in original else original
    normalized_name = f'{stem[:175] or "student-image"}.jpg'
    return normalized_name, normalized, 'image/jpeg'


class StudentDocumentService:
    def __init__(self, connection, school_id: int, storage=None, config=None):
        self.connection = connection
        self.school_id = int(school_id)
        self.config = config
        self.storage = storage or create_private_storage(config=config)

    def _storage_for_document(self, backend: str | None):
        backend = str(backend or self.storage.backend_name).strip().lower()
        if backend == self.storage.backend_name:
            return self.storage
        return create_private_storage_for_backend(backend, config=self.config)

    def permissions_for_user(self, user_id: int) -> set[str]:
        with self.connection.cursor() as cursor:
            cursor.execute(
                "SELECT permission_code FROM student_document_permissions "
                "WHERE school_id = %s AND user_id = %s",
                (self.school_id, int(user_id)),
            )
            return {row['permission_code'] for row in cursor.fetchall()
                    if row.get('permission_code') in DOCUMENT_PERMISSIONS}

    def get_categories(self):
        with self.connection.cursor() as cursor:
            cursor.execute(
                "SELECT category_code, display_name FROM student_document_categories "
                "WHERE school_id = %s AND is_active = 1 ORDER BY sort_order, display_name",
                (self.school_id,),
            )
            return cursor.fetchall()

    def list_documents(self, admno: str, category: str | None = None):
        sql = """SELECT d.id, d.category_code, c.display_name AS category_name, d.title,
                        d.reference, d.original_filename, d.content_type, d.file_size_bytes,
                        d.document_status, d.verification_status, d.uploaded_at,
                        d.uploaded_by, d.version_no, d.document_series_id
                 FROM student_documents d
                 JOIN student_document_categories c
                   ON c.school_id = d.school_id AND c.category_code = d.category_code
                 WHERE d.school_id = %s AND d.admno = %s
                   AND d.category_code <> %s"""
        params = [self.school_id, str(admno), PHOTO_CATEGORY]
        if category and category in DOCUMENT_CATEGORIES and category != PHOTO_CATEGORY:
            sql += " AND d.category_code = %s"
            params.append(category)
        sql += " ORDER BY d.document_series_id, d.version_no DESC, d.id DESC"
        with self.connection.cursor() as cursor:
            cursor.execute(sql, tuple(params))
            return cursor.fetchall()

    def current_photo(self, admno: str):
        with self.connection.cursor() as cursor:
            cursor.execute(
                "SELECT id, content_type FROM student_documents "
                "WHERE school_id = %s AND admno = %s AND category_code = %s "
                "AND document_status = 'ACTIVE' ORDER BY version_no DESC, id DESC LIMIT 1",
                (self.school_id, str(admno), PHOTO_CATEGORY),
            )
            return cursor.fetchone()

    def _category_exists(self, cursor, code: str) -> bool:
        cursor.execute(
            "SELECT 1 FROM student_document_categories "
            "WHERE school_id = %s AND category_code = %s AND is_active = 1 LIMIT 1",
            (self.school_id, code),
        )
        return cursor.fetchone() is not None

    def _student_for_update(self, cursor, admno: str):
        cursor.execute(
            "SELECT AdmNo FROM studentinfo WHERE AdmNo = %s AND school_id = %s FOR UPDATE",
            (str(admno), self.school_id),
        )
        if not cursor.fetchone():
            raise StudentDocumentError('Student not found in the active school.')

    def _insert_event(self, cursor, *, document_id, admno, event_type, actor_user_id,
                      previous_value=None, new_value=None, reason=None, ip_address=None):
        cursor.execute("""INSERT INTO student_document_events
            (school_id, document_id, admno, event_type, actor_user_id,
             previous_value, new_value, reason, ip_address)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            (self.school_id, document_id, str(admno), event_type, int(actor_user_id),
             previous_value, new_value, reason, ip_address))

    def upload(self, *, admno, category_code, title, reference, filename, payload,
               actor_user_id, ip_address=None, replace_document_id=None):
        category_code = str(category_code or '').strip().upper()
        if category_code not in DOCUMENT_CATEGORIES:
            raise StudentDocumentError('Select a valid document category.')
        title = str(title or '').strip()
        if not title and replace_document_id is None:
            raise StudentDocumentError('Enter a document title.')
        if len(title) > 160:
            raise StudentDocumentError('Document title must be 160 characters or fewer.')
        reference = str(reference or '').strip() or None
        if reference and len(reference) > 160:
            raise StudentDocumentError('Reference must be 160 characters or fewer.')
        safe_name, content, content_type = normalize_upload(
            filename, payload, is_photo=(category_code == PHOTO_CATEGORY), config=self.config
        )
        object_key = f'schools/{self.school_id}/students/{uuid.uuid4()}/{category_code.lower()}'
        digest = hashlib.sha256(content).hexdigest()
        uploaded_object = False
        commit_started = False
        try:
            self.storage.put(object_key, content, content_type)
            uploaded_object = True
            with self.connection.cursor() as cursor:
                self._student_for_update(cursor, admno)
                if not self._category_exists(cursor, category_code):
                    raise StudentDocumentError('The selected category is unavailable for this school.')

                old = None
                if replace_document_id is not None:
                    cursor.execute("""SELECT id, document_series_id, version_no, document_status,
                                             category_code, title, reference
                                      FROM student_documents
                                      WHERE id = %s AND school_id = %s AND admno = %s FOR UPDATE""",
                                   (int(replace_document_id), self.school_id, str(admno)))
                    old = cursor.fetchone()
                    if not old or old['document_status'] != 'ACTIVE' or old['category_code'] != category_code:
                        raise StudentDocumentError('The document to replace is no longer active.')
                    series_id = old['document_series_id']
                    version_no = int(old['version_no']) + 1
                    if not title:
                        title = old['title']
                    cursor.execute("""UPDATE student_documents SET document_status = 'REPLACED',
                                      modified_by = %s, modified_at = CURRENT_TIMESTAMP(6)
                                      WHERE id = %s AND school_id = %s AND document_status = 'ACTIVE'""",
                                   (int(actor_user_id), old['id'], self.school_id))
                elif category_code == PHOTO_CATEGORY:
                    cursor.execute("""SELECT id, document_series_id, version_no, document_status
                                      FROM student_documents
                                      WHERE school_id = %s AND admno = %s AND category_code = %s
                                        AND document_status = 'ACTIVE'
                                      ORDER BY version_no DESC, id DESC LIMIT 1 FOR UPDATE""",
                                   (self.school_id, str(admno), PHOTO_CATEGORY))
                    old = cursor.fetchone()
                    if old:
                        series_id = old['document_series_id']
                        version_no = int(old['version_no']) + 1
                        cursor.execute("""UPDATE student_documents SET document_status = 'REPLACED',
                                          modified_by = %s, modified_at = CURRENT_TIMESTAMP(6)
                                          WHERE id = %s AND school_id = %s AND document_status = 'ACTIVE'""",
                                       (int(actor_user_id), old['id'], self.school_id))
                    else:
                        series_id, version_no = str(uuid.uuid4()), 1
                else:
                    series_id, version_no = str(uuid.uuid4()), 1

                cursor.execute("""INSERT INTO student_documents
                    (school_id, admno, document_series_id, version_no, replaces_document_id,
                     category_code, title, reference, storage_backend, object_key,
                     original_filename, content_type, file_size_bytes, sha256_checksum,
                     document_status, verification_status, uploaded_by)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                            'ACTIVE', 'NOT_REVIEWED', %s)""",
                    (self.school_id, str(admno), series_id, version_no,
                     old['id'] if old else None, category_code, title, reference,
                     self.storage.backend_name,
                     object_key, safe_name, content_type, len(content), digest, int(actor_user_id)))
                document_id = cursor.lastrowid
                self._insert_event(cursor, document_id=document_id, admno=admno,
                                   event_type='REPLACED' if old else 'UPLOADED',
                                   actor_user_id=actor_user_id,
                                   previous_value=str(old['id']) if old else None,
                                   new_value=f'{version_no}:{digest}', ip_address=ip_address)
                commit_started = True
                self.connection.commit()
                return document_id
        except Exception as exc:
            self.connection.rollback()
            if uploaded_object and not commit_started:
                try:
                    self.storage.delete(object_key)
                except PrivateStorageError as cleanup_exc:
                    raise StudentDocumentConsistencyError(
                        'The document was not recorded, and temporary-file cleanup failed. Contact an administrator.'
                    ) from cleanup_exc
            if commit_started:
                raise StudentDocumentConsistencyError(
                    'The document save outcome could not be confirmed. Refresh the profile before retrying and contact an administrator if it is not listed.'
                ) from exc
            raise

    def verify(self, *, admno, document_id, verified, actor_user_id, reason=None, ip_address=None):
        status = 'VERIFIED' if verified else 'REJECTED'
        reason = str(reason or '').strip() or None
        with self.connection.cursor() as cursor:
            cursor.execute("""SELECT id, verification_status, category_code FROM student_documents
                             WHERE id = %s AND school_id = %s AND admno = %s
                               AND document_status = 'ACTIVE' FOR UPDATE""",
                           (int(document_id), self.school_id, str(admno)))
            row = cursor.fetchone()
            if not row or row['category_code'] == PHOTO_CATEGORY:
                raise StudentDocumentError('Active supporting document not found.')
            try:
                cursor.execute("""UPDATE student_documents SET verification_status = %s,
                                  verified_by = %s, verified_at = CURRENT_TIMESTAMP(6),
                                  modified_by = %s, modified_at = CURRENT_TIMESTAMP(6)
                                  WHERE id = %s AND school_id = %s""",
                               (status, int(actor_user_id), int(actor_user_id), row['id'], self.school_id))
                self._insert_event(cursor, document_id=row['id'], admno=admno,
                                   event_type='VERIFIED' if verified else 'REJECTED',
                                   actor_user_id=actor_user_id,
                                   previous_value=row['verification_status'], new_value=status,
                                   reason=reason, ip_address=ip_address)
                self.connection.commit()
            except Exception:
                self.connection.rollback()
                raise

    def archive(self, *, admno, document_id, actor_user_id, reason=None, ip_address=None):
        reason = str(reason or '').strip() or None
        with self.connection.cursor() as cursor:
            cursor.execute("""SELECT id, document_status FROM student_documents
                             WHERE id = %s AND school_id = %s AND admno = %s FOR UPDATE""",
                           (int(document_id), self.school_id, str(admno)))
            row = cursor.fetchone()
            if not row or row['document_status'] != 'ACTIVE':
                raise StudentDocumentError('Active student document not found.')
            try:
                cursor.execute("""UPDATE student_documents SET document_status = 'ARCHIVED',
                                  modified_by = %s, modified_at = CURRENT_TIMESTAMP(6)
                                  WHERE id = %s AND school_id = %s AND document_status = 'ACTIVE'""",
                               (int(actor_user_id), row['id'], self.school_id))
                self._insert_event(cursor, document_id=row['id'], admno=admno,
                                   event_type='ARCHIVED', actor_user_id=actor_user_id,
                                   previous_value='ACTIVE', new_value='ARCHIVED',
                                   reason=reason, ip_address=ip_address)
                self.connection.commit()
            except Exception:
                self.connection.rollback()
                raise

    def get_document_bytes(self, *, admno, document_id):
        with self.connection.cursor() as cursor:
            cursor.execute("""SELECT object_key, storage_backend FROM student_documents
                             WHERE id = %s AND school_id = %s AND admno = %s""",
                           (int(document_id), self.school_id, str(admno)))
            row = cursor.fetchone()
        if not row:
            raise StudentDocumentError('Student document not found.')
        return self._storage_for_document(row.get('storage_backend')).get(row['object_key'])

    def get_photo_bytes(self, *, admno):
        with self.connection.cursor() as cursor:
            cursor.execute("""SELECT id, object_key, storage_backend FROM student_documents
                             WHERE school_id = %s AND admno = %s AND category_code = %s
                               AND document_status = 'ACTIVE'
                             ORDER BY version_no DESC, id DESC LIMIT 1""",
                           (self.school_id, str(admno), PHOTO_CATEGORY))
            row = cursor.fetchone()
        if not row:
            raise StudentDocumentError('Student photograph not found.')
        return self._storage_for_document(row.get('storage_backend')).get(row['object_key'])
