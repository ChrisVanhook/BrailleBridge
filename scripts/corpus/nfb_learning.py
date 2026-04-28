from __future__ import annotations

import argparse
import csv
import importlib.util
import re
import zlib
from dataclasses import asdict, dataclass
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urljoin, urlparse

from .braille import braille_ascii_to_unicode, decode_brf_bytes, normalize_brf_text
from .config import PipelineConfig
from .http_utils import HttpClient
from .io_utils import write_csv, write_text


NFB_PAGE_URL = "https://nfb.org/programs-services/braille-certification/literary-braille-transcribing"
FALLBACK_PAGE_NOTE = (
    "direct page discovery unavailable; item derived from public reference listing and may require manual URL confirmation"
)

KNOWN_DIRECT_URLS = {
    "42517frontmatterandstudytips--provisional.pdf": "https://nfb.org/images/nfb/documents/pdf/42517frontmatterandstudytips--provisional.pdf",
}

FALLBACK_PDF_LABELS = [
    "Revision Log of PDF Uploads",
    "Title Page",
    "Introductory Material",
    "Lesson 1",
    "Lesson 2",
    "Lesson 3",
    "Lesson 4",
    "Lesson 5",
    "Lesson 6",
    "Lesson 7",
    "Lesson 8",
    "Lesson 9",
    "Lesson 10",
    "Lesson 11",
    "Lesson 12",
    "Lesson 13",
    "Lesson 14",
    "Lesson 15",
    "Lesson 16",
    "Lesson 17",
    "Lesson 18",
    "Lesson 19",
    "Lesson 19 Exercise",
    "Lesson 20",
    "Appendix A",
]

FALLBACK_SUPPLEMENTAL_LABELS = [
    "Instruction Manual for Braille Transcribing – UEB Edition, 2015",
    "Drills Reproduced in Braille",
]


