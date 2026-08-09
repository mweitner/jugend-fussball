#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REPO_ROOT="$(cd "$ROOT_DIR/.." && pwd)"

SOURCE_DIR="${COT_EXPORT_SOURCE_DIR:-$ROOT_DIR/source}"
RELEASE_ROOT="${COT_FIELDTEST_RELEASE_ROOT:-$REPO_ROOT/release}"
OUT_DIR="${OUT_DIR:-$RELEASE_ROOT/section-pdfs}"
SPHINXBUILD="${SPHINXBUILD:-$ROOT_DIR/.venv/bin/sphinx-build}"

PDF_ENGINE=""
PDF_SUBTITLE=""
INPUT_FILE=""
SECTION_ROOT=""
STRICT_WARNINGS=0
INCLUDE_CHILDREN=0
RENDER_COUNT=0

usage() {
  cat <<'EOF'
Usage: ./doc-engine/scripts/export-sections-pdf.sh [options]

Export a Sphinx documentation file or section subtree to PDF.

Options:
  --path <path>        Export one markdown document or one section subtree to PDF.
                       Accepts absolute path or a path relative to doc-engine/source.
  --out-dir <path>     Output directory for generated PDFs
                       (default: <repo>/release/section-pdfs)
  --pdf-engine <name>  Optional explicit Sphinx LaTeX engine (e.g. xelatex, lualatex)
  --subtitle <text>    Override the subtitle shown on the PDF title page.
                       Defaults to the parent folder name of the exported master page.
  --with-children      When --path points to a markdown file, include sibling/child pages
                       from the same folder tree (e.g. toctree child pages).
                       Default is disabled.
  --strict             Treat Sphinx warnings as errors during export
  -h, --help           Show this help

Examples:
  ./doc-engine/scripts/export-sections-pdf.sh --path maintenance

  ./doc-engine/scripts/export-sections-pdf.sh \
    --path organization/meeting-minutes/maintenance/mining-excavator

  ./doc-engine/scripts/export-sections-pdf.sh \
    --path maintenance/mining-excavator/quick-installation-guide.md
EOF
}

