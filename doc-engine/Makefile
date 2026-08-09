SPHINXOPTS    ?= -E --keep-going
PDFSPHINXOPTS ?= -E --keep-going -D root_doc=index-pdf
SPHINXBUILD   ?= ../.venv/bin/sphinx-build
LATEXMKOPTS  ?= -interaction=nonstopmode
SOURCEDIR     = source
BUILDDIR      = build

.PHONY: help html singlehtml latexpdf pdf clean \
	file-pdf \
	spielbetrieb-pdf trainingseinheiten-pdf organisatorisches-pdf \
	dfb-wfv-pdf

help:
	@$(SPHINXBUILD) -M help "$(SOURCEDIR)" "$(BUILDDIR)" $(SPHINXOPTS)

html:
	@$(SPHINXBUILD) -M html "$(SOURCEDIR)" "$(BUILDDIR)" $(SPHINXOPTS)

singlehtml:
	@$(SPHINXBUILD) -M singlehtml "$(SOURCEDIR)" "$(BUILDDIR)" $(SPHINXOPTS)

latexpdf:
	@SPHINX_MASTER_DOC=index-pdf LATEXMKOPTS="$(LATEXMKOPTS)" $(SPHINXBUILD) -M latexpdf "$(SOURCEDIR)" "$(BUILDDIR)" $(PDFSPHINXOPTS)

pdf: latexpdf

clean:
	@$(SPHINXBUILD) -M clean "$(SOURCEDIR)" "$(BUILDDIR)" $(SPHINXOPTS)

# Export a single markdown file to PDF
# Usage: make file-pdf DOC_FILE=spielbetrieb/spielbetrieb.md
file-pdf:
	@test -n "$(DOC_FILE)" || { echo "error: provide DOC_FILE=path/to/file.md"; exit 1; }
	@./scripts/export-sections-pdf.sh --path "$(DOC_FILE)"

# Section PDF targets
spielbetrieb-pdf:
	@./scripts/export-sections-pdf.sh --path spielbetrieb

trainingseinheiten-pdf:
	@./scripts/export-sections-pdf.sh --path trainingseinheiten

organisatorisches-pdf:
	@./scripts/export-sections-pdf.sh --path organisatorisches

dfb-wfv-pdf:
	@./scripts/export-sections-pdf.sh --path dfb-wfv
