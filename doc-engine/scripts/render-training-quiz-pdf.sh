#!/usr/bin/env bash
set -euo pipefail

# Render a training quiz markdown file to PDF with pandoc.
#
# Usage:
#   ./doc-engine/scripts/render-training-quiz-pdf.sh <input.md> [output.pdf]
#
# If no output path is given, the PDF is written to the standard download
# location under source/_static/downloads/trainingseinheiten/c-jugend-2026-2027/.

usage() {
  echo "Usage: $0 <input.md> [output.pdf]"
}

if [[ $# -lt 1 || $# -gt 2 ]]; then
  usage
  exit 1
fi

INPUT_MD="$1"
OUTPUT_PDF="${2:-}"

if [[ ! -f "$INPUT_MD" ]]; then
  echo "Error: input markdown not found: $INPUT_MD" >&2
  exit 1
fi

if ! command -v pandoc >/dev/null 2>&1; then
  echo "Error: pandoc is required but not found in PATH." >&2
  exit 1
fi

if ! command -v xelatex >/dev/null 2>&1; then
  echo "Error: xelatex is required but not found in PATH." >&2
  exit 1
fi

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEFAULT_DOWNLOAD_DIR="$REPO_ROOT/source/_static/downloads/trainingseinheiten/c-jugend-2026-2027"

if [[ -z "$OUTPUT_PDF" ]]; then
  BASE_NAME="$(basename "$INPUT_MD" .md)"
  OUTPUT_PDF="$DEFAULT_DOWNLOAD_DIR/$BASE_NAME.pdf"
fi

mkdir -p "$(dirname "$OUTPUT_PDF")"

pandoc \
  --from markdown \
  --to pdf \
  --pdf-engine=xelatex \
  --standalone \
  --output "$OUTPUT_PDF" \
  "$INPUT_MD"

echo "Created: $OUTPUT_PDF"
