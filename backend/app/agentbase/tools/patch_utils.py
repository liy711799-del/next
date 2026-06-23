from __future__ import annotations

import unicodedata
import re
from typing import List, Optional

class PatchError(RuntimeError):
    def __init__(self, message: str, details: Optional[dict] = None):
        super().__init__(message)
        self.details = details or {}

def _normalize_line(s: str) -> str:
    """
    Normalize a line for matching:
    - Ignore leading/trailing whitespace.
    - Standardize internal whitespace (collapse multiple to one).
    - Unicode normalization (NFC) for consistent CJK matching.
    """
    if not s:
        return ""
    # NFC normalization for CJK characters and other symbols
    s = unicodedata.normalize("NFC", str(s))
    # Collapse internal whitespace and strip
    return " ".join(s.split()).strip()

def _is_block_match(file_lines: List[str], start_idx: int, expected_lines: List[str]) -> bool:
    """
    Check if a block of lines matches starting from start_idx.
    """
    n = len(file_lines)
    m = len(expected_lines)
    if start_idx < 0 or start_idx + m > n:
        return False
    
    for j, exp in enumerate(expected_lines):
        actual_norm = _normalize_line(file_lines[start_idx + j])
        exp_norm = _normalize_line(exp)
        if actual_norm != exp_norm:
            return False
    return True

from dataclasses import dataclass
@dataclass(frozen=True)
class Hunk:
    old_start: int
    old_len: int
    new_start: int
    new_len: int
    lines: List[tuple[str, str]]  # (tag, text) tag in {' ', '+', '-'}


_HUNK_HDR_UNIFIED_RX = re.compile(r"^@@\s+-(\d+)(?:,(\d+))?\s+\+(\d+)(?:,(\d+))?\s+@@")



def parse_unified_diff(diff_text: str) -> list[Hunk]:
    """
    Parse a *single-file* diff into hunks.
    We intentionally ignore file headers (---/+++ or Cursor-style Begin/Update markers),
    and rely on hunk bodies only.

    Supported hunk headers:
    - Unified diff header: @@ -old_start,old_len +new_start,new_len @@
    - Context-only header: @@ ... (line numbers omitted; start hints default to 1)
    """
    if not isinstance(diff_text, str) or not diff_text.strip():
        raise PatchError("empty_diff")

    lines = diff_text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    hunks: list[Hunk] = []

    i = 0
    while i < len(lines):
        ln = lines[i]
        if not ln.startswith("@@"):
            i += 1
            continue
        m = _HUNK_HDR_UNIFIED_RX.match(ln)
        if m:
            old_start = int(m.group(1))
            old_len = int(m.group(2) or "1")
            new_start = int(m.group(3))
            new_len = int(m.group(4) or "1")
        else:
            # Cursor-style / context-only hunks: no line numbers available.
            old_start = 1
            old_len = 1
            new_start = 1
            new_len = 1
        i += 1
        body: list[tuple[str, str]] = []
        while i < len(lines):
            l2 = lines[i]
            if l2.startswith("@@"):
                break
            if l2.startswith(("--- ", "+++ ")):
                i += 1
                continue
            if not l2:
                # If it's the very last line of the diff and it's empty, ignore it.
                # Many LLMs/editors add a trailing newline.
                if i == len(lines) - 1:
                    i += 1
                    continue
                # Otherwise, treat as empty context
                body.append((" ", ""))
                i += 1
                continue
            tag = l2[0]
            if tag not in (" ", "+", "-"):
                # tolerate: treat unknown tag as context
                body.append((" ", l2))
                i += 1
                continue
            body.append((tag, l2[1:]))
            i += 1
        hunks.append(Hunk(old_start=old_start, old_len=old_len, new_start=new_start, new_len=new_len, lines=body))
    if not hunks:
        raise PatchError("no_hunks")
    return hunks


def _hunk_expected_old_lines(h: Hunk) -> list[str]:
    out: list[str] = []
    for tag, txt in h.lines:
        if tag in (" ", "-"):
            out.append(txt)
    return out


def _hunk_new_lines(h: Hunk) -> list[str]:
    out: list[str] = []
    for tag, txt in h.lines:
        if tag in (" ", "+"):
            out.append(txt)
    return out


def _find_hunk_position(file_lines: list[str], expected_old: list[str], *, start_hint_1based: int) -> int | None:
    """
    Find where expected_old matches in file_lines.
    Returns 0-based start index or None.
    """
    if not expected_old:
        return None
        
    n = len(file_lines)
    m = len(expected_old)
    
    # Stage 1: Search near hint
    hint0 = max(start_hint_1based - 1, 0)
    window = 500
    for i in range(window + 1):
        for pos in [hint0 - i, hint0 + i]:
            if _is_block_match(file_lines, pos, expected_old):
                return pos
        
    # Stage 2: Global search
    for s in range(n - m + 1):
        if _is_block_match(file_lines, s, expected_old):
            return s

    return None


def _find_all_hunk_positions(file_lines: list[str], expected_old: list[str]) -> list[int]:
    if not expected_old:
        return []
    n = len(file_lines)
    m = len(expected_old)
    out: list[int] = []
    for s in range(n - m + 1):
        if _is_block_match(file_lines, s, expected_old):
            out.append(s)
    return out


def apply_unified_diff(*, original_text: str, diff_text: str) -> str:
    """
    Apply a single-file diff onto original_text.
    """
    hunks = parse_unified_diff(diff_text)
    src = (original_text or "").replace("\r\n", "\n").replace("\r", "\n")
    file_lines = src.split("\n")

    offset = 0
    for idx, h in enumerate(hunks, start=1):
        expected_old = _hunk_expected_old_lines(h)
        matches = _find_all_hunk_positions(file_lines, expected_old)
        if len(matches) == 0:
            raise PatchError(f"hunk_failed:{idx}")
        if len(matches) > 1:
            # 1-based line numbers, for model disambiguation.
            match_lines = [m + 1 for m in matches[:20]]
            raise PatchError(
                "multiple_matches_found",
                {
                    "hunk_index": idx,
                    "match_count": len(matches),
                    "match_line_numbers": match_lines,
                    "hint": f"This hunk matches {len(matches)} times at lines {match_lines}. Please add more unique context lines in the hunk.",
                },
            )
        pos = matches[0]
        new_lines = _hunk_new_lines(h)
        file_lines = file_lines[:pos] + new_lines + file_lines[pos + len(expected_old) :]
        offset += (len(new_lines) - len(expected_old))

    return "\n".join(file_lines)