@dataclass
class NfbResource:
    source_id: str
    title: str
    lesson_id: str
    category: str
    file_type: str
    source_page_url: str
    resolved_url: str
    proposed_path: str
    discovery_source: str
    dry_run_status: str
    download_status: str = ""
    process_status: str = ""
    notes: str = ""
    file_size_bytes: int = 0
    local_path: str = ""

    def to_row(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class NfbPdfSegment:
    source_id: str
    lesson_id: str
    page: str
    section: str
    english_text: str
    category: str
    confidence: float
    notes: str

    def to_row(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class NfbBrfSegment:
    source_id: str
    lesson_id: str
    page: str
    section: str
    braille_ascii: str
    braille_unicode: str
    category: str
    confidence: float
    notes: str

    def to_row(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class NfbPairedExample:
    source_id: str
    lesson_id: str
    page: str
    section: str
    english_text: str
    braille_ascii: str
    braille_unicode: str
    category: str
    confidence: float
    notes: str

    def to_row(self) -> dict[str, Any]:
        return asdict(self)


class LinkParser(HTMLParser):
    def __init__(self, base_url: str) -> None:
        super().__init__()
        self.base_url = base_url
        self.capture = False
        self.current_href = ""
        self.current_text: list[str] = []
        self.links: list[tuple[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag != "a":
            return
        href = dict(attrs).get("href") or ""
        if not href:
            return
        self.capture = True
        self.current_href = urljoin(self.base_url, href)
        self.current_text = []

    def handle_data(self, data: str) -> None:
        if self.capture:
            self.current_text.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag != "a" or not self.capture:
            return
        text = " ".join("".join(self.current_text).split())
        self.links.append((text, self.current_href))
        self.capture = False
        self.current_href = ""
        self.current_text = []


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build an NFB learning-source corpus for braille validation.")
    parser.add_argument("--dry-run", action="store_true", help="Discover files and proposed output paths without downloading.")
    parser.add_argument("--download", action="store_true", help="Download discovered NFB learning-source files.")
    parser.add_argument("--process", action="store_true", help="Process local NFB PDF/BRF files into segments and paired examples.")
    parser.add_argument("--limit", type=int, default=0, help="Only process the first N discovered resources.")
    return parser.parse_args()


def repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def relative_to_repo(root: Path, path: Path) -> str:
    return path.relative_to(root).as_posix()


def slugify(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9]+", "-", value.strip().lower()).strip("-")
    return cleaned or "resource"


def infer_lesson_id(title: str) -> str:
    match = re.search(r"\blesson\s+(\d+)\b", title, re.IGNORECASE)
    if match:
        return f"lesson_{int(match.group(1)):02d}"
    match = re.search(r"\bappendix\s+([a-z])\b", title, re.IGNORECASE)
    if match:
        return f"appendix_{match.group(1).lower()}"
    if "title page" in title.lower():
        return "title_page"
    if "introductory" in title.lower():
        return "introductory_material"
    if "revision log" in title.lower():
        return "revision_log"
    if "drills reproduced in braille" in title.lower():
        return "drills_reproduced_in_braille"
    if "instruction manual" in title.lower():
        return "instruction_manual"
    return slugify(title)


def infer_category(title: str, file_type: str) -> str:
    lowered = title.lower()
    if "drill" in lowered or "exercise" in lowered:
        return "supplemental"
    if "lesson" in lowered or "appendix" in lowered or "manual" in lowered or "introductory" in lowered:
        return file_type
    return "supplemental"


def infer_extension(url: str, file_type: str) -> str:
    path = urlparse(url).path
    suffix = Path(path).suffix.lower()
    if suffix in {".pdf", ".brf"}:
        return suffix
    return ".pdf" if file_type == "pdf" else ".brf"


def classify_link(title: str, href: str) -> tuple[str, str]:
    href_lower = href.lower()
    title_lower = title.lower()
    if href_lower.endswith(".brf") or ".brf?" in href_lower or title_lower.endswith(" - brf") or "(brf" in title_lower:
        return "brf", "likely direct braille file"
    if href_lower.endswith(".pdf") or ".pdf?" in href_lower or "pdf" in title_lower:
        return "pdf", "likely direct pdf file"
    return "supplemental", "supplemental or unresolved learning material"


def proposed_output_path(config: PipelineConfig, source_id: str, file_type: str, resolved_url: str) -> Path:
    extension = infer_extension(resolved_url, file_type)
    directory = config.nfb_pdf_dir if file_type == "pdf" else config.nfb_brf_dir
    return directory / f"{source_id}{extension}"


def build_resource(
    config: PipelineConfig,
    *,
    title: str,
    resolved_url: str,
    source_page_url: str,
    discovery_source: str,
    file_type: str,
    notes: str,
) -> NfbResource:
    title = unquote(title)
    lesson_id = infer_lesson_id(title)
    source_id = slugify(title)
    proposed_path = proposed_output_path(config, source_id, file_type if file_type in {"pdf", "brf"} else "pdf", resolved_url or title)
    dry_run_status = "ready" if resolved_url else "unresolved"
    return NfbResource(
        source_id=source_id,
        title=title,
        lesson_id=lesson_id,
        category=infer_category(title, file_type),
        file_type=file_type,
        source_page_url=source_page_url,
        resolved_url=resolved_url,
        proposed_path=relative_to_repo(config.repo_root, proposed_path),
        discovery_source=discovery_source,
        dry_run_status=dry_run_status,
        notes=notes,
    )


def discover_resources_from_html(config: PipelineConfig, html: str) -> list[NfbResource]:
    parser = LinkParser(NFB_PAGE_URL)
    parser.feed(html)
    resources: list[NfbResource] = []
    seen: set[tuple[str, str]] = set()

    for title, href in parser.links:
        if not title and not href:
            continue
        file_type, note = classify_link(title, href)
        lowered = f"{title} {href}".lower()
        if "lesson" not in lowered and "appendix" not in lowered and "braille transcribing" not in lowered and "drill" not in lowered and "manual" not in lowered and "introductory" not in lowered and "title page" not in lowered and "revision log" not in lowered:
            continue
        key = (title, href)
        if key in seen:
            continue
        seen.add(key)
        resources.append(
            build_resource(
                config,
                title=title or Path(urlparse(href).path).name,
                resolved_url=href if file_type in {"pdf", "brf"} else "",
                source_page_url=NFB_PAGE_URL,
                discovery_source="nfb_page",
                file_type=file_type,
                notes=note,
            )
        )
    return resources


def fallback_resources(config: PipelineConfig) -> list[NfbResource]:
    resources: list[NfbResource] = []
    for title in FALLBACK_PDF_LABELS:
        key = slugify(title)
        direct_url = KNOWN_DIRECT_URLS.get("42517frontmatterandstudytips--provisional.pdf", "") if "front" in title.lower() else ""
        resources.append(
            build_resource(
                config,
                title=title,
                resolved_url=direct_url,
                source_page_url=NFB_PAGE_URL,
                discovery_source="public_reference_fallback",
                file_type="pdf",
                notes=FALLBACK_PAGE_NOTE,
            )
        )
    for title in FALLBACK_SUPPLEMENTAL_LABELS:
        resources.append(
            build_resource(
                config,
                title=title,
                resolved_url="",
                source_page_url=NFB_PAGE_URL,
                discovery_source="public_reference_fallback",
                file_type="brf" if "braille" in title.lower() else "pdf",
                notes=FALLBACK_PAGE_NOTE,
            )
        )
    return resources


def discover_resources(config: PipelineConfig, client: HttpClient) -> list[NfbResource]:
    resources: list[NfbResource] = []
    errors: list[str] = []

    try:
        html = client.fetch_text(NFB_PAGE_URL)
        write_text(config.nfb_discovery_html_path, html)
        resources = discover_resources_from_html(config, html)
    except (TimeoutError, URLError, HTTPError, OSError) as exc:
        errors.append(str(exc))

    if not resources:
        resources = fallback_resources(config)
        for resource in resources:
            if errors:
                resource.notes = f"{resource.notes}; page_fetch_error={errors[-1]}"
    return dedupe_resources(resources)


def dedupe_resources(resources: list[NfbResource]) -> list[NfbResource]:
    deduped: dict[tuple[str, str, str], NfbResource] = {}
    for resource in resources:
        key = (resource.lesson_id, resource.title, resource.file_type)
        if key not in deduped:
            deduped[key] = resource
    return list(deduped.values())


def print_dry_run(resources: list[NfbResource]) -> None:
    for resource in resources:
        resolved = resource.resolved_url or "<unresolved>"
        print(f"{resource.file_type.upper():4} {resource.title}")
        print(f"  lesson_id={resource.lesson_id} url={resolved}")
        print(f"  output={resource.proposed_path} status={resource.dry_run_status}")
        if resource.notes:
            print(f"  notes={resource.notes}")


def download_resources(config: PipelineConfig, client: HttpClient, resources: list[NfbResource]) -> list[NfbResource]:
    downloaded: list[NfbResource] = []
    total = len(resources)
    for index, resource in enumerate(resources, start=1):
        print(f"{index}/{total} {resource.title}...")
        output_path = config.repo_root / resource.proposed_path
        resource.local_path = resource.proposed_path
        if not resource.resolved_url:
            resource.download_status = "unresolved"
            downloaded.append(resource)
            continue
        if output_path.exists():
            resource.download_status = "cached"
            resource.file_size_bytes = output_path.stat().st_size
            downloaded.append(resource)
            continue
        try:
            client.download_file(resource.resolved_url, output_path)
            resource.download_status = "downloaded"
            resource.file_size_bytes = output_path.stat().st_size
        except (TimeoutError, URLError, HTTPError, OSError) as exc:
            resource.download_status = "error"
            resource.notes = f"{resource.notes}; download_error={exc}".strip("; ")
        downloaded.append(resource)
    return downloaded


def category_from_text(text: str) -> str:
    lowered = text.lower()
    if len(lowered.split()) <= 3 and re.fullmatch(r"[a-z ]+", lowered):
        return "alphabet"
    if any(char.isdigit() for char in lowered):
        return "numbers"
    if any(punct in lowered for punct in [",", ";", ":", ".", "!", "?", '"', "'"]):
        return "punctuation"
    if any(word in lowered.split() for word in ["and", "for", "of", "the", "with", "afternoon"]):
        return "whole_word_contractions"
    if any(word in lowered.split() for word in ["about", "braille", "friend", "today", "tomorrow"]):
        return "sentence" if len(lowered.split()) > 4 else "shortform_words"
    if len(lowered.split()) >= 40:
        return "paragraph"
    if len(lowered.split()) >= 4:
        return "sentence"
    return "unknown"


def extract_pdf_text(path: Path) -> tuple[str, str]:
    if importlib.util.find_spec("pypdf"):
        try:
            from pypdf import PdfReader  # type: ignore

            reader = PdfReader(str(path))
            pages: list[str] = []
            for index, page in enumerate(reader.pages, start=1):
                page_text = (page.extract_text() or "").strip()
                if page_text:
                    pages.append(f"{index}\n{page_text}")
            extracted = "\n\n".join(pages).strip()
            if extracted:
                return extracted, ""
        except Exception as exc:  # pragma: no cover - defensive extraction path
            fallback_error = f"pypdf_extraction_failed={exc}"
        else:
            fallback_error = ""
    else:
        fallback_error = "pypdf_not_installed"

    try:
        payload = path.read_bytes()
    except OSError as exc:
        return "", str(exc)
    if b"/Type /Page" not in payload and b"/Page" not in payload:
        return "", "not a recognizable pdf payload"
    chunks: list[str] = []
    for match in re.finditer(rb"(?:<<.*?>>\s*)?stream\r?\n(.*?)\r?\nendstream", payload, re.DOTALL):
        stream = match.group(1)
        header = payload[max(0, match.start() - 400) : match.start()]
        if b"FlateDecode" in header:
            try:
                stream = zlib.decompress(stream)
            except zlib.error:
                pass
        text = extract_text_from_pdf_stream(stream)
        if text:
            chunks.append(text)
    extracted = "\n".join(chunk for chunk in chunks if chunk.strip())
    if not extracted.strip():
        if fallback_error:
            return "", f"{fallback_error}; no readable text extracted from pdf streams"
        return "", "no readable text extracted from pdf streams"
    return extracted, ""


def decode_pdf_literal_string(value: bytes) -> str:
    output: list[str] = []
    escape = False
    octal_buffer = ""
    for byte in value:
        char = chr(byte)
        if octal_buffer:
            if char in "01234567" and len(octal_buffer) < 3:
                octal_buffer += char
                continue
            output.append(chr(int(octal_buffer, 8)))
            octal_buffer = ""
        if escape:
            if char in "nrtbf":
                output.append({"n": "\n", "r": "\r", "t": "\t", "b": "\b", "f": "\f"}[char])
            elif char in "()\\":
                output.append(char)
            elif char in "01234567":
                octal_buffer = char
            else:
                output.append(char)
            escape = False
            continue
        if char == "\\":
            escape = True
            continue
        output.append(char)
    if octal_buffer:
        output.append(chr(int(octal_buffer, 8)))
    return "".join(output)


def extract_text_from_pdf_stream(stream: bytes) -> str:
    text_fragments: list[str] = []
    for match in re.finditer(rb"\((.*?)(?<!\\)\)\s*Tj", stream, re.DOTALL):
        text_fragments.append(decode_pdf_literal_string(match.group(1)))
    for match in re.finditer(rb"\[(.*?)\]\s*TJ", stream, re.DOTALL):
        nested = re.findall(rb"\((.*?)(?<!\\)\)", match.group(1), re.DOTALL)
        if nested:
            text_fragments.append("".join(decode_pdf_literal_string(item) for item in nested))
    cleaned = "\n".join(fragment.strip() for fragment in text_fragments if fragment.strip())
    cleaned = cleaned.replace("\r", "\n")
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned


def segment_text(source_id: str, lesson_id: str, text: str, *, is_brf: bool) -> list[dict[str, Any]]:
    segments: list[dict[str, Any]] = []
    lines = [line.strip() for line in text.splitlines()]
    buffer: list[str] = []
    page = "1"
    section = "segment_001"
    segment_index = 1

    for line in lines:
        if not line:
            if buffer:
                joined = " ".join(buffer).strip()
                if joined:
                    segments.append(
                        {
                            "source_id": source_id,
                            "lesson_id": lesson_id,
                            "page": page,
                            "section": section,
                            "text": joined,
                            "category": category_from_text(joined),
                            "confidence": 0.6,
                            "notes": "paragraph segmentation",
                        }
                    )
                    segment_index += 1
                    section = f"segment_{segment_index:03d}"
                buffer = []
            continue
        if re.fullmatch(r"\d+", line):
            page = line
            continue
        buffer.append(line)

    if buffer:
        joined = " ".join(buffer).strip()
        if joined:
            segments.append(
                {
                    "source_id": source_id,
                    "lesson_id": lesson_id,
                    "page": page,
                    "section": section,
                    "text": joined,
                    "category": category_from_text(joined),
                    "confidence": 0.6,
                    "notes": "paragraph segmentation",
                }
            )
    return segments


def process_resources(config: PipelineConfig, resources: list[NfbResource]) -> tuple[list[NfbPdfSegment], list[NfbBrfSegment], list[NfbPairedExample], list[NfbResource]]:
    pdf_segments: list[NfbPdfSegment] = []
    brf_segments: list[NfbBrfSegment] = []
    paired_examples: list[NfbPairedExample] = []
    updated_resources: list[NfbResource] = []

    pdf_by_lesson: dict[str, list[NfbPdfSegment]] = {}
    brf_by_lesson: dict[str, list[NfbBrfSegment]] = {}

    total = len(resources)
    for index, resource in enumerate(resources, start=1):
        print(f"{index}/{total} processing {resource.title}...")
        local_path = config.repo_root / resource.proposed_path
        if not local_path.exists():
            resource.process_status = "missing"
            resource.notes = f"{resource.notes}; local file missing".strip("; ")
            updated_resources.append(resource)
            continue

        if resource.file_type == "pdf":
            extracted_text, error = extract_pdf_text(local_path)
            if error:
                resource.process_status = "error"
                resource.notes = f"{resource.notes}; pdf_extraction_error={error}".strip("; ")
                updated_resources.append(resource)
                continue
            segments = segment_text(resource.source_id, resource.lesson_id, extracted_text, is_brf=False)
            pdf_rows = [
                NfbPdfSegment(
                    source_id=segment["source_id"],
                    lesson_id=segment["lesson_id"],
                    page=segment["page"],
                    section=segment["section"],
                    english_text=segment["text"],
                    category=segment["category"],
                    confidence=segment["confidence"],
                    notes=segment["notes"],
                )
                for segment in segments
            ]
            pdf_segments.extend(pdf_rows)
            pdf_by_lesson.setdefault(resource.lesson_id, []).extend(pdf_rows)
            resource.process_status = "processed"
            updated_resources.append(resource)
            continue

        if resource.file_type == "brf":
            try:
                raw_text = decode_brf_bytes(local_path.read_bytes())
                normalized = normalize_brf_text(raw_text)
                segments = segment_text(resource.source_id, resource.lesson_id, normalized, is_brf=True)
                brf_rows = [
                    NfbBrfSegment(
                        source_id=segment["source_id"],
                        lesson_id=segment["lesson_id"],
                        page=segment["page"],
                        section=segment["section"],
                        braille_ascii=segment["text"],
                        braille_unicode=braille_ascii_to_unicode(segment["text"]),
                        category=segment["category"],
                        confidence=segment["confidence"],
                        notes=segment["notes"],
                    )
                    for segment in segments
                ]
                brf_segments.extend(brf_rows)
                brf_by_lesson.setdefault(resource.lesson_id, []).extend(brf_rows)
                resource.process_status = "processed"
            except (UnicodeDecodeError, OSError, ValueError) as exc:
                resource.process_status = "error"
                resource.notes = f"{resource.notes}; brf_processing_error={exc}".strip("; ")
            updated_resources.append(resource)
            continue

        resource.process_status = "skipped"
        updated_resources.append(resource)

    for lesson_id, english_rows in pdf_by_lesson.items():
        braille_rows = brf_by_lesson.get(lesson_id, [])
        pair_count = min(len(english_rows), len(braille_rows))
        for pair_index in range(pair_count):
            english_row = english_rows[pair_index]
            braille_row = braille_rows[pair_index]
            confidence = 0.95 if english_row.section == braille_row.section else 0.75
            notes = "filename/lesson pairing"
            if confidence < 0.8:
                notes = f"{notes}; low-confidence section alignment"
            paired_examples.append(
                NfbPairedExample(
                    source_id=english_row.source_id,
                    lesson_id=lesson_id,
                    page=english_row.page,
                    section=english_row.section,
                    english_text=english_row.english_text,
                    braille_ascii=braille_row.braille_ascii,
                    braille_unicode=braille_row.braille_unicode,
                    category=english_row.category if english_row.category != "unknown" else braille_row.category,
                    confidence=confidence,
                    notes=notes,
                )
            )

    return pdf_segments, brf_segments, paired_examples, updated_resources


def manifest_from_csv(path: Path) -> list[NfbResource]:
    if not path.exists():
        return []
    resources: list[NfbResource] = []
    with path.open("r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            resources.append(
                NfbResource(
                    source_id=row.get("source_id", ""),
                    title=row.get("title", ""),
                    lesson_id=row.get("lesson_id", ""),
                    category=row.get("category", ""),
                    file_type=row.get("file_type", ""),
                    source_page_url=row.get("source_page_url", ""),
                    resolved_url=row.get("resolved_url", ""),
                    proposed_path=row.get("proposed_path", ""),
                    discovery_source=row.get("discovery_source", ""),
                    dry_run_status=row.get("dry_run_status", ""),
                    download_status=row.get("download_status", ""),
                    process_status=row.get("process_status", ""),
                    notes=row.get("notes", ""),
                    file_size_bytes=int(row.get("file_size_bytes", "0") or 0),
                    local_path=row.get("local_path", ""),
                )
            )
    return resources


def write_outputs(
    config: PipelineConfig,
    resources: list[NfbResource],
    pdf_segments: list[NfbPdfSegment],
    brf_segments: list[NfbBrfSegment],
    paired_examples: list[NfbPairedExample],
) -> None:
    write_csv(
        config.nfb_manifest_csv,
        [resource.to_row() for resource in resources],
        fieldnames=list(NfbResource.__dataclass_fields__.keys()),
    )
    write_csv(
        config.nfb_pdf_segments_csv,
        [segment.to_row() for segment in pdf_segments],
        fieldnames=list(NfbPdfSegment.__dataclass_fields__.keys()),
    )
    write_csv(
        config.nfb_brf_segments_csv,
        [segment.to_row() for segment in brf_segments],
        fieldnames=list(NfbBrfSegment.__dataclass_fields__.keys()),
    )
    write_csv(
        config.nfb_paired_examples_csv,
        [example.to_row() for example in paired_examples],
        fieldnames=["source_id", "lesson_id", "page", "section", "english_text", "braille_ascii", "braille_unicode", "category", "confidence", "notes"],
    )


def main() -> None:
    args = parse_args()
    config = PipelineConfig(repo_root=repo_root())
    config.ensure_directories()
    client = HttpClient(
        timeout_seconds=config.request_timeout_seconds,
        pause_seconds=max(config.request_pause_seconds, 1.0),
        max_attempts=config.max_request_attempts,
        backoff_base_seconds=config.backoff_base_seconds,
    )

    do_dry_run = args.dry_run or (not args.download and not args.process)

    resources = discover_resources(config, client)
    if args.limit > 0:
        resources = resources[: args.limit]

    if do_dry_run:
        print_dry_run(resources)
        print(f"files discovered: {len(resources)}")
        print(f"files with resolved urls: {sum(1 for item in resources if item.resolved_url)}")
        print(f"files unresolved: {sum(1 for item in resources if not item.resolved_url)}")
        write_outputs(config, resources, [], [], [])
        return

    manifest_resources = resources
    if args.download:
        manifest_resources = download_resources(config, client, resources)
        write_outputs(config, manifest_resources, [], [], [])
        print(f"files downloaded: {sum(1 for item in manifest_resources if item.download_status == 'downloaded')}")
        print(f"files cached: {sum(1 for item in manifest_resources if item.download_status == 'cached')}")
        print(f"download errors: {sum(1 for item in manifest_resources if item.download_status == 'error')}")

    if args.process:
        source_manifest = manifest_resources if args.download else manifest_from_csv(config.nfb_manifest_csv) or resources
        pdf_segments, brf_segments, paired_examples, updated_resources = process_resources(config, source_manifest)
        write_outputs(config, updated_resources, pdf_segments, brf_segments, paired_examples)
        print(f"pdf segments extracted: {len(pdf_segments)}")
        print(f"brf segments extracted: {len(brf_segments)}")
        print(f"paired examples created: {len(paired_examples)}")
        print(f"low-confidence pairs requiring review: {sum(1 for item in paired_examples if item.confidence < 0.8)}")


if __name__ == "__main__":
    main()
