"""Plan brief quality rules for CreatePlan / UpdatePlan."""
from __future__ import annotations

import re

# Brief is shown to end users before they confirm — light structure gates, no fixed section titles.
MIN_BRIEF_CHARS = 280
MIN_SECTION_HEADINGS = 2

_STEP_ENUM_PATTERN = re.compile(r"第\s*\d+\s*步")
_SECTION_HEADING_PATTERN = re.compile(r"^##\s+\S", re.MULTILINE)

_QUESTIONNAIRE_HEADINGS = (
    re.compile(r"^##\s*要解决什么", re.MULTILINE | re.IGNORECASE),
    re.compile(r"^##\s*为什么这样做", re.MULTILINE | re.IGNORECASE),
    re.compile(r"^##\s*与下方步骤", re.MULTILINE | re.IGNORECASE),
)


def validate_plan_brief(brief: str) -> str | None:
    """
    Return an error code string if brief fails quality bar, else None.
    Requires Markdown document shape (sections + paragraphs); no fixed section title names.
    """
    text = (brief or "").strip()
    if not text:
        return "brief_is_required"

    if len(text) < MIN_BRIEF_CHARS:
        return (
            f"plan_brief_too_short:need>={MIN_BRIEF_CHARS}_chars,got={len(text)};"
            " write a structured Markdown plan summary (task, why, deliverables)"
        )

    section_count = len(_SECTION_HEADING_PATTERN.findall(text))
    if section_count < MIN_SECTION_HEADINGS:
        return (
            f"plan_brief_needs_sections:need>={MIN_SECTION_HEADINGS}_##_headings,got={section_count};"
            " use task-specific ## sections (e.g. scope, approach, deliverables)"
        )

    if "\n\n" not in text:
        return (
            "plan_brief_needs_paragraphs:separate sections and paragraphs with blank lines;"
            " brief must be a readable Markdown document, not one dense block"
        )

    step_hits = _STEP_ENUM_PATTERN.findall(text)
    if len(step_hits) >= 2:
        return (
            "plan_brief_step_enumeration:do not list steps in brief;"
            " use steps[] for the todo list; brief is a structured summary only"
        )

    has_what = bool(_QUESTIONNAIRE_HEADINGS[0].search(text))
    has_why = bool(_QUESTIONNAIRE_HEADINGS[1].search(text))
    has_step_map = bool(_QUESTIONNAIRE_HEADINGS[2].search(text))
    if (has_what and has_why) or has_step_map:
        return (
            "plan_brief_questionnaire_template:avoid questionnaire-style ## headings;"
            " use task-specific section titles; details go in steps"
        )

    return None
