# Privacy and Security Design Notes

## Data Classification

- Uploaded immunization records, DOB, vaccine dates, and audit findings are sensitive student health data.
- `RecordN` is a pseudonymous identifier, not anonymization; it can still link records across the local workspace.
- DOB is treated as higher-risk data and separated from general workflow metadata.

## Implemented Demo Controls

- Data minimization: no name, student ID, login profile, manual age field, or DOB display.
- Purpose limitation: local DOB extraction is used only to calculate age and support vaccine-rule validation.
- Local-first extraction: DOB detection uses PDF text or local OCR, not Gemini.
- No inference: only explicitly labeled DOB values are accepted; vaccine dates are never used to guess age.
- Fail closed: missing/conflicting DOB, missing encryption configuration, or model failure stops the workflow.
- Encrypted DOB store: Fernet encryption with a key supplied outside source control.
- Secret management: Gemini and Flask secrets come from environment variables.
- Local exposure boundary: Flask listens on `127.0.0.1`, not the local network.
- Source-control controls: new uploads, generated results, `.env`, and private profile data are ignored.
- Logging minimization: profile values and detailed exception messages are not written to application logs.

## External AI Data Boundary

The DOB field is not separately added to the Gemini prompt, but the existing audit architecture sends the original PDFs to Gemini. Those PDFs may contain DOB, name, vaccine dates, and other identifiers. Therefore, local profile extraction and encrypted local storage do not make the overall audit local-only or de-identified.

The current demo should use synthetic or expressly authorized records. Production use requires institutional approval of the Gemini data flow and applicable vendor terms. If policy requires that DOB or identity never leave the device, a future version must redact the PDF locally or replace the document-level cloud audit with an approved local/enterprise processing path before any Gemini call.

## Important Regulatory Boundary

For a US university workflow, FERPA is likely central because student health records maintained by an educational institution are generally education records. HIPAA applicability depends on the institution, healthcare component, record holder, and transaction context. The demo must not claim legal compliance without review by IIT privacy/security counsel.

Before production use, the institution should determine applicable FERPA, HIPAA, Illinois privacy, breach-notification, and records-retention obligations. If Gemini or another vendor receives identifiable health records, the institution must also approve the vendor, data-use terms, retention settings, access region, and any required contract or business-associate terms.

## Production Gaps

- Authentication, role-based access, session expiry, and CSRF protection.
- Per-user authorization rather than possession of a case number.
- Managed encryption keys, key rotation, backup protection, and secure deletion.
- Defined retention periods and automated deletion for PDFs, results, logs, and backups.
- Consent/notice language and a process for access, correction, and appeal.
- Vendor data-flow review and controls preventing model training or unintended retention.
- Tamper-evident audit events that exclude document contents and DOB.
- Incident response, breach assessment, monitoring, and dependency scanning.
- Enforced reviewer identity, reason capture, and escalation for adverse or ambiguous decisions. The Demo has decision buttons but no authenticated accountability trail.

## Demo Operating Rules

- Use synthetic or expressly authorized test records only.
- Run on a controlled laptop and do not expose port 5000 to a network.
- Revoke any previously embedded Gemini key and issue a restricted replacement.
- Delete local uploads, audit outputs, encrypted profiles, and backups after the demo according to the team's agreed retention period.
