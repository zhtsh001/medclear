# MedClear - Vaccine Compliance Audit Demo

MedClear is a student-built local prototype that reviews a student's immunization PDF, presents the key compliance result, accepts supplementary vaccination evidence, and performs a final reconciliation review.

## Local Demo Flow

1. Create a pseudonymous `RecordN` case.
2. Upload the initial PDF.
3. The local Student Profile Agent reads an explicitly labeled DOB and Python calculates age.
4. If DOB cannot be identified, the audit stops. Age is never guessed from vaccine dates.
5. The initial Gemini audit runs against the IIT policy.
6. Upload supplementary evidence when needed and run the final audit.

The UI shows only profile detection status and detected age. DOB is not displayed and is stored only in an encrypted, Git-ignored local store.

## Main Components

- `app.py`: local Flask workflow and upload handling.
- `services/student_profile_extractor.py`: local PDF text/OCR DOB extraction and age calculation.
- `services/private_profile_store.py`: encrypted local DOB storage.
- `services/case_registry.py`: pseudonymous case metadata in `data/demo_cases.json`.
- `services/audit_bridge.py`: strict bridge to the existing audits; no sample fallback.
- `main.py`: initial Gemini compliance audit.
- `re_audit.py`: final multi-document reconciliation.
- `Policy_Extraction/policy_extraction.py`: policy-to-JSON extraction.

See `DEMO_ARCHITECTURE.md` for the complete flow, privacy boundaries, and failure rules.

## Setup

```bash
python3 -m pip install -r requirements-demo.txt
cp .env.example .env
python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Configure these values in `.env`:

```dotenv
GEMINI_API_KEY=replace_with_a_new_key
MEDCLEAR_PROFILE_KEY=replace_with_the_generated_fernet_key
FLASK_SECRET_KEY=replace_with_a_random_secret
```

Install Tesseract locally if scanned PDFs need OCR, then start the app:

```bash
python3 app.py
```

Open `http://127.0.0.1:5000`.

Never commit `.env`, uploaded medical documents, generated audit results, or the encrypted private profile store. Any Gemini key previously committed should be revoked in Google Cloud and replaced, because removing it from the current source does not invalidate the leaked credential or erase Git history.

## Contribute

Start by opening an issue describing the task you want to work on. Good first contributions include fictional PDF fixtures, upload recovery tests, clearer setup instructions, and usability feedback on the review workflow. Use fictional data only and never include medical records, personal identifiers, or secrets in issues or pull requests. MedClear is a prototype and is not an official Illinois Tech service.

## License

MedClear project-authored code is licensed under the [MIT + NO CLAUDE License (MITNC-1.0)](LICENSE). Third-party materials, including policy materials and dependencies, retain their respective licenses and are not relicensed here.
