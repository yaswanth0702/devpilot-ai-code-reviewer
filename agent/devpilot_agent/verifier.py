"""Guardrail between the model and the developer.

LLM reviewers tend to (a) comment on lines the PR didn't touch, (b) hallucinate file paths,
(c) repeat themselves and (d) flood PRs with low-value nits. The verifier enforces hard rules
so that only grounded, actionable comments get posted. Every drop is recorded with a reason,
which feeds the eval report.
"""
from __future__ import annotations

from dataclasses import dataclass
import re

from .diff_parser import FileDiff
from .models import DroppedComment, ReviewComment, Severity

_SEVERITY_RANK = {Severity.critical: 0, Severity.major: 1, Severity.minor: 2, Severity.nit: 3}


# Match only well-defined defect signatures at the same changed line. Do not
# collapse unrelated bugs solely because they share a location or vocabulary.
_ROOT_PATTERNS = {
    "zero_division": r"zero[ -]?division|division by zero|divide by zero|divid(?:e|ing) by zero|denominator (?:is|can be) zero",
    "sql_injection": r"sql injection|sql[ -]injection",
    "quadratic_scan": r"o\(n\s*(?:\^2|²|\*\*2)\)|quadratic (?:time|scan|loop|complexity)",
}


def root_signature(comment: ReviewComment) -> str | None:
    body = comment.body.lower()
    for root, pattern in _ROOT_PATTERNS.items():
        if re.search(pattern, body):
            return root
    return None


@dataclass
class VerifierConfig:
    min_confidence: float = 0.5
    max_comments: int = 12
    allow_nits: bool = False
    snap_distance: int = 2  # move a comment onto the nearest added line if it's this close
    min_body_chars: int = 15


def verify(
    comments: list[ReviewComment], diff: dict[str, FileDiff], cfg: VerifierConfig | None = None
) -> tuple[list[ReviewComment], list[DroppedComment]]:
    cfg = cfg or VerifierConfig()
    kept: list[ReviewComment] = []
    dropped: list[DroppedComment] = []

    def drop(c: ReviewComment, reason: str) -> None:
        dropped.append(DroppedComment(comment=c, reason=reason))

    for c in comments:
        fd = diff.get(c.path)
        if fd is None:
            drop(c, "file_not_in_diff")
            continue
        if c.line not in fd.added_lines:
            nearest = min(fd.added_lines, key=lambda n: abs(n - c.line), default=None)
            if nearest is not None and abs(nearest - c.line) <= cfg.snap_distance:
                c = c.model_copy(update={"line": nearest})
            else:
                drop(c, "line_not_changed")
                continue
        if c.confidence < cfg.min_confidence:
            drop(c, "low_confidence")
            continue
        if c.severity == Severity.nit and not cfg.allow_nits:
            drop(c, "nit_filtered")
            continue
        if len(c.body.strip()) < cfg.min_body_chars:
            drop(c, "not_actionable")
            continue
        kept.append(c)

    # Prefer the strongest grounded candidate, rather than whichever specialist
    # happened to return first. Cross-category matches require a shared root.
    kept.sort(key=lambda c: (_SEVERITY_RANK[c.severity], -c.confidence))
    unique = []
    for c in kept:
        same_line = [prior for prior in unique if prior.path == c.path and prior.line == c.line]
        root = root_signature(c)
        if any(prior.category == c.category and
               (not root or not root_signature(prior) or root == root_signature(prior))
               for prior in same_line):
            drop(c, "duplicate")
        elif root and any(root_signature(prior) == root for prior in same_line):
            drop(c, "semantic_duplicate")
        else:
            unique.append(c)
    for c in unique[cfg.max_comments:]:
        drop(c, "over_limit")
    return unique[:cfg.max_comments], dropped
