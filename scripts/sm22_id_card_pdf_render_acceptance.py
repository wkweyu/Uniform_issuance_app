"""Standalone SM2.2 card-template PDF acceptance (no Flask or database).

Run with the reviewed student_id_card_print.html copied beside this script.
The template is the application's real Jinja card template. Only its outer
base.html shell is replaced with a minimal print harness so this script never
imports or initializes the production application.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import sys
import tempfile
import traceback
import unicodedata
from datetime import date
from pathlib import Path

import fitz
import pdfplumber
import qrcode
import weasyprint
import zxingcpp
from jinja2 import ChoiceLoader, DictLoader, Environment, FileSystemLoader, select_autoescape
from PIL import Image, ImageDraw
from pypdf import PdfReader
from qrcode.image.svg import SvgPathImage


MM_TO_PT = 72.0 / 25.4
A4_PT = (210.0 * MM_TO_PT, 297.0 * MM_TO_PT)
CR80_LANDSCAPE_PT = (85.6 * MM_TO_PT, 53.98 * MM_TO_PT)
CR80_PORTRAIT_PT = (53.98 * MM_TO_PT, 85.6 * MM_TO_PT)
NAV_TERMS = ("Back to workspace", "Dashboard", "Logout", "Student Directory")
LONG_SCHOOL = "Mother Kevin School for International Learning and Community Leadership"


def fail(message: str) -> None:
    raise AssertionError(message)


def compact(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text).casefold()
    return "".join(char for char in normalized if char.isalnum())


def png_data(color: str, label: str, size: tuple[int, int] = (480, 600)) -> str:
    image = Image.new("RGB", size, color)
    draw = ImageDraw.Draw(image)
    draw.rectangle((12, 12, size[0] - 12, size[1] - 12), outline="white", width=12)
    draw.text((28, size[1] // 2), label, fill="white", stroke_width=1)
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    import base64
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def qr_data(url: str) -> str:
    import base64
    output = io.BytesIO()
    qrcode.make(url, image_factory=SvgPathImage, box_size=4, border=2).save(output)
    return "data:image/svg+xml;base64," + base64.b64encode(output.getvalue()).decode("ascii")


def render_template(template_path: Path, orientation: str, records: list[dict], *, single: bool) -> str:
    # The actual card template extends base.html. A minimal base shell keeps
    # this harness independent of Flask globals, auth, config and DB startup.
    minimal_base = """<!doctype html><html><head><meta charset='utf-8'><title>{% block title %}Synthetic cards{% endblock %}</title></head><body>{% block content %}{% endblock %}</body></html>"""
    env = Environment(
        loader=ChoiceLoader([DictLoader({"base.html": minimal_base}),
                             FileSystemLoader(str(template_path.parent))]),
        autoescape=select_autoescape(["html", "xml"]),
    )
    env.globals["url_for"] = lambda endpoint, **kwargs: "/synthetic/" + endpoint.replace(".", "/")
    env.globals["csrf_token"] = lambda: "synthetic-csrf-token"
    config = {"orientation": orientation, "primary_color": "#1e40af",
              "secondary_color": "#6d28d9", "footer_text": "Synthetic acceptance • confidential"}
    branding = {"school_name": LONG_SCHOOL, "phone": "+254700000000", "email": "synthetic@example.invalid"}
    context = {
        "school": {"school_name": LONG_SCHOOL}, "config": config, "branding": branding,
        "logo_data": records[0]["logo_data"], "card_records": records,
        "single_card": single, "card_permissions": set(), "student_id_cards": [],
    }
    if single:
        context.update({"student": records[0]["student"], "card": records[0]["card"]})
    return env.get_template(template_path.name).render(**context)


def render_pdf(html: str, path: Path, template_path: Path) -> None:
    # Same production renderer call used by print_student_id_cards().
    payload = weasyprint.HTML(string=html, base_url=str(template_path.parent.parent)).write_pdf()
    path.write_bytes(payload)


def assert_pdf(path: Path, expected_pt: tuple[float, float], expected_pages: int,
               expected_names: list[str], orientation: str | None = None) -> dict:
    reader = PdfReader(str(path))
    if len(reader.pages) != expected_pages:
        fail(f"{path.name}: expected {expected_pages} pages, got {len(reader.pages)}")
    page_dims = []
    all_text = "\n".join(page.extract_text() or "" for page in reader.pages)
    for i, page in enumerate(reader.pages, 1):
        width, height = float(page.mediabox.width), float(page.mediabox.height)
        if abs(width - expected_pt[0]) > 1.0 or abs(height - expected_pt[1]) > 1.0:
            fail(f"{path.name}: page {i} dimensions {width:.2f}x{height:.2f}pt; expected {expected_pt}")
        page_dims.append([round(width, 2), round(height, 2)])
        if len(page.images) < 2:
            fail(f"{path.name}: page {i} is missing an embedded logo or student photograph")
    text_compact = compact(all_text)
    for name in expected_names:
        if compact(name) not in text_compact:
            fail(f"{path.name}: missing or clipped required student name {name!r}")
    if compact(LONG_SCHOOL) not in text_compact:
        fail(f"{path.name}: missing or clipped school branding")
    for term in NAV_TERMS:
        if compact(term) in text_compact:
            fail(f"{path.name}: unexpected navigation text {term!r} is printed")

    with pdfplumber.open(path) as pdf:
        for page_no, page in enumerate(pdf.pages, 1):
            words = page.extract_words()
            if not words:
                fail(f"{path.name}: blank page {page_no}")
            text_overlaps = []
            for left_index, left in enumerate(words):
                for right in words[left_index + 1:]:
                    overlap_w = min(left["x1"], right["x1"]) - max(left["x0"], right["x0"])
                    overlap_h = min(left["bottom"], right["bottom"]) - max(left["top"], right["top"])
                    if overlap_w > 1.0 and overlap_h > 1.0:
                        text_overlaps.append({"left": left["text"], "right": right["text"],
                                              "overlap_pt": [round(overlap_w, 2), round(overlap_h, 2)]})
            if text_overlaps:
                fail(f"{path.name}: overlapping text boxes on page {page_no}: {text_overlaps[:8]!r}")
            for word in words:
                if (word["x0"] < -0.5 or word["top"] < -0.5
                        or word["x1"] > page.width + 0.5 or word["bottom"] > page.height + 0.5):
                    fail(f"{path.name}: text outside page {page_no}: {word!r}")
            image_boxes = []
            for image in page.images:
                if image["x0"] < -0.5 or image["top"] < -0.5 or image["x1"] > page.width + 0.5 or image["bottom"] > page.height + 0.5:
                    fail(f"{path.name}: image outside page {page_no}")
                image_boxes.append((image["x0"], image["top"], image["x1"], image["bottom"]))
            if orientation and expected_pt == A4_PT:
                card_w, card_h = ((53.98, 85.6) if orientation == "portrait" else (85.6, 53.98))
                cols, per_page = ((3, 9) if orientation == "portrait" else (2, 10))
                grid_w = cols * card_w + (cols - 1) * 1.0
                left_mm = (210.0 - grid_w) / 2.0
                first_index = (page_no - 1) * per_page
                count = max(0, min(per_page, len(expected_names) - first_index))
                rows = (count + cols - 1) // cols
                boxes = []
                for row in range(rows):
                    for col in range(cols):
                        if row * cols + col >= count:
                            break
                        x0 = (left_mm + col * (card_w + 1.0)) * MM_TO_PT
                        y0 = (8.0 + row * (card_h + 1.0)) * MM_TO_PT
                        boxes.append((x0, y0, x0 + card_w * MM_TO_PT, y0 + card_h * MM_TO_PT))
                for word in words:
                    if not any(word["x0"] >= x0 - 1.5 and word["x1"] <= x1 + 1.5
                               and word["top"] >= y0 - 1.5 and word["bottom"] <= y1 + 1.5
                               for x0, y0, x1, y1 in boxes):
                        fail(f"{path.name}: text overflows card bounds on page {page_no}: {word['text']!r}")
                for slot, box in enumerate(boxes):
                    student_index = (page_no - 1) * per_page + slot
                    card_words = [word for word in words
                                  if word["x0"] >= box[0] - 1.5 and word["x1"] <= box[2] + 1.5
                                  and word["top"] >= box[1] - 1.5 and word["bottom"] <= box[3] + 1.5]
                    card_text = compact(" ".join(word["text"] for word in card_words))
                    required_card_text = (
                        expected_names[student_index], f"SYNTH-{student_index + 1:03d}",
                        "Grade 6", "Synthetic A", "01 Jan 2027", "01 Jan 2028",
                        f"SYNTH-CARD-{student_index + 1:03d}", "Active",
                        "Synthetic acceptance confidential", LONG_SCHOOL,
                    )
                    missing = [text for text in required_card_text if compact(text) not in card_text]
                    if missing:
                        fail(f"{path.name}: required card text is missing, clipped, or extracted out of order in card {student_index + 1} on page {page_no}: {missing!r}")
                for image in image_boxes:
                    if not any(image[0] >= x0 - 1.5 and image[2] <= x1 + 1.5
                               and image[1] >= y0 - 1.5 and image[3] <= y1 + 1.5
                               for x0, y0, x1, y1 in boxes):
                        fail(f"{path.name}: photograph or logo placement escapes a card on page {page_no}")
                expected_card_count = count
            else:
                expected_card_count = 1
                boxes = [(0.0, 0.0, page.width, page.height)]
                if orientation:
                    card_text = compact(" ".join(word["text"] for word in words))
                    required_card_text = (
                        expected_names[0], "SYNTH-001", "Grade 6", "Synthetic A",
                        "01 Jan 2027", "01 Jan 2028", "SYNTH-CARD-001", "Active",
                        "Synthetic acceptance confidential", LONG_SCHOOL,
                    )
                    missing = [text for text in required_card_text if compact(text) not in card_text]
                    if missing:
                        fail(f"{path.name}: required card text is missing, clipped, or extracted out of order: {missing!r}")
                    for image in image_boxes:
                        if not (image[0] >= -1.5 and image[1] >= -1.5
                                and image[2] <= page.width + 1.5 and image[3] <= page.height + 1.5):
                            fail(f"{path.name}: photograph or logo placement escapes the card")
            for word in words:
                for image in image_boxes:
                    overlap_w = min(word["x1"], image[2]) - max(word["x0"], image[0])
                    overlap_h = min(word["bottom"], image[3]) - max(word["top"], image[1])
                    if overlap_w > 1.0 and overlap_h > 1.0:
                        fail(f"{path.name}: text/image overlap on page {page_no}: {word['text']!r}")
            if len(image_boxes) < expected_card_count * 2:
                fail(f"{path.name}: expected logo and photograph placement for each card on page {page_no}; found {len(image_boxes)} images for {expected_card_count} cards")

    return {"pages": len(reader.pages), "page_dimensions_pt": page_dims,
            "page_dimensions_mm": [[round(x / MM_TO_PT, 2), round(y / MM_TO_PT, 2)] for x, y in page_dims],
            "text_characters": len(all_text), "student_names_checked": len(expected_names),
            "text_inside_page_and_card_boundaries": True,
            "photo_and_logo_placements_inside_card_bounds": True, "unexpected_navigation": False,
            "size_bytes": path.stat().st_size,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def decode_qrs(path: Path, expected_urls: set[str]) -> int:
    document = fitz.open(path)
    decoded: set[str] = set()
    for page in document:
        pix = page.get_pixmap(matrix=fitz.Matrix(3.0, 3.0), alpha=False)
        image = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        decoded.update(item.text for item in zxingcpp.read_barcodes(image) if item.text)
    missing = expected_urls - decoded
    if missing:
        fail(f"{path.name}: independently decoded {len(expected_urls) - len(missing)}/{len(expected_urls)} QR codes")
    return len(expected_urls)


def collect_diagnostics(path: Path, expected_pt: tuple[float, float], expected_pages: int,
                        expected_names: list[str], orientation: str,
                        expected_urls: set[str]) -> dict:
    """Run independent inspectors after a case failure; preserve each result."""
    result: dict[str, object] = {}

    def run(name: str, action) -> None:
        try:
            result[name] = {"status": "PASS", "result": action()}
        except Exception as exc:
            result[name] = {"status": "FAIL", "error": f"{type(exc).__name__}: {exc}",
                            "traceback": traceback.format_exc()}

    if not path.is_file():
        result["pdf_exists"] = {"status": "FAIL", "error": "Renderer produced no PDF file"}
        return result

    reader = None
    doc = None
    plumber = None
    try:
        reader = PdfReader(str(path))
        result["pypdf_dimensions_and_pagination"] = {
            "status": "PASS" if len(reader.pages) == expected_pages and all(
                abs(float(p.mediabox.width) - expected_pt[0]) <= 1.0
                and abs(float(p.mediabox.height) - expected_pt[1]) <= 1.0 for p in reader.pages) else "FAIL",
            "pages": len(reader.pages),
            "dimensions_pt": [[round(float(p.mediabox.width), 2), round(float(p.mediabox.height), 2)] for p in reader.pages],
            "expected_pages": expected_pages, "expected_dimensions_pt": list(expected_pt),
        }
        pypdf_text = "\n".join(p.extract_text() or "" for p in reader.pages)
        result["pypdf_text_completeness"] = {
            "status": "PASS" if all(compact(n) in compact(pypdf_text) for n in expected_names) else "FAIL",
            "name_matches": {n: compact(n) in compact(pypdf_text) for n in expected_names},
            "text": pypdf_text[:12000],
        }
        result["pypdf_image_object_counts"] = [len(p.images) for p in reader.pages]
    except Exception:
        result["pypdf"] = {"status": "FAIL", "traceback": traceback.format_exc()}
        pypdf_text = ""

    try:
        doc = fitz.open(path)
        fitz_text = "\n".join(p.get_text(sort=True) for p in doc)
        result["pymupdf_text_and_geometry"] = {
            "status": "PASS" if len(doc) == expected_pages and all(
                abs(p.rect.width - expected_pt[0]) <= 1.0 and abs(p.rect.height - expected_pt[1]) <= 1.0 for p in doc)
                and all(compact(n) in compact(fitz_text) for n in expected_names) else "FAIL",
            "pages": len(doc),
            "dimensions_pt": [[round(p.rect.width, 2), round(p.rect.height, 2)] for p in doc],
            "name_matches": {n: compact(n) in compact(fitz_text) for n in expected_names},
            "text": fitz_text[:12000],
            "word_boxes": [[(w[4], round(w[0], 1), round(w[1], 1), round(w[2], 1), round(w[3], 1))
                            for w in p.get_text("words")[:250]] for p in doc],
        }
    except Exception:
        result["pymupdf"] = {"status": "FAIL", "traceback": traceback.format_exc()}

    try:
        plumber = pdfplumber.open(path)
        pages = []
        for page in plumber.pages:
            words = page.extract_words()
            spatial = sorted(words, key=lambda w: (round(w["top"] / 2.0), w["x0"]))
            pages.append({
                "dimensions_pt": [round(page.width, 2), round(page.height, 2)],
                "word_count": len(words),
                "text_native_order": " ".join(w["text"] for w in words)[:8000],
                "text_spatial_order": " ".join(w["text"] for w in spatial)[:8000],
                "words": [{"text": w["text"], "x0": round(w["x0"], 2), "top": round(w["top"], 2),
                           "x1": round(w["x1"], 2), "bottom": round(w["bottom"], 2)} for w in spatial[:300]],
                "image_boxes": [{"x0": round(i["x0"], 2), "top": round(i["top"], 2),
                                 "x1": round(i["x1"], 2), "bottom": round(i["bottom"], 2)} for i in page.images],
            })
        result["pdfplumber_pages_and_extraction"] = {
            "status": "PASS" if len(pages) == expected_pages else "FAIL", "pages": pages,
            "name_matches_native": {n: compact(n) in compact(" ".join(p["text_native_order"] for p in pages)) for n in expected_names},
            "name_matches_spatial": {n: compact(n) in compact(" ".join(p["text_spatial_order"] for p in pages)) for n in expected_names},
        }
        result["text_image_overlap_count"] = sum(
            1 for page, plumber_page in zip(plumber.pages, pages)
            for word in page.extract_words() for image in page.images
            if min(word["x1"], image["x1"]) - max(word["x0"], image["x0"]) > 1.0
            and min(word["bottom"], image["bottom"]) - max(word["top"], image["top"]) > 1.0)
        text_overlaps = []
        for page_no, page in enumerate(plumber.pages, 1):
            words = page.extract_words()
            for left_index, left in enumerate(words):
                for right in words[left_index + 1:]:
                    overlap_w = min(left["x1"], right["x1"]) - max(left["x0"], right["x0"])
                    overlap_h = min(left["bottom"], right["bottom"]) - max(left["top"], right["top"])
                    if overlap_w > 1.0 and overlap_h > 1.0:
                        text_overlaps.append({"page": page_no, "left": left["text"],
                                              "right": right["text"],
                                              "overlap_pt": [round(overlap_w, 2), round(overlap_h, 2)]})
        result["text_text_overlap_count"] = len(text_overlaps)
        result["text_text_overlap_samples"] = text_overlaps[:50]
        if expected_pt == A4_PT:
            card_w, card_h = ((53.98, 85.6) if orientation == "portrait" else (85.6, 53.98))
            columns, per_page = ((3, 9) if orientation == "portrait" else (2, 10))
            left_mm = (210.0 - (columns * card_w + (columns - 1))) / 2.0
            boxes_by_page = []
            for page_no in range((len(expected_names) + per_page - 1) // per_page):
                count = min(per_page, len(expected_names) - page_no * per_page)
                boxes = []
                for slot in range(count):
                    row, col = divmod(slot, columns)
                    x0 = (left_mm + col * (card_w + 1.0)) * MM_TO_PT
                    y0 = (8.0 + row * (card_h + 1.0)) * MM_TO_PT
                    boxes.append((x0, y0, x0 + card_w * MM_TO_PT, y0 + card_h * MM_TO_PT))
                boxes_by_page.append(boxes)
        else:
            boxes_by_page = [[(0.0, 0.0, expected_pt[0], expected_pt[1])]]
        violations = []
        for page_no, (page, boxes) in enumerate(zip(plumber.pages, boxes_by_page), 1):
            words = page.extract_words()
            for word in words:
                if (word["x0"] < -0.5 or word["top"] < -0.5 or word["x1"] > page.width + 0.5
                        or word["bottom"] > page.height + 0.5):
                    violations.append({"page": page_no, "type": "text_outside_page", "text": word["text"]})
                if not any(word["x0"] >= b[0] - 1.5 and word["x1"] <= b[2] + 1.5
                           and word["top"] >= b[1] - 1.5 and word["bottom"] <= b[3] + 1.5 for b in boxes):
                    violations.append({"page": page_no, "type": "text_outside_card", "text": word["text"]})
            for image in page.images:
                if (image["x0"] < -0.5 or image["top"] < -0.5 or image["x1"] > page.width + 0.5
                        or image["bottom"] > page.height + 0.5):
                    violations.append({"page": page_no, "type": "image_outside_page",
                                       "box_pt": [round(image["x0"], 2), round(image["top"], 2),
                                                  round(image["x1"], 2), round(image["bottom"], 2)]})
                if not any(image["x0"] >= b[0] - 1.5 and image["x1"] <= b[2] + 1.5
                           and image["top"] >= b[1] - 1.5 and image["bottom"] <= b[3] + 1.5 for b in boxes):
                    violations.append({"page": page_no, "type": "image_outside_card",
                                       "box_pt": [round(image["x0"], 2), round(image["top"], 2),
                                                  round(image["x1"], 2), round(image["bottom"], 2)]})
        result["boundary_and_image_placement"] = {
            "status": "FAIL" if violations else "PASS",
            "violations": violations[:50],
            "total_violations": len(violations),
            "image_count_per_page": [len(page.images) for page in plumber.pages],
            "expected_cards_per_page": [len(boxes) for boxes in boxes_by_page],
        }
    except Exception:
        result["pdfplumber"] = {"status": "FAIL", "traceback": traceback.format_exc()}
    finally:
        if plumber is not None:
            plumber.close()
        if doc is not None:
            doc.close()

    run("independent_qr_decode", lambda: {"decoded": decode_qrs(path, expected_urls)})
    run("pdf_sha256", lambda: hashlib.sha256(path.read_bytes()).hexdigest())
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--template", type=Path, default=Path(__file__).with_name("student_id_card_print.html"))
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    template = args.template.resolve(strict=True)
    output = args.output_dir.resolve()
    tmp_root = Path(tempfile.gettempdir()).resolve()
    if not output.is_relative_to(tmp_root) or output == tmp_root:
        fail(f"Output must be a dedicated directory under {tmp_root}")
    output.mkdir(parents=True, exist_ok=True)
    if any(output.iterdir()):
        fail("Output directory must be fresh and empty so failed samples and reports cannot be confused with earlier runs")

    records = []
    names = []
    expected_urls = set()
    first_url = ""
    logo = png_data("#1e40af", "SYNTHETIC SCHOOL", (480, 320))
    for number in range(1, 22):
        admno = f"SYNTH-{number:03d}"
        name = ("ALEXANDRIA INTERNATIONAL LEADERSHIP "
                "STUDENT WITH A DELIBERATELY VERY LONG NAME" if number == 1 else
                f"Synthetic Student {number:02d}")
        token = f"synthetic-nonproduction-card-token-{number:03d}"
        url = f"https://synthetic-school.example/students/id-cards/verify/{token}"
        if number == 1:
            first_url = url
        names.append(name)
        expected_urls.add(url)
        student = {"AdmNo": admno, "FName": name, "MName": "", "SName": "",
                   "full_name": name, "class_name": "Grade 6", "stream": "Synthetic A",
                   "photo_data": png_data("#527a62" if number % 2 else "#795d8a", f"PHOTO {number:02d}")}
        card = {"issued_at": date(2027, 1, 1), "expires_at": date(2028, 1, 1),
                "card_serial": f"SYNTH-CARD-{number:03d}", "effective_status": "ACTIVE",
                "card_token": token, "qr_data": qr_data(url)}
        branding = {"school_name": LONG_SCHOOL, "phone": "+254700000000", "email": "synthetic@example.invalid"}
        records.append({"student": student, "card": card,
                        "config": {"footer_text": "Synthetic acceptance • confidential"},
                        "branding": branding, "logo_data": logo})

    report = {"acceptance": "SM2.2 standalone PDF rendering only",
              "synthetic_only": True, "flask_routes_exercised": False,
              "database_connected": False, "migrations_run": False,
              "production_private_storage_accessed": False,
              "runtime": {"python": sys.version.split()[0], "weasyprint": weasyprint.__version__},
              "template": str(template.name), "checks": {}, "artifacts": [], "verdict": "FAIL"}
    failures = []

    def run_case(key: str, action, diagnostic) -> None:
        try:
            report["checks"][key] = {"status": "PASS", **action()}
        except Exception as exc:
            failure = f"{key}: {type(exc).__name__}: {exc}"
            failures.append(failure)
            entry = {"status": "FAIL", "error": failure, "traceback": traceback.format_exc()}
            try:
                entry["independent_diagnostics"] = diagnostic()
            except Exception:
                entry["diagnostic_collection_error"] = traceback.format_exc()
            report["checks"][key] = entry

    def individual(orientation: str, dims: tuple[float, float]) -> dict:
        name = f"individual-cr80-{orientation}.pdf"
        path = output / name
        html = render_template(template, orientation, records[:1], single=True)
        render_pdf(html, path, template)
        result = assert_pdf(path, dims, 1, names[:1], orientation)
        result["qr_codes_decoded"] = decode_qrs(path, {first_url})
        return result

    def bulk(orientation: str) -> dict:
        name = f"bulk-a4-{orientation}-21-cards.pdf"
        path = output / name
        html = render_template(template, orientation, records, single=False)
        render_pdf(html, path, template)
        result = assert_pdf(path, A4_PT, 3, names, orientation)
        result["qr_codes_decoded"] = decode_qrs(path, expected_urls)
        return result

    def diagnose_individual(orientation: str, dims: tuple[float, float]) -> dict:
        return collect_diagnostics(output / f"individual-cr80-{orientation}.pdf", dims, 1,
                                   names[:1], orientation, {first_url})

    def diagnose_bulk(orientation: str) -> dict:
        return collect_diagnostics(output / f"bulk-a4-{orientation}-21-cards.pdf", A4_PT, 3,
                                   names, orientation, expected_urls)

    try:
        run_case("individual_cr80_landscape", lambda: individual("landscape", CR80_LANDSCAPE_PT),
                 lambda: diagnose_individual("landscape", CR80_LANDSCAPE_PT))
        run_case("individual_cr80_portrait", lambda: individual("portrait", CR80_PORTRAIT_PT),
                 lambda: diagnose_individual("portrait", CR80_PORTRAIT_PT))
        run_case("bulk_a4_landscape_three_page_batch", lambda: bulk("landscape"),
                 lambda: diagnose_bulk("landscape"))
        run_case("bulk_a4_portrait_three_page_batch", lambda: bulk("portrait"),
                 lambda: diagnose_bulk("portrait"))
        report["failures"] = failures
        report["verdict"] = "FAIL" if failures else "PASS"
    finally:
        report["artifacts"] = [
            {"name": path.name, "size_bytes": path.stat().st_size,
             "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
            for path in sorted(output.glob("*.pdf"))
        ]
        (output / "acceptance-report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0 if report["verdict"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
