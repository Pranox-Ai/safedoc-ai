# Sample Company Information Security Policy
Edit or add sections (each starts with "## ID Title"). The RAG index rebuilds on every start.

## SEC-01 Credential Handling
API keys, access keys, secret keys, tokens and other cloud credentials must never appear in documents, emails or chat messages, and must never be shared with external systems or AI services. If a credential appears in a document it must be removed immediately and the credential must be rotated. AWS access key IDs and secret access keys are critical secrets.

## SEC-02 Password Protection
Passwords, passphrases and PINs must not be written in plain text in any document, spreadsheet or note. A password found in a document must be redacted and the account password must be reset by the owner.

## PRV-01 Government ID Protection
Aadhaar numbers and PAN numbers are restricted personal identifiers. They must be masked or redacted before a document is shared outside the HR or finance team and before any AI processing. Government identity numbers may only be stored in approved systems.

## FIN-01 Payment Card Data
Credit and debit card numbers must not be stored or processed outside approved payment systems. Card numbers in documents must be redacted before sharing or AI processing, and only the last four digits may be retained.

## PRV-02 Personal Contact Information
Personal email addresses and phone numbers are personal data. They must be reviewed before a document leaves the organisation and redacted when they belong to customers or employees and are not needed.

## AI-01 Use of AI Assistants
Documents containing restricted data must be sanitised and verified before being processed by any AI assistant. Restricted data must never be sent to cloud AI services. Only locally hosted models that do not transmit data outside the device may be used with company documents.

## AI-02 Redaction Standard
Redaction must permanently remove the underlying content. Covering text with a black box is not acceptable. Every redacted document must be rescanned, and it may be released only when the rescan finds no sensitive items.

## GEN-01 Incident Reporting
If credentials, identity numbers or card numbers were already shared with an external party, report it to the security team within 24 hours, rotate the affected credentials and record the incident.