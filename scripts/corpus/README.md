# Corpus Tools

This directory now focuses on the NFB lesson corpus and deterministic translator evaluation.

## What is kept

- `scripts/corpus/nfb_learning.py` for downloading and parsing the NFB learning materials.
- `scripts/corpus/evaluate_nfb_pairs.py` for benchmarking `translator.py` against curated NFB lesson pairs.
- `scripts/corpus/translator.py` and `scripts/corpus/braille.py` for deterministic braille translation logic.

## Outputs

- `data/raw/nfb/pdf/`
- `data/raw/nfb/brf/`
- `data/processed/nfb/nfb_manifest.csv`
- `data/processed/nfb/nfb_paired_examples.csv`
- `data/processed/nfb/nfb_brf_segments.csv`
- `data/processed/nfb/nfb_pdf_segments.csv`
- `data/processed/nfb/nfb_evaluation_summary.csv`

## Commands

```bash
python -m scripts.corpus.nfb_learning --dry-run
python -m scripts.corpus.nfb_learning --download
python -m scripts.corpus.nfb_learning --process
python -m scripts.corpus.evaluate_nfb_pairs --lesson-id lesson_01
python -m scripts.corpus.evaluate_nfb_pairs --lesson-id benchmark_01_19
```

## Notes

- The NFB corpus is the primary validation corpus for translator development.
- Lesson `20` is manuscript and certification guidance, so it is not used as a direct print-to-braille benchmark.
- The evaluator uses deterministic rules only. No model-based conversion is involved.
