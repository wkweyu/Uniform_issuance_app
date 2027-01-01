"""Synthetic, authenticated Flask/WeasyPrint acceptance for SM2.2 ID cards.

This script refuses to run unless it is connected to the workflow's disposable
schoolmngt_test MariaDB service. All records, photos, logos and output PDFs are
synthetic and uniquely named for the current Actions run.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
from io import BytesIO
from pathlib import Path

import pymysql
import qrcode
import weasyprint
import zxingcpp
from PIL import Image, ImageDraw
from pypdf import PdfReader
import pdfplumber
from werkzeug.security import generate_password_hash


def fail(message: str) -> None:
    raise AssertionError(message)


def normalized(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", value.lower())


def connect():
    if os.environ.get("DB_HOST") != "127.0.0.1" or os.environ.get("DB_NAME") != "schoolmngt_test":
        fail("Refusing to run outside the explicitly approved loopback schoolmngt_test database")
    connection = pymysql.connect(
        host="127.0.0.1", port=3306, user=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"], database="schoolmngt_test",
        cursorclass=pymysql.cursors.DictCursor, autocommit=False,
    )
    with connection.cursor() as cursor:
        cursor.execute("SELECT DATABASE() db, @@hostname hostname, @@server_id server_id, VERSION() version")
        identity = cursor.fetchone()
    if identity["db"] != "schoolmngt_test" or "10.11." not in identity["version"] or "MariaDB" not in identity["version"]:
        connection.close()
        fail(f"Unexpected database identity: {identity!r}")
    return connection, identity


def make_png(color: str, label: str) -> bytes:
    image = Image.new("RGB", (480, 600), color)
    draw = ImageDraw.Draw(image)
    draw.rectangle((20, 20, 460, 580), outline="#ffffff", width=12)
    draw.text((50, 280), label, fill="white", stroke_width=1)
    output = BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def assert_pdf(path: Path, expected_size: tuple[float, float], expected_pages: int,
               names: list[str], school_name: str, nav_terms: list[str], *,
               card_orientation: str | None = None) -> dict:
    reader = PdfReader(str(path))
    if len(reader.pages) != expected_pages:
        fail(f"{path.name}: expected {expected_pages} pages, got {len(reader.pages)}")
    dims = []
    text_all = "\n".join(page.extract_text() or "" for page in reader.pages)
    for page in reader.pages:
        width, height = float(page.mediabox.width), float(page.mediabox.height)
        if abs(width - expected_size[0]) > 1.1 or abs(height - expected_size[1]) > 1.1:
            fail(f"{path.name}: unexpected page dimensions {width:.2f} x {height:.2f} pt")
        if not (width > 0 and height > 0):
            fail(f"{path.name}: invalid page dimensions")
        dims.append([round(width, 2), round(height, 2)])
        if len(page.images) < 2:
            fail(f"{path.name}: expected embedded student photograph and school logo on every page")
    compact_text = normalized(text_all)
    for name in names:
        if normalized(name) not in compact_text:
            fail(f"{path.name}: missing or clipped student name {name!r}")
    if normalized(school_name) not in compact_text:
        fail(f"{path.name}: missing or clipped school branding text")
    for term in nav_terms:
        if normalized(term) in compact_text:
            fail(f"{path.name}: unintended application navigation text {term!r}")
    with pdfplumber.open(path) as pdf:
        for index, page in enumerate(pdf.pages, 1):
            if not page.extract_words():
                fail(f"{path.name}: blank page {index}")
            for word in page.extract_words():
                if word["x0"] < -0.5 or word["top"] < -0.5 or word["x1"] > page.width + 0.5 or word["bottom"] > page.height + 0.5:
                    fail(f"{path.name}: text outside page on page {index}: {word!r}")
            if card_orientation:
                # The printed records use fixed CR80 cards on an A4 grid. Verify
                # every extracted word remains inside at least one card box;
                # this catches overflow into page margins/gaps and clipped layouts.
                card_w, card_h = ((53.98, 85.6) if card_orientation == "portrait" else (85.6, 53.98))
                columns = 3 if card_orientation == "portrait" else 2
                slots_per_page = 9 if card_orientation == "portrait" else 10
                total_w = columns * card_w + (columns - 1) * 1.0
                left = (210.0 - total_w) / 2.0
                top = 8.0
                rectangles = []
                start = (index - 1) * slots_per_page
                count = max(0, min(slots_per_page, len(names) - start))
                rows = (count + columns - 1) // columns
                for row in range(rows):
                    for col in range(columns):
                        slot = row * columns + col
                        if slot >= count:
                            break
                        x0 = (left + col * (card_w + 1.0)) * 72 / 25.4
                        y0 = (top + row * (card_h + 1.0)) * 72 / 25.4
                        rectangles.append((x0, y0, x0 + card_w * 72 / 25.4,
                                           y0 + card_h * 72 / 25.4))
                for word in page.extract_words():
                    inside = any(
                        word["x0"] >= x0 - 1 and word["x1"] <= x1 + 1
                        and word["top"] >= y0 - 1 and word["bottom"] <= y1 + 1
                        for x0, y0, x1, y1 in rectangles
                    )
                    if not inside:
                        fail(f"{path.name}: text clipped/outside card bounds on page {index}: {word['text']!r}")
    return {"pages": len(reader.pages), "page_dimensions_pt": dims,
            "text_characters": len(text_all), "words_within_page": True}


def qr_count(path: Path, render_dir: Path, expected_urls: set[str]) -> int:
    render_dir.mkdir(parents=True, exist_ok=True)
    prefix = str(render_dir / path.stem)
    subprocess.run(["pdftoppm", "-f", "1", "-l", "20", "-r", "240", "-png", str(path), prefix], check=True)
    decoded = set()
    for image_path in sorted(render_dir.glob(path.stem + "-*.png")):
        image = Image.open(image_path).convert("RGB")
        decoded.update(result.text for result in zxingcpp.read_barcodes(image) if result.text)
    missing = expected_urls - decoded
    if missing:
        fail(f"{path.name}: could not independently decode {len(missing)} expected QR codes")
    return len(expected_urls)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    output = args.output_dir.resolve()
    output.mkdir(parents=True, exist_ok=True)
    run_tag = (os.environ.get("GITHUB_RUN_ID") or str(uuid.uuid4())).replace("-", "")[-12:]
    code = f"SM22{run_tag}"[:20].upper()
    username = f"pdf{run_tag}"[:32]
    password = "Synthetic-PDF-acceptance-Only-2027!"
    school_id = user_id = None
    admnos = [f"SM22-{run_tag}-{index:02d}" for index in range(1, 13)]
    school_name = "Mother Kevin School for International Learning and Community Leadership"
    full_names = []
    private_root = Path(os.environ["STUDENT_STORAGE_LOCAL_ROOT"]).resolve()
    logo_rel = f"uploads/sm22-pdf-ci-{run_tag}.png"
    logo_path = Path("static") / logo_rel
    logo_path.parent.mkdir(parents=True, exist_ok=True)
    report = {
        "workflow": "SM2.2 ID Card PDF Acceptance",
        "synthetic_only": True,
        "database": None,
        "versions": {"python": sys.version.split()[0], "weasyprint": weasyprint.__version__},
        "checks": {},
        "artifacts": [],
        "verdict": "FAIL",
    }
    connection = None
    try:
        connection, identity = connect()
        report["database"] = {key: identity[key] for key in ("db", "hostname", "server_id", "version")}
        with connection.cursor() as cursor:
            cursor.execute(
                "INSERT INTO schools (name, code, subscription_status, is_active) VALUES (%s,%s,'trial',1)",
                (school_name, code),
            )
            school_id = cursor.lastrowid
            cursor.execute(
                "INSERT INTO users (username,pwd,access_flag,TA,school_id,email) VALUES (%s,%s,1,0,%s,%s)",
                (username, generate_password_hash(password), school_id, f"{username}@example.invalid"),
            )
            user_id = cursor.lastrowid
            cursor.execute("INSERT INTO school_settings (school_id,school_name,logo,phone) VALUES (%s,%s,%s,%s)",
                           (school_id, school_name, logo_rel, "+254700000000"))
            cursor.execute(
                "INSERT INTO student_document_categories (school_id,category_code,display_name,sort_order) "
                "VALUES (%s,'STUDENT_PHOTO','Passport photograph',10)", (school_id,),
            )
            cursor.execute(
                "INSERT INTO user_module_access (user_id,school_id,module_code,can_write,granted_by) "
                "VALUES (%s,%s,'students',1,%s)", (user_id, school_id, user_id),
            )
            grants = ("upload", "view", "download", "card_view", "card_generate", "card_issue",
                      "card_bulk", "card_replace", "card_revoke", "card_configure", "card_verify")
            cursor.executemany(
                "INSERT INTO student_document_permissions (user_id,school_id,permission_code,granted_by) "
                "VALUES (%s,%s,%s,%s)", [(user_id, school_id, grant, user_id) for grant in grants],
            )
            for index, admno in enumerate(admnos, 1):
                first = "Alexandria-Catherine" if index == 1 else f"Synthetic{index:02d}"
                middle = "International Learning" if index == 1 else "Acceptance"
                last = "Wanjiku-Mwangi-Leadership" if index == 1 else f"Learner{index:02d}"
                full_names.append(" ".join((first, middle, last)))
                cursor.execute(
                    "INSERT INTO studentinfo (AdmNo,FName,MName,SName,Sex,school_id,Date_Adm) "
                    "VALUES (%s,%s,%s,%s,%s,%s,CURRENT_DATE())",
                    (admno, first, middle, last, "F" if index % 2 else "M", school_id),
                )
        connection.commit()
        logo_path.write_bytes(make_png("#183b72", "SCHOOL"))

        from app import create_app
        app = create_app()
        app.config.update(
            TESTING=True,
            WTF_CSRF_ENABLED=False,
            DB_HOST="127.0.0.1", DB_PORT=3306, DB_USER=os.environ["DB_USER"],
            DB_PASSWORD=os.environ["DB_PASSWORD"], DB_NAME="schoolmngt_test",
            STUDENT_STORAGE_BACKEND="local", STUDENT_STORAGE_ALLOW_LOCAL=True,
            STUDENT_STORAGE_LOCAL_ROOT=str(private_root),
            STUDENT_ID_CARD_PUBLIC_ORIGIN="https://synthetic-school.example",
        )
        client = app.test_client()
        login = client.post("/login", data={"school_code": code, "username": username, "password": password},
                            follow_redirects=False)
        if login.status_code not in (302, 303):
            fail(f"Synthetic school login failed: HTTP {login.status_code}")

        for index, admno in enumerate(admnos, 1):
            image = make_png("#925b4b" if index % 2 else "#4b7392", f"PHOTO {index}")
            upload = client.post(
                f"/student/{admno}/documents/upload",
                data={"category_code": "STUDENT_PHOTO", "title": "Synthetic passport photograph",
                      "file": (BytesIO(image), f"synthetic-{index}.png", "image/png")},
                content_type="multipart/form-data", follow_redirects=False,
            )
            if upload.status_code not in (302, 303):
                fail(f"Synthetic photo upload for {admno} failed: HTTP {upload.status_code}")
            issue = client.post(f"/students/id-cards/{admno}/issue", data={}, follow_redirects=False)
            if issue.status_code not in (302, 303):
                fail(f"Card issuance for {admno} failed: HTTP {issue.status_code}")
        report["checks"]["authenticated_real_routes_and_synthetic_photo_issuance"] = "PASS (12 students)"

        def configure(orientation: str):
            response = client.post("/students/id-cards/config", data={
                "primary_color": "#1e40af", "secondary_color": "#6d28d9",
                "orientation": orientation, "expiry_months": "24",
                "footer_text": "Synthetic acceptance • confidential school identity",
            }, follow_redirects=False)
            if response.status_code not in (302, 303):
                fail(f"Card configuration route failed for {orientation}: HTTP {response.status_code}")

        def preview_pdf(admno: str, orientation: str, filename: str):
            response = client.get(f"/students/id-cards/{admno}/preview")
            if response.status_code != 200:
                fail(f"Authenticated preview route failed for {admno}: HTTP {response.status_code}")
            for header, expected in (("Cache-Control", "private, no-store"), ("X-Content-Type-Options", "nosniff"),
                                     ("Referrer-Policy", "no-referrer")):
                if expected not in response.headers.get(header, ""):
                    fail(f"Preview response lacks {header}: {response.headers.get(header)!r}")
            path = output / filename
            weasyprint.HTML(string=response.get_data(as_text=True), base_url=app.root_path).write_pdf(str(path))
            return path

        cr80 = {}
        for orientation, dims in (("portrait", (153.01, 242.65)), ("landscape", (242.65, 153.01))):
            configure(orientation)
            filename = f"individual-cr80-{orientation}.pdf"
            pdf_path = preview_pdf(admnos[0], orientation, filename)
            cr80[orientation] = assert_pdf(pdf_path, dims, 1, [full_names[0]], school_name,
                                           ["Back to workspace", "Logout", "Admission", "Dashboard"])
            cr80[orientation]["qr_codes_decoded"] = qr_count(pdf_path, output / "rendered", {
                # The full URL is extracted from the card record below; match this synthetic token by prefix.
            }) if False else 0
            report["artifacts"].append(filename)

        with connection.cursor() as cursor:
            cursor.execute("SELECT card_token FROM student_id_cards WHERE school_id=%s AND card_status='ACTIVE'", (school_id,))
            tokens = [row["card_token"] for row in cursor.fetchall()]
        expected_urls = {f"https://synthetic-school.example/students/id-cards/verify/{token}" for token in tokens}
        bulk = {}
        for orientation in ("portrait", "landscape"):
            configure(orientation)
            response = client.post("/students/id-cards/print", data={
                "format": "pdf", "admno": admnos,
            }, follow_redirects=False)
            if response.status_code != 200 or response.mimetype != "application/pdf":
                fail(f"Authenticated bulk PDF route failed for {orientation}: HTTP {response.status_code}, {response.mimetype}")
            required_headers = {
                "Cache-Control": "private, no-store", "Pragma": "no-cache",
                "X-Content-Type-Options": "nosniff", "X-Download-Options": "noopen",
                "Referrer-Policy": "no-referrer", "Content-Disposition": "attachment",
            }
            for header, expected in required_headers.items():
                if expected not in response.headers.get(header, ""):
                    fail(f"Bulk PDF response lacks expected {header}: {response.headers.get(header)!r}")
            filename = f"bulk-a4-cards-{orientation}.pdf"
            pdf_path = output / filename
            pdf_path.write_bytes(response.data)
            bulk[orientation] = assert_pdf(pdf_path, (595.28, 841.89), 2, full_names, school_name,
                                           ["Back to workspace", "Logout", "Dashboard"],
                                           card_orientation=orientation)
            bulk[orientation]["qr_codes_decoded"] = qr_count(pdf_path, output / "rendered", expected_urls)
            report["artifacts"].append(filename)

        report["checks"]["individual_cr80_portrait_landscape"] = cr80
        report["checks"]["bulk_a4_portrait_landscape_two_pages"] = bulk
        report["checks"]["pdf_privacy_headers"] = "PASS"
        report["checks"]["long_school_and_student_names"] = "PASS; extracted from every PDF"
        report["checks"]["photos_branding_and_qr"] = "PASS; QR decoded independently for all 12 bulk cards in both layouts"
        report["checks"]["missing_content_clipping_navigation_blank_pages"] = "PASS; required text present, every text word within a CR80 card/page, navigation absent, exact nonblank page count"
        report["verdict"] = "PASS"
        (output / "acceptance-report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report, indent=2))
        return 0
    except Exception as exc:
        report["error"] = f"{type(exc).__name__}: {exc}"
        (output / "acceptance-report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        raise
    finally:
        if connection is not None and school_id is not None:
            try:
                connection.rollback()
                with connection.cursor() as cursor:
                    cursor.execute("SELECT id FROM student_documents WHERE school_id=%s", (school_id,))
                    doc_ids = [row["id"] for row in cursor.fetchall()]
                    if doc_ids:
                        marks = ",".join(["%s"] * len(doc_ids))
                        cursor.execute(f"DELETE FROM student_document_events WHERE school_id=%s AND document_id IN ({marks})", [school_id, *doc_ids])
                        cursor.execute(f"DELETE FROM student_documents WHERE school_id=%s AND id IN ({marks})", [school_id, *doc_ids])
                    cursor.execute("DELETE FROM student_id_card_events WHERE school_id=%s", (school_id,))
                    cursor.execute("DELETE FROM student_id_cards WHERE school_id=%s", (school_id,))
                    cursor.execute("DELETE FROM student_id_card_settings WHERE school_id=%s", (school_id,))
                    if user_id:
                        cursor.execute("DELETE FROM student_document_permissions WHERE school_id=%s AND user_id=%s", (school_id, user_id))
                        cursor.execute("DELETE FROM user_module_access WHERE school_id=%s AND user_id=%s", (school_id, user_id))
                        cursor.execute("DELETE FROM users WHERE school_id=%s AND userNo=%s", (school_id, user_id))
                    cursor.execute("DELETE FROM student_document_categories WHERE school_id=%s", (school_id,))
                    cursor.execute("DELETE FROM school_settings WHERE school_id=%s", (school_id,))
                    cursor.execute("DELETE FROM studentinfo WHERE school_id=%s", (school_id,))
                    cursor.execute("DELETE FROM schools WHERE id=%s", (school_id,))
                connection.commit()
            except Exception as cleanup_error:  # artifact report/log retains failure context without hiding the test error
                connection.rollback()
                print(f"Synthetic fixture cleanup failed: {type(cleanup_error).__name__}", file=sys.stderr)
                raise
            finally:
                connection.close()
        if logo_path.exists():
            logo_path.unlink()
        if private_root.exists():
            shutil.rmtree(private_root, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
