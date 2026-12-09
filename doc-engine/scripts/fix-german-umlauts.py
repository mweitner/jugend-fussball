#!/usr/bin/env python3
"""Fix missing German umlauts and flag/fix disallowed special characters in
markdown prose.

This script enforces two related but distinct rules from .AI-GUIDELINES.md /
.instructions.md ("German Language & Special Characters" / "ASCII-Preferred
Special Characters"):

1. Missing umlauts: it is very easy for AI-assisted edits (and for people
   typing on non-German keyboards) to silently fall back to the ASCII
   transliteration convention (ae/oe/ue/ss) in running prose, even though
   this repository's content must use real umlauts. This is fixed
   automatically (see fix_word/fix_ss below) - deliberately conservative,
   skips anything that looks like a literal file/folder path or
   heading-anchor slug (those intentionally keep the ASCII transliteration
   convention, e.g. `bausteine/uebungsformen/`, `bos-einfuehrung.md`).

2. AI-typical Unicode artifacts: characters AI models default to that have
   one unambiguous ASCII replacement (non-breaking space, ellipsis char,
   multiplication sign, bullet char, pipe-like separators, arrows) are
   fixed automatically (see ASCII_AUTOFIX below). Characters with NO safe
   automatic replacement (box drawing, block/geometric shapes, misc
   symbols, dingbats, emoji - see FLAG_CHAR_RE) are only FLAGGED, never
   auto-replaced, because guessing a plain-word substitute needs human
   judgment. This class of character is exactly what previously broke the
   LaTeX/PDF export with "Missing character ... in font" warnings (ASCII-art
   box-drawing glyphs in a code fence) - see repo memory for the incident.

   NOT flagged/rewritten: em dash `—`, en dash `–`, and German quotation marks
   (`„ ... “`, and guillemets `» ... «`). These are correct, established German
   typography already used throughout this repo's prose (number ranges,
   parenthetical asides, quoted dialogue) - not AI-generated artifacts. Do
   not add them to ASCII_AUTOFIX or FLAG_CHAR_RE.

Usage:
    doc-engine/scripts/fix-german-umlauts.py [--check] [PATH ...]

    PATH may be one or more markdown files or directories (directories are
    scanned recursively for *.md). Defaults to doc-engine/source.

    --check   Report files that would change, but do not write them, and
              exit with status 1 if any file would change or any disallowed
              character is found (for CI-style validation without editing).

Default (no --check) behavior fixes files in place and exits 1 if any file
was modified OR any disallowed (unfixable) character was found - matching
this repo's existing auto-fixing pre-commit hooks (e.g. markdownlint --fix,
ruff --fix): the first commit attempt fails so fixed files can be reviewed
and re-staged, and unfixable characters can be manually reworded, per
.AI-GUIDELINES.md section "Issue: files were modified by this hook".

Protected regions (never touched by the umlaut/word-level fixer):
    - fenced code blocks (``` ... ```)
    - inline code spans (`...`)
    - the target part of markdown links/images: `[text](target)`

    The ASCII_AUTOFIX character substitutions and the FLAG_CHAR_RE scan
    intentionally run over the FULL file text, including inside fenced code
    blocks - a stray box-drawing/emoji character in a code fence is exactly
    the historical failure mode this guards against.

Skipped words (kept as-is - legitimate ASCII spelling, not a missing umlaut):
    - literal lowercase folder/anchor slugs used as path segments in this repo
      (uebungsformen, uebersicht, gesamtuebersicht)
    - words where "ae/oe/ue" is not a German umlaut digraph at all, e.g.
      "neue", "zuerst", "Fussball" (brand name kept in filenames/prose here),
      or words built from another root ending/starting in a/o/u next to an
      unrelated e (Dauer, steuern, aktuell, individuell, visuell, Duell,
      quer, schauen, bauen, Frequenz/konsequent/Sequenz).

Extend the exclude/allow lists below if a future false positive/negative is
found - do not just patch the output by hand, keep this script authoritative.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

# Whole-word tokens (exact case) that must NEVER be touched because they are
# literal file/folder path segments or heading-anchor slugs (always lowercase
# kebab-case in this repo), not prose.
EXACT_EXCLUDE = {"uebungsformen", "uebersicht", "gesamtuebersicht"}

# Whole words (case-insensitive) that contain "ae"/"oe"/"ue" purely by letter
# coincidence (not a German umlaut diphthong) and must be left alone.
EXACT_EXCLUDE_CI = {
    # YAML booleans/null in frontmatter must stay ASCII literals.
    "true",
    "false",
    "null",
    "yes",
    "no",
    "on",
    "off",
    "neue",
    "neuen",
    "neuer",
    "zuerst",
    "fussball",
    "jugendfussball",
    "fussballspielen",
    "fussballs",
}

# Substrings (case-insensitive) that mark a token as a legitimate German/loan
# word already spelled correctly with "ae/oe/ue" (NOT a missing umlaut).
SUBSTRING_EXCLUDE = [
    "dauer",
    "steuer",
    "aktuell",
    "individuell",
    "visuell",
    "duell",
    "quell",  # Quelle, Quellen, Quellenimpuls, Quellcode
    "quer",
    "schauen",
    "bauen",
    "quen",  # quen -> Frequenz, konsequent, Sequenz
]

# Known transposition typos in source text (letters swapped, not a plain
# ae/oe/ue digraph) - map lowercase original -> lowercase correct spelling,
# case-preserved on apply.
TRANSPOSITION_FIXES = {
    "hauefig": "häufig",
}

WORD_RE = re.compile(r"[A-Za-zÄÖÜäöüß]+")
CONTAINS_RE = re.compile(r"(ae|oe|ue|Ae|Oe|Ue)")

FENCE_RE = re.compile(r"```.*?```", re.DOTALL)
INLINE_CODE_RE = re.compile(r"`[^`\n]*`")
# The URL/path part of markdown links and images: `](path/to/file.md)` or
# `](images/foo.png)` - must never be touched, these are literal file paths
# on disk (not renamed as part of this prose-only umlaut fix).
LINK_TARGET_RE = re.compile(r"(?<=\]\()[^)\s][^)]*(?=\))")
# Email addresses are identifiers and must never be rewritten by umlaut rules.
EMAIL_RE = re.compile(r"(?<![\w.+-])[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}(?![\w.-])")

# Words needing "ss" -> "ß" that are unrelated to any ae/oe/ue digraph
# (handled as a plain whole-word, case-preserving pass).
SS_TO_SZ_EXACT = {
    "gross": "groß",
    "grosse": "große",
    "grossen": "großen",
    "grossem": "großem",
    "grosser": "großer",
    "grosses": "großes",
    "spass": "spaß",
    "fuss": "fuß",
    "fusses": "fußes",
}

# AI-typical "smart"/Unicode punctuation artifacts with exactly one
# unambiguous ASCII replacement - safe to rewrite anywhere, including inside
# fenced code blocks. Deliberately does NOT include em dash/en dash or German
# quotation marks (see module docstring) - those are legitimate typography
# already used throughout this repo's prose, not AI artifacts.
ASCII_AUTOFIX: dict[str, str] = {
    "\u00a0": " ",  # non-breaking space
    "\u2026": "...",  # horizontal ellipsis
    "\u00d7": "x",  # multiplication sign
    "\u2022": "-",  # bullet
    "\u2758": "|",  # light vertical bar
    "\u00a6": "|",  # broken bar
    "\u2192": "->",  # rightwards arrow
    "\u2190": "<-",  # leftwards arrow
    "\u21d2": "=>",  # rightwards double arrow
    "\u2194": "<->",  # left-right arrow
}
ASCII_AUTOFIX_RE = re.compile("|".join(re.escape(c) for c in ASCII_AUTOFIX))

# Characters with NO safe automatic ASCII replacement - box drawing, block
# and geometric shapes, misc symbols/dingbats, and emoji. These must never
# appear in this repo's markdown content (they previously broke the
# LaTeX/PDF export with "Missing character ... in font" warnings when used
# as ASCII-art diagrams in code fences). Flagged only, never auto-replaced -
# picking a plain-word substitute needs human judgment.
FLAG_CHAR_RE = re.compile(
    "["
    "\u2500-\u259f"  # box drawing, block elements
    "\u25a0-\u25ff"  # geometric shapes
    "\u2600-\u27bf"  # misc symbols, dingbats (checkmarks, weather, emoji-like)
    "\U0001f000-\U0001ffff"  # emoji and supplemental symbol planes
    "]"
)


def fix_word(word: str) -> str:
    lw = word.lower()
    if word in EXACT_EXCLUDE or lw in EXACT_EXCLUDE_CI:
        return word
    # Normalize known transposition typo even inside compounds
    # (e.g. Entscheidungshauefigkeit -> Entscheidungshaeufigkeit)
    # before the generic ae/oe/ue replacements run.
    word = re.sub(r"hauefig", "haeufig", word, flags=re.IGNORECASE)
    lw = word.lower()
    if lw in TRANSPOSITION_FIXES:
        replacement = TRANSPOSITION_FIXES[lw]
        if word[0].isupper():
            replacement = replacement[0].upper() + replacement[1:]
        return replacement
    if any(s in lw for s in SUBSTRING_EXCLUDE):
        return word
    if not CONTAINS_RE.search(word):
        return word
    new = word
    new = new.replace("Ae", "Ä")
    new = new.replace("ae", "ä")
    new = new.replace("Oe", "Ö")
    new = new.replace("oe", "ö")
    new = new.replace("Ue", "Ü")
    new = new.replace("ue", "ü")

    # Known "ss should be ß" German words that become adjacent to a
    # newly-introduced ö/ä (Größe/größer/größte, -mäßig/-mäße/gemäße...).
    new = re.sub(r"(Gr)össe", r"\1öße", new)
    new = re.sub(r"(gr)össe", r"\1öße", new)
    new = new.replace("mäss", "mäß")

    return new


def fix_ss(word: str) -> str:
    lw = word.lower()
    if lw in SS_TO_SZ_EXACT:
        replacement = SS_TO_SZ_EXACT[lw]
        if word[0].isupper():
            replacement = replacement[0].upper() + replacement[1:]
        return replacement
    # "schliessen/abschliessen/anschliessend/schliessbar/Toreschiessen" family:
    # German "ie" + long-vowel "ss" is always spelled "ieß" (schließen,
    # schießen, ...), never "iess".
    if "iess" in word:
        return word.replace("iess", "ieß")
    # "Aussen.../aussen..." (Außenbahn, Außenseite, Außenspann, Außenlinien,
    # ...) - "au" is a long diphthong, so "ss" is always "ß" here. Guarded to
    # the literal 6-letter "aussen" substring so it never matches unrelated
    # words like "Voraussetzung" or "Kernaussage" (which lack the trailing n).
    if "aussen" in lw:
        return word.replace("Aussen", "Außen").replace("aussen", "außen")
    return word


def protect_spans(text: str) -> tuple[str, dict[str, str]]:
    """Replace fenced code blocks, inline code spans, and markdown link
    targets with placeholders; return (protected_text, placeholder_map)."""
    placeholders: dict[str, str] = {}
    counter = [0]

    def _stash(m: re.Match[str]) -> str:
        key = f"\x00PROTECT{counter[0]}\x00"
        placeholders[key] = m.group(0)
        counter[0] += 1
        return key

    text = FENCE_RE.sub(_stash, text)
    text = INLINE_CODE_RE.sub(_stash, text)
    text = LINK_TARGET_RE.sub(_stash, text)
    text = EMAIL_RE.sub(_stash, text)
    return text, placeholders


def restore_spans(text: str, placeholders: dict[str, str]) -> str:
    for key, val in placeholders.items():
        text = text.replace(key, val)
    return text


def fix_text(
    original: str,
) -> tuple[str, list[tuple[str, str]], list[tuple[str, str]], list[str]]:
    changed_chars: list[tuple[str, str]] = []

    def _char_sub(m: re.Match[str]) -> str:
        old = m.group(0)
        new = ASCII_AUTOFIX[old]
        changed_chars.append((old, new))
        return new

    ascii_fixed = ASCII_AUTOFIX_RE.sub(_char_sub, original)

    protected, placeholders = protect_spans(ascii_fixed)
    changed_words: list[tuple[str, str]] = []

    def _word_sub(m: re.Match[str]) -> str:
        word = m.group(0)
        fixed = fix_ss(fix_word(word))
        if fixed != word:
            changed_words.append((word, fixed))
        return fixed

    new_protected = WORD_RE.sub(_word_sub, protected)
    new_text = restore_spans(new_protected, placeholders)

    flagged_chars = sorted(set(FLAG_CHAR_RE.findall(new_text)))
    return new_text, changed_chars, changed_words, flagged_chars


def iter_markdown_files(paths: list[Path]) -> list[Path]:
    files: list[Path] = []
    for p in paths:
        if p.is_dir():
            files.extend(sorted(p.rglob("*.md")))
        elif p.suffix == ".md":
            files.append(p)
    return files


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "paths",
        nargs="*",
        type=Path,
        default=[Path("doc-engine/source")],
        help="Markdown files or directories to scan (default: doc-engine/source)",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Report only, do not write changes; exit 1 if any file would change",
    )
    args = parser.parse_args()

    md_files = iter_markdown_files(args.paths)
    changed_files = 0
    flagged_files = 0
    for path in md_files:
        original = path.read_text(encoding="utf-8")
        new_text, changed_chars, changed_words, flagged_chars = fix_text(original)

        if new_text != original:
            changed_files += 1
            verb = "Would fix" if args.check else "Fixed"
            total = len(changed_chars) + len(changed_words)
            print(f"{verb} {path}: {total} replacement(s)")
            for old, new in sorted(set(changed_chars)):
                print(f"    {old!r} -> {new!r} (ASCII-preferred special character)")
            for old, new in sorted(set(changed_words)):
                print(f"    {old} -> {new}")
            if not args.check:
                path.write_text(new_text, encoding="utf-8")

        if flagged_chars:
            flagged_files += 1
            chars = ", ".join(f"{c!r} (U+{ord(c):04X})" for c in flagged_chars)
            print(
                f"DISALLOWED special character(s) in {path}: {chars} "
                "- reword manually, no automatic fix available"
            )

    if changed_files or flagged_files:
        if changed_files:
            print(
                f"\n{changed_files} file(s) {'need' if args.check else 'received'} umlaut/character fixes."
            )
        if flagged_files:
            print(
                f"{flagged_files} file(s) contain disallowed special characters - fix manually."
            )
        return 1
    print("No missing umlauts or disallowed special characters found.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
