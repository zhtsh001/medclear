# MedClear Demo Architecture

## 1. Product Goal

MedClear is a local Grainger Prize demo for a two-sided student vaccine-document review:

1. Create a pseudonymous `RecordN` case.
2. Upload the initial immunization PDF.
3. Detect an explicitly labeled date of birth locally and calculate age locally.
4. Run the initial Gemini compliance audit and create a student action plan.
5. Let university staff inspect AI evidence and make the final decision.
6. Upload supplementary vaccination evidence when requested and run final reconciliation.

The demo separates a Student Portal from a School Review Console. There is no real login, cloud deployment, automatic redaction, notification service, or sample-result fallback.

## 2. Product Roles and Responsibilities

### Student

- Create or reopen a pseudonymous case.
- Upload the initial immunization record.
- See detected age/status and a plain-language action plan.
- Submit follow-up receipts or updated lab results.
- See whether school review is pending, follow-up is requested, or clearance is approved.

### University health reviewer

- Monitor the full case queue and review status counts.
- Open AI-reviewed evidence, confidence, authenticity findings, and exceptions.
- Compare initial and reconciled vaccination timelines.
- Approve clearance or request student follow-up.

### AI agent layer

- Detect the student profile locally and calculate age.
- Audit the initial PDF against structured policy.
- Reconcile the original and supplementary records.
- Recommend an outcome while leaving the final decision with university staff.

## 3. Processing Flow

```text
Browser (PDF only)
  -> Flask app on 127.0.0.1
  -> save RecordN.pdf locally
  -> Student Profile Agent (local PDF text, then local OCR if needed)
  -> explicit DOB found?
       no  -> stop: "无法从文档识别出生日期"
       yes -> calculate age locally for the audit date
  -> encrypt DOB in data/private/student_profiles.enc
  -> save age and detection status in data/demo_cases.json
  -> Gemini audit bridge (no fallback)
  -> Student Portal: action plan and status
  -> School Console: evidence review and human decision
  -> Student Portal: final outcome
```

The profile agent never sends DOB extraction to an external model and never infers age from vaccine dates. Conflicting, missing, unsupported, future, or implausible birth dates stop the flow.

The later audit step still sends the original PDF to Gemini, so Gemini may process any identifiers already printed in that PDF. The application does not add DOB separately to the model prompt. See `PRIVACY_AND_SECURITY.md` for this external-data boundary.

## 4. Technical Layers

### Presentation layer

- `templates/index.html`: role-selection landing page.
- `templates/student_home.html` and `student_case.html`: student submission and action flow.
- `templates/school_dashboard.html` and `school_case.html`: reviewer queue, evidence, and decisions.
- `_audit_detail.html`: reusable school-only audit evidence component.
- There is no age or DOB input, and DOB is never rendered.

### Application layer

- `app.py`: routes, PDF validation, flow control, and privacy-safe user messages.
- Upload size is capped at 20 MB and the app binds only to localhost.

### Student profile layer

- `services/student_profile_extractor.py`: local text extraction and optional local Tesseract OCR.
- It accepts only a DOB adjacent to an explicit `Date of Birth`, `Birth Date`, or `DOB` label.
- Python calculates age from DOB and the current audit date.

### Private data layer

- `services/private_profile_store.py`: encrypted local DOB store using Fernet.
- `MEDCLEAR_PROFILE_KEY` is required; the encrypted file is ignored by Git.
- `data/demo_cases.json` stores only age, detection metadata, paths, and workflow state.

### Audit layer

- `services/audit_bridge.py`: strict adapter to the existing audit scripts.
- `main.py`: initial compliance audit.
- `re_audit.py`: final reconciliation audit.
- No sample fallback is available. Missing credentials or model failures stop the audit.

### Policy layer

- `Policy_Extraction/IIT_policy.txt`: source policy.
- `Policy_Extraction/IIT_vaccine_policy.json`: structured policy used by audits.
- `Policy_Extraction/policy_extraction.py`: optional policy regeneration script.

## 5. Case and File Mapping

`RecordN` is the pseudonymous linking key for the demo:

- Initial PDF: `Immunization_Records/RecordN.pdf`
- Supplement: `Immunization_Records/Supplementary_MaterialsN.pdf`
- Initial result: `IIT_RecordN_Result.json`
- Final result: `IIT_RecordN_Final_Audit.json`
- Workflow metadata: `data/demo_cases.json`
- Encrypted DOB: `data/private/student_profiles.enc`

Runtime uploads, results, `.env`, and encrypted profiles are excluded from new Git tracking. Files already tracked by Git remain tracked until the team deliberately removes them from version control.

The Case registry also stores the school review state (`pending`, `approved`, or `action_required`) and the stage reviewed. This is a Demo workflow state, not a legally sufficient audit log.

## 6. Failure Rules

- No explicit DOB: stop and display `无法从文档识别出生日期`.
- Conflicting or invalid DOB: stop; do not guess.
- Local OCR unavailable for a scanned PDF: stop; install Tesseract before retrying in a new case.
- Private encryption key missing or invalid: stop before audit.
- Gemini key missing, request fails, or response is invalid: stop; do not substitute sample data.
- Supplement upload is blocked until profile detection and initial live audit succeed.

## 7. Local Setup

```bash
python3 -m pip install -r requirements-demo.txt
cp .env.example .env
python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Set the generated value as `MEDCLEAR_PROFILE_KEY` in `.env`, add a newly issued `GEMINI_API_KEY`, and set a random `FLASK_SECRET_KEY`. Scanned PDFs also require a local Tesseract installation.

Start the app:

```bash
python3 app.py
```

Open `http://127.0.0.1:5000`.

## 8. Demo Versus Production

The role split is currently navigational, not authorization. It makes the Grainger Demo understandable without pretending to be production-ready.

A production version still needs:

- SSO and enforced role-based authorization for students and staff.
- Durable workflow/database storage, immutable decision history, and reviewer identity.
- Student notifications, deadlines, reminders, and an appeal/escalation path.
- Policy versioning, reviewer overrides with reasons, and model quality monitoring.
- Institutional legal review, approved vendor agreements, retention/deletion rules, incident response, managed encryption keys, and an approved hosting environment.
