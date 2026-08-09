# Configuration file for the Sphinx documentation builder for jugend-fussball.
import os
import shutil
from datetime import datetime, timezone

version = os.popen("git -C . describe --tags --always --dirty").read().rstrip()

project = "Jugendfussball"
copyright = "2026, Michael Weitner"
author = "Michael Weitner"

release = version
build_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
build_meta = f"{build_date} · {release}"

extensions = [
    "sphinx.ext.autodoc",
    "sphinx.ext.imgconverter",
    "sphinx.ext.intersphinx",
    "sphinx.ext.todo",
    "sphinx.ext.viewcode",
    "myst_parser",
    "sphinxcontrib.plantuml",
    "sphinxcontrib.mermaid",
]

myst_heading_anchors = 6

source_suffix = {
    ".md": "markdown",
    ".rst": "restructuredtext",
}

templates_path = ["_templates"]

exclude_patterns = ["_build", "Thumbs.db", ".DS_Store"]

# PDF export uses index-pdf.md as root; exclude the other index to avoid warnings.
pdf_master_doc = os.environ.get("COT_EXPORT_MASTER_DOC") or os.environ.get(
    "SPHINX_MASTER_DOC"
)
if pdf_master_doc == "index-pdf":
    exclude_patterns.append("index.md")
else:
    exclude_patterns.append("index-pdf.md")

html_theme = "furo"
html_title = f"{project} ({build_meta})"
html_css_files = [
    "title-meta.css",
]
html_js_files = [
    "title-meta.js",
]
html_static_path = ["_static", "_static-content"]
html_theme_options = {
    "light_css_variables": {
        "color-brand-primary": "#e8a000",
        "color-brand-content": "#1c1c1c",
        "color-background-secondary": "#f8f8f8",
    },
    "dark_css_variables": {
        "color-brand-primary": "#e8a000",
        "color-brand-content": "#e0e0e0",
    },
}

# Logo is opt-in. Enable with: SPHINX_LOGO=1 make html
_logo_enabled = os.environ.get("SPHINX_LOGO", "0") == "1"
if _logo_enabled:
    html_logo = "_static-content/mw-logo.svg"

# Prefer XeLaTeX for better Unicode support and avoid optional chapter style
# packages that may be missing on minimal TeX installations.
latex_engine = "xelatex"

# Use SVG logo for PDF via LaTeX if a PDF version exists (convert with Inkscape).
_logo_pdf = os.path.join(os.path.dirname(__file__), "_static-content/mw-logo.pdf")
if _logo_enabled and os.path.exists(_logo_pdf):
    latex_logo = "_static-content/mw-logo.pdf"

latex_elements = {
    "fncychap": "",
    "fontpkg": r"""
\setmainfont{TeX Gyre Termes}
\setsansfont{TeX Gyre Heros}
\setmonofont{TeX Gyre Cursor}
""",
}

# Convert images unsupported by LaTeX (for example SVG) during PDF builds.
if shutil.which("magick"):
    image_converter = "magick"
    image_converter_args = ["convert"]
else:
    image_converter = "convert"

todo_include_todos = True
