"""Sample company security policy. Day 4+ can replace the lookup with RAG (ChromaDB).
Edit the text to match any policy you want to demonstrate."""

POLICIES = {
    "AWS_ACCESS_KEY": {"id": "SEC-01", "title": "Credential handling",
        "text": "Cloud credentials must never appear in documents or be shared with external systems.",
        "action": "Redact, then rotate the key."},
    "AWS_SECRET_KEY": {"id": "SEC-01", "title": "Credential handling",
        "text": "Cloud credentials must never appear in documents or be shared with external systems.",
        "action": "Redact, then rotate the key."},
    "PASSWORD": {"id": "SEC-02", "title": "Password protection",
        "text": "Passwords must not be stored in plain text in any document.",
        "action": "Redact and reset the password."},
    "AADHAAR": {"id": "PRV-01", "title": "Government ID protection",
        "text": "Aadhaar numbers are restricted personal data and must be masked before AI processing.",
        "action": "Redact before any AI use."},
    "PAN": {"id": "PRV-01", "title": "Government ID protection",
        "text": "PAN numbers are restricted personal data and must be masked before AI processing.",
        "action": "Redact before any AI use."},
    "CREDIT_CARD": {"id": "FIN-01", "title": "Payment data protection",
        "text": "Card numbers must not be stored or processed outside approved payment systems.",
        "action": "Redact before any AI use."},
    "EMAIL": {"id": "PRV-02", "title": "Contact information",
        "text": "Personal contact details need review before leaving the organisation.",
        "action": "Review, redact if personal."},
    "PHONE_IN": {"id": "PRV-02", "title": "Contact information",
        "text": "Personal contact details need review before leaving the organisation.",
        "action": "Review, redact if personal."},
}