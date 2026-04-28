from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class PipelineConfig:
    repo_root: Path
    request_timeout_seconds: int = 30
    request_pause_seconds: float = 0.25
    max_request_attempts: int = 3
    backoff_base_seconds: float = 1.0
    brf_download_pause_seconds: float = 1.0

    @property
    def data_root(self) -> Path:
        return self.repo_root / "data"

    @property
    def raw_root(self) -> Path:
        return self.data_root / "raw"

    @property
    def nfb_raw_root(self) -> Path:
        return self.raw_root / "nfb"

    @property
    def nfb_pdf_dir(self) -> Path:
        return self.nfb_raw_root / "pdf"

    @property
    def nfb_brf_dir(self) -> Path:
        return self.nfb_raw_root / "brf"

    @property
    def processed_root(self) -> Path:
        return self.data_root / "processed"

    @property
    def nfb_processed_root(self) -> Path:
        return self.processed_root / "nfb"

    @property
    def nfb_manifest_csv(self) -> Path:
        return self.nfb_processed_root / "nfb_manifest.csv"

    @property
    def nfb_paired_examples_csv(self) -> Path:
        return self.nfb_processed_root / "nfb_paired_examples.csv"

    @property
    def nfb_brf_segments_csv(self) -> Path:
        return self.nfb_processed_root / "nfb_brf_segments.csv"

    @property
    def nfb_pdf_segments_csv(self) -> Path:
        return self.nfb_processed_root / "nfb_pdf_segments.csv"

    @property
    def nfb_evaluation_csv(self) -> Path:
        return self.nfb_processed_root / "nfb_evaluation_summary.csv"

    @property
    def nfb_document_checks_root(self) -> Path:
        return self.nfb_processed_root / "document_checks"

    @property
    def nfb_discovery_html_path(self) -> Path:
        return self.nfb_raw_root / "nfb_literary_page.html"

    def ensure_directories(self) -> None:
        for path in (
            self.nfb_pdf_dir,
            self.nfb_brf_dir,
            self.processed_root,
            self.nfb_processed_root,
            self.nfb_document_checks_root,
        ):
            path.mkdir(parents=True, exist_ok=True)