resolve_path() {
  local value="$1"

  if [ -z "$value" ]; then
    echo "error: missing path value" >&2
    exit 1
  fi

  if [[ "$value" = /* ]]; then
    printf '%s' "$value"
  else
    printf '%s' "$SOURCE_DIR/$value"
  fi
}

resolve_input_file() {
  INPUT_FILE="$(resolve_path "${1:-}")"

  if [ ! -f "$INPUT_FILE" ]; then
    echo "error: input file not found: $INPUT_FILE" >&2
    exit 1
  fi

  case "$INPUT_FILE" in
    "$SOURCE_DIR"/*.md|"$SOURCE_DIR"/*/*.md|"$SOURCE_DIR"/*/*/*.md|"$SOURCE_DIR"/*/*/*/*.md)
      ;;
    *)
      echo "error: input file must be a markdown document inside $SOURCE_DIR" >&2
      exit 1
      ;;
  esac
}

resolve_export_target() {
  local resolved_path

  resolved_path="$(resolve_path "${1:-}")"

  if [ -f "$resolved_path" ]; then
    resolve_input_file "$resolved_path"
    return
  fi

  if [ -d "$resolved_path" ]; then
    resolve_section_root "$resolved_path"
    return
  fi

  echo "error: export target not found: $resolved_path" >&2
  exit 1
}

resolve_section_root() {
  SECTION_ROOT="$(resolve_path "${1:-}")"

  if [ ! -d "$SECTION_ROOT" ]; then
    echo "error: section directory not found: $SECTION_ROOT" >&2
    exit 1
  fi

  case "$SECTION_ROOT" in
    "$SOURCE_DIR"/*)
      ;;
    *)
      echo "error: section directory must be inside $SOURCE_DIR" >&2
      exit 1
      ;;
  esac
}

extract_title() {
  local source_file="$1"

  awk '
    /^# / {
      sub(/^# /, "")
      print
      exit
    }
  ' "$source_file"
}

humanize_title() {
  printf '%s' "$1" | tr -- '-_' ' ' | awk '{for (i = 1; i <= NF; i++) $i = toupper(substr($i, 1, 1)) substr($i, 2)} 1'
}

slugify_title() {
  local title="$1"

  printf '%s' "$title" \
    | tr '[:upper:]' '[:lower:]' \
    | sed -E \
      -e 's/[[:space:]]*-[[:space:]]*/-/g' \
      -e 's/[^[:alnum:]._:-]+/-/g' \
      -e 's/-+/-/g' \
      -e 's/^[-.]+//' \
      -e 's/[-.]+$//'
}

resolve_pdf_name() {
  local relative_path="$1"
  local document_title="$2"
  local file_stem parent_dir title_slug

  file_stem="$(basename "$relative_path" .md)"

  if [ "$file_stem" != "index" ]; then
    printf '%s.pdf' "$file_stem"
    return
  fi

  title_slug="$(slugify_title "$document_title")"
  if [ -n "$title_slug" ]; then
    printf '%s.pdf' "$title_slug"
    return
  fi

  parent_dir="$(basename "$(dirname "$relative_path")")"
  printf '%s.pdf' "$parent_dir"
}

section_slug_from_root() {
  local section_root="$1"
  local section_rel
  section_rel="${section_root#"$SOURCE_DIR"/}"
  printf '%s' "${section_rel//\//-}"
}

link_source_tree() {
  local temp_source="$1"
  local entry name

  mkdir -p "$temp_source"
  shopt -s dotglob nullglob
  for entry in "$SOURCE_DIR"/*; do
    name="$(basename "$entry")"
    [ "$name" = "conf.py" ] && continue
    if [ -d "$entry" ]; then
      # Copy directories so Sphinx resolves cross-doc links within the temp tree,
      # not back to the real source root via symlink.
      cp -rL "$entry" "$temp_source/$name"
    else
      ln -s "$entry" "$temp_source/$name"
    fi
  done
  shopt -u dotglob nullglob
}

build_temp_conf() {
  local temp_source="$1"
  local master_doc="$2"
  local tex_name="$3"
  local document_title="$4"

  cat > "$temp_source/conf.py" <<'EOF'
import os
import pathlib

real_conf = pathlib.Path(os.environ["COT_EXPORT_REAL_CONF"])
cwd = os.getcwd()
try:
    os.chdir(real_conf.parent)
    exec(compile(real_conf.read_text(encoding="utf-8"), str(real_conf), "exec"), globals())
finally:
    os.chdir(cwd)

master_doc = os.environ["COT_EXPORT_MASTER_DOC"]
latex_documents = [
    (
        master_doc,
        os.environ["COT_EXPORT_TEX_NAME"],
        os.environ["COT_EXPORT_TITLE"],
        author,
        "manual",
    )
]
include_patterns = [
    os.environ["COT_EXPORT_INCLUDE_PATTERN"],
    os.environ["COT_EXPORT_MASTER_DOC"] + ".md",
    "_static/**",
    "_templates/**",
]
exclude_patterns = [pattern for pattern in exclude_patterns if pattern != "_build"]
EOF
}

render_with_sphinx() {
  local target_dir="$1"
  local pdf_name="$2"
  local master_doc="$3"
  local document_title="$4"
  local include_pattern="$5"
  local temp_source temp_build latex_dir tex_name subtitle_default parent_folder
  local -a sphinx_args

  parent_folder="$(basename "$(dirname "$master_doc")")"
  if [ "$parent_folder" = "." ] || [ "$parent_folder" = "/" ]; then
    subtitle_default="$document_title"
  else
    subtitle_default="$(humanize_title "$parent_folder")"
  fi

  tex_name="${pdf_name%.pdf}.tex"
  RENDER_COUNT=$((RENDER_COUNT + 1))
  temp_source="$WORK_ROOT/render-$RENDER_COUNT/source"
  temp_build="$WORK_ROOT/render-$RENDER_COUNT/build"
  latex_dir="$temp_build/latex"

  mkdir -p "$target_dir"
  link_source_tree "$temp_source"
  build_temp_conf "$temp_source" "$master_doc" "$tex_name" "$document_title"

  sphinx_args=(
    -M latexpdf
    "$temp_source"
    "$temp_build"
    -E
    --keep-going
  )

  if [ "$STRICT_WARNINGS" -eq 1 ]; then
    sphinx_args+=( -W )
  fi

  if [ -n "$PDF_ENGINE" ]; then
    sphinx_args+=( -D "latex_engine=$PDF_ENGINE" )
  fi

  echo "[section-pdf] Generating: $target_dir/$pdf_name"
  COT_EXPORT_REAL_CONF="$SOURCE_DIR/conf.py" \
  COT_EXPORT_MASTER_DOC="$master_doc" \
  COT_EXPORT_TEX_NAME="$tex_name" \
  COT_EXPORT_TITLE="$document_title" \
  COT_EXPORT_PDF_SUBTITLE="${PDF_SUBTITLE:-$subtitle_default}" \
  COT_EXPORT_INCLUDE_PATTERN="$include_pattern" \
  "$SPHINXBUILD" "${sphinx_args[@]}"

  if [ ! -f "$latex_dir/$pdf_name" ]; then
    echo "error: expected PDF not generated: $latex_dir/$pdf_name" >&2
    exit 1
  fi

  cp "$latex_dir/$pdf_name" "$target_dir/$pdf_name"
}

render_section() {
  local section_root="$1"
  local section_rel section_slug section_label section_title
  local candidate_master master_doc generated_master target_dir pdf_name include_pattern
  local -a files

  section_rel="${section_root#"$SOURCE_DIR"/}"
  section_slug="$(section_slug_from_root "$section_root")"
  section_label="$(basename "$section_root")"
  section_title="$(humanize_title "$section_label")"
  candidate_master="$section_root/$section_label.md"
  include_pattern="$section_rel/**"

  if [ -f "$candidate_master" ]; then
    master_doc="${candidate_master#"$SOURCE_DIR"/}"
    master_doc="${master_doc%.md}"
    target_dir="$OUT_DIR/$section_rel"
    pdf_name="$(basename "$candidate_master" .md).pdf"
    render_with_sphinx "$target_dir" "$pdf_name" "$master_doc" "$(extract_title "$candidate_master")" "$include_pattern"
    return
  fi

  if [ -f "$section_root.md" ]; then
    candidate_master="$section_root.md"
    master_doc="${candidate_master#"$SOURCE_DIR"/}"
    master_doc="${master_doc%.md}"
    target_dir="$OUT_DIR/$section_rel"
    pdf_name="$(basename "$candidate_master" .md).pdf"
    render_with_sphinx "$target_dir" "$pdf_name" "$master_doc" "$(extract_title "$candidate_master")" "$include_pattern"
    return
  fi

  mapfile -t files < <(find "$section_root" -type f -name '*.md' | sort)
  if [ ${#files[@]} -eq 0 ]; then
    echo "error: no markdown files found under section: $section_root" >&2
    exit 1
  fi

  RENDER_COUNT=$((RENDER_COUNT + 1))
  generated_master="$WORK_ROOT/render-$RENDER_COUNT/source/${section_slug}.md"
  target_dir="$OUT_DIR/$section_rel"
  pdf_name="${section_slug}.pdf"

  mkdir -p "$(dirname "$generated_master")"
  {
    printf '# %s\n\n' "$section_title"
    printf '```{toctree}\n:hidden:\n:maxdepth: 2\n\n'
    for file in "${files[@]}"; do
      printf '%s\n' "${file#"$SOURCE_DIR"/}"
    done
    printf '```\n'
  } > "$generated_master"

  render_with_sphinx "$target_dir" "$pdf_name" "$section_slug" "$section_title" "$include_pattern"
}

render_input() {
  local input_file="$1"
  local relative_path target_dir pdf_name master_doc document_title include_pattern base_dir

  relative_path="${input_file#"$SOURCE_DIR"/}"
  target_dir="$OUT_DIR/$(dirname "$relative_path")"
  master_doc="$relative_path"
  document_title="$(extract_title "$input_file")"
  include_pattern="$relative_path"

  if [ -z "$document_title" ]; then
    document_title="$(basename "$relative_path" .md)"
  fi

  pdf_name="$(resolve_pdf_name "$relative_path" "$document_title")"

  if [ "$INCLUDE_CHILDREN" -eq 1 ]; then
    base_dir="$(dirname "$relative_path")"
    if [ "$base_dir" = "." ]; then
      include_pattern="**"
    else
      include_pattern="$base_dir/**"
    fi
  fi

  master_doc="${master_doc%.md}"
  render_with_sphinx "$target_dir" "$pdf_name" "$master_doc" "$document_title" "$include_pattern"
}

while [ $# -gt 0 ]; do
  case "$1" in
    --path)
      resolve_export_target "${2:-}"
      shift 2
      ;;
    --out-dir)
      OUT_DIR="${2:-}"
      shift 2
      ;;
    --pdf-engine)
      PDF_ENGINE="${2:-}"
      shift 2
      ;;
    --subtitle)
      PDF_SUBTITLE="${2:-}"
      shift 2
      ;;
    --with-children)
      INCLUDE_CHILDREN=1
      shift
      ;;
    --strict)
      STRICT_WARNINGS=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "error: unknown argument '$1'" >&2
      usage >&2
      exit 1
      ;;
  esac
done

if [ ! -x "$SPHINXBUILD" ]; then
  if ! command -v sphinx-build >/dev/null 2>&1; then
    echo "error: sphinx-build not found in PATH or as $SPHINXBUILD" >&2
    exit 1
  fi
  SPHINXBUILD="sphinx-build"
fi

if [ ! -d "$SOURCE_DIR" ]; then
  echo "error: source directory not found: $SOURCE_DIR" >&2
  exit 1
fi

if [ -z "$INPUT_FILE" ] && [ -z "$SECTION_ROOT" ]; then
  echo "error: provide --path <path>" >&2
  usage >&2
  exit 1
fi

mkdir -p "$OUT_DIR"
WORK_ROOT="$(mktemp -d)"
trap 'rm -rf "$WORK_ROOT"' EXIT

if [ -n "$INPUT_FILE" ]; then
  render_input "$INPUT_FILE"
  echo "[section-pdf] Exported 1 file to: $OUT_DIR"
else
  render_section "$SECTION_ROOT"
  echo "[section-pdf] Exported section to: $OUT_DIR"
fi
