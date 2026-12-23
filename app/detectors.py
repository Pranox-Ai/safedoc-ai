"""Rule-based detectors. Each returns candidate matches; validators filter them."""
import re
from dataclasses import dataclass

from .validators import is_valid_aadhaar, is_valid_pan, luhn_valid

CRITICAL, HIGH, MEDIUM = "CRITICAL", "HIGH", "MEDIUM"


@dataclass
class Rule:
    category: str
    risk: str
    pattern: re.Pattern
    validator: object = None   # optional function(str) -> bool
    group: int = 0             # which regex group holds the sensitive value
    priority: int = 0          # higher wins when two matches overlap


RULES = [
    Rule("AWS_ACCESS_KEY", CRITICAL,
         re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"), priority=100),
    Rule("AWS_SECRET_KEY", CRITICAL,
         re.compile(r"(?i)aws_?secret_?(?:access_?)?key[ \t]*[:=][ \t]*['\"]?([A-Za-z0-9/+=]{40})(?![A-Za-z0-9/+=])"),
         group=1, priority=100),
    Rule("PASSWORD", CRITICAL,
         re.compile(r"(?i)(?<![a-z])(?:password|passwd|pwd)['\"]?[ \t]*[:=][ \t]*['\"]?(?!\[REDACTED\])([^\s'\"]{4,})"),
         group=1, priority=90),
    Rule("PASSWORD", CRITICAL,     # "the password is X": X must contain a digit or symbol
         re.compile(r"(?i)\b(?:password|passwd|pwd)[ \t]+is[ \t]+['\"]?((?=[^\s'\"]*[0-9@#$!%^&*])[^\s'\"]{3,}[^\s'\".,;])"),
         group=1, priority=90),
    Rule("AWS_SECRET_KEY", CRITICAL,
         re.compile(r"(?i)\bsecret[ _]key[ \t]*(?:->|=>|[:=])[ \t]*['\"]?([A-Za-z0-9/+=]{40})(?![A-Za-z0-9/+=])"),
         group=1, priority=95),
    Rule("EMAIL", MEDIUM,          # written as name [at] domain.com
         re.compile(r"(?i)\b[A-Z0-9._%+-]+ ?(?:\[at\]|\(at\)) ?[A-Z0-9-]+(?:\.[A-Z0-9-]+)*\.[A-Z]{2,}\b"), priority=50),
    Rule("AADHAAR", HIGH,
         re.compile(r"(?<!\d)(?<!\d[ -])[2-9]\d{3}[\s.-]?\d{4}[\s.-]?\d{4}(?![ .-]?\d)"),
         validator=is_valid_aadhaar, priority=80),
    Rule("PAN", HIGH,
         re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b"),
         validator=is_valid_pan, priority=80),
    Rule("CREDIT_CARD", HIGH,
         re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)"),
         validator=luhn_valid, priority=70),
    Rule("EMAIL", MEDIUM,
         re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), priority=50),
    Rule("PHONE_IN", MEDIUM,
         re.compile(r"(?<!\d)(?:\+91[\s-]?)?[6-9]\d{4}[ -]?\d{5}(?!\d)"), priority=40),
]


# A 10-digit number right after these words is a reference number, not a phone number.
_NOT_PHONE = re.compile(r"(?i)\b(?:tracking|order|ticket|invoice|ref(?:erence)?)\s*(?:no\.?|id|number|code)?\s*[:#-]?\s*$")


def find_matches(text: str, use_validators: bool = True):
    """Return [(category, risk, start, end, value, priority)] after validation and overlap removal."""
    found = []
    for rule in RULES:
        for m in rule.pattern.finditer(text):
            value = m.group(rule.group)
            if use_validators and rule.validator and not rule.validator(value):
                continue
            start, end = m.span(rule.group)
            if use_validators and rule.category == "PHONE_IN" and _NOT_PHONE.search(text[max(0, start - 30):start]):
                continue
            found.append((rule.category, rule.risk, start, end, value, rule.priority))

    # Overlap removal: keep the higher-priority (then longer) match.
    found.sort(key=lambda f: (-f[5], -(f[3] - f[2])))
    kept = []
    for f in found:
        if not any(f[2] < k[3] and k[2] < f[3] for k in kept):
            kept.append(f)
    kept.sort(key=lambda f: f[2])
    return kept