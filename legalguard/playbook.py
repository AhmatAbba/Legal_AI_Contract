"""Versioned, illustrative commercial-contract review rules (not legal advice).

Rules match local wording only, not enforceability or the entire agreement.
The original Phase 1 risk module remains available for baseline reproduction.
"""
from dataclasses import dataclass
import re

from legalguard.config import MIN_NOTICE_DAYS

VERSION = "1.0"

@dataclass(frozen=True)
class RuleFinding:
    rule_id: str
    level: str
    reason: str
    evidence: str
    action: str


def match(pattern, text):
    return re.search(pattern, text, re.IGNORECASE)


# These are retrieval cues, not confirmed classifications.
CUES = {
    "Termination": r"\b(?:terminat(?:e|es|ed|ion|ing)|cancel(?:lation|led|ed)?|bring\s+(?:this|the)\s+agreement\s+to\s+an\s+end)\b",
    "Liability": r"\b(?:liabilit(?:y|ies)|liable|limitation of damages)\b",
    "Indemnification": r"\bindemn\w*\b|\bhold\b[^.;]{0,70}\bharmless\b|\bduty to defend\b|\bdefend and reimburse\b",
}


def candidate_types(text):
    return [kind for kind, pattern in CUES.items() if match(pattern, text)]


EXCEPTIONS = r"\b(?:except|unless|notwithstanding|subject to|provided that|save for|other than|however)\b"
REDACTED = r"\[\s*(?:\*+|redacted|omitted)\s*\]|\[\s*\]"
CROSS_REFERENCE = r"\b(?:as (?:set out|defined|specified|provided) in|in accordance with)\s+(?:section|clause|article|schedule|exhibit)\b"
MUTUAL = r"\b(?:either party|each party|both parties|neither party)\b"
NO_NOTICE = r"\b(?:without (?:any |prior |written )*notice|no notice (?:is )?required|without (?:giving|providing) notice)\b"
NOTICE_DAYS = r"\b(\d+)\s*[- ]?\s*days?\s*(?:'|’)?\s*(?:prior\s+)?(?:written\s+)?notice\b|\bnotice\s+of\s+(?:at least\s+)?(\d+)\s*days?\b"
UNCAPPED = r"\b(?:unlimited liability|liability (?:is|shall be|will be) unlimited|no (?:financial )?(?:cap|limit) on (?:financial )?liability|liability (?:is|shall be|will be) (?:uncapped|not limited))\b|\bliability (?:shall|will) not be limited\b"
CAP = r"\b(?:not exceed|limited to|capped at|maximum liability(?: of| is)?)\s+(?:the\s+)?(?:[$€£]\s*\d[\d,.]*|(?:USD|EUR|GBP|RWF)\s*\d[\d,.]*|\d[\d,.]*\s*(?:USD|EUR|GBP|RWF)\b|(?:total\s+)?fees paid\b|contract value\b)"
BROAD = r"\b(?:regardless of (?:fault|negligence)|all claims of any kind|any and all losses)\b"


def assess_rule(kind, text):
    """Return a traceable finding; ambiguous wording defaults to Review."""
    text = " ".join(text.split())
    action = {
        "Termination": "Verify notice, symmetry and termination exceptions; consider revising the notice terms.",
        "Liability": "Verify the cap amount, covered losses, exclusions and cross-references.",
        "Indemnification": "Verify the parties, third-party scope, fault standard and defense obligations.",
    }.get(kind, "Review the original document manually.")
    prefix = {"Termination":"TERM", "Liability":"LIAB", "Indemnification":"IND"}.get(kind, "SCOPE")

    def result(code, level, reason, evidence=""):
        return RuleFinding(f"{prefix}-{code}", level, reason, evidence, action)

    if kind not in CUES:
        return result("00", "Review", "No supported clause type.")
    for pattern, description in [(REDACTED, "Redacted wording"), (EXCEPTIONS, "Exception or condition"), (CROSS_REFERENCE, "External clause reference")]:
        found = match(pattern, text)
        if found:
            return result("01", "Review", f"{description}; the full obligation cannot be verified by this rule.", found.group())
    if kind == "Termination":
        found = match(r"\b(?:breach|default|for cause|insolvency|immediate(?:ly)?)\b", text)
        if found:
            return result("02", "Review", "Possible special termination circumstance; ordinary notice rule may not apply.", found.group())
        found = match(NO_NOTICE, text)
        if found:
            if match(r"\b(?:may not|shall not|cannot|must not|is prohibited from|not permitted to)\b", text):
                return result("02", "Review", "Negated permission requires manual interpretation.", found.group())
            return result("03", "High", "Possible termination without notice deviates from the illustrative playbook.", found.group())
        matches = list(re.finditer(NOTICE_DAYS, text, re.I))
        if len(matches) == 1:
            found = matches[0]
            days = int(found.group(1) or found.group(2))
            if match(r"\b(?:not|no more than|up to|at most|maximum|within)\b", text):
                return result("02", "Review", "Notice wording may not establish a minimum.", found.group())
            if days < MIN_NOTICE_DAYS:
                return result("04", "High", f"Notice of {days} days is below the illustrative {MIN_NOTICE_DAYS}-day minimum.", found.group())
            if match(MUTUAL, text) and match(CUES[kind], text):
                return result("05", "Low", "Mutual notice wording appears consistent with the illustrative minimum.", found.group())
        return result("06", "Review", "Notice duration or mutuality could not be confirmed.", matches[0].group() if matches else "")
    if kind == "Liability":
        uncapped, capped = match(UNCAPPED, text), match(CAP, text)
        negated_unlimited = match(r"\bliability (?:shall|will) not be unlimited\b", text)
        if negated_unlimited:
            return result("02", "Review", "Negated unlimited liability does not establish an explicit cap.", negated_unlimited.group())
        if uncapped:
            if capped or match(r"\b(?:not unlimited|not uncapped|no unlimited|not have unlimited|shall not have unlimited)\b", text):
                return result("02", "Review", "Conflicting or negated cap language requires interpretation.", uncapped.group())
            return result("03", "High", "Possible uncapped liability deviates from the illustrative cap requirement.", uncapped.group())
        if capped and match(CUES[kind], text):
            if match(r"\b(?:not be limited|not limited|not capped|may exceed|shall exceed)\b", text):
                return result("02", "Review", "Conflicting or negated limitation wording.", capped.group())
            return result("04", "Low", "An explicit amount or cap basis appears present; adequacy is not assessed.", capped.group())
        return result("05", "Review", "An explicit financial cap could not be confirmed.")
    found = match(BROAD, text)
    if found:
        if match(r"\b(?:not|no obligation|does not)\b", text):
            return result("02", "Review", "Broad language appears with possible negation.", found.group())
        return result("03", "High", "Potentially broad indemnity exceeds the illustrative limited scope.", found.group())
    third = match(r"\bthird[- ]party claims\b", text)
    fault = match(r"\b(?:caused by|arising from|resulting from|arising out of)\s+(?:its\s+|the\s+indemnifying party's\s+|that party's\s+|its own\s+)?(?:negligence|breach|fault|wilful misconduct|willful misconduct)\b", text)
    if third and fault and match(MUTUAL, text) and match(CUES[kind], text) and not match(r"\b(?:not|no|all losses)\b", text):
        return result("04", "Low", "Mutual third-party and fault-linked wording appears present; verify scope.", f"{third.group()}; {fault.group()}")
    return result("05", "Review", "Mutuality, third-party scope or fault linkage could not be confirmed.")
