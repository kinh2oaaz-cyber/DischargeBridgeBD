# AI Safety

DischargeBridge BD uses an AI model (Groq) for one job: reading a discharge document into structured data and writing a plain-language explanation. Everything else - emergency guidance, warning-sign matching, access control - is deterministic and never depends on the AI.

## Principles

1. **Never invent medical information.** Missing fields are reported as missing, not filled in.
2. **No inferred dosages.** A dose appears only when written in the source.
3. **No prescribing or diagnosis.** The system transcribes and explains; it never recommends a medicine, dose or treatment.
4. **Preserve uncertainty.** Low confidence and unclear lines are surfaced to the user.
5. **Deterministic checks first and independently.** Emergency guidance and warning matching use regex rules, not the LLM.
6. **Structured output only.** The model must return JSON that passes strict Pydantic validation.
7. **Human confirmation.** Nothing the AI produced becomes part of the care plan until a person confirms it.

## Interpretation pipeline

```
source text (PDF text layer / OCR / pasted text)
  -> prompt-injection scan
  -> AI extraction (JSON mode) or deterministic fallback
  -> strict Pydantic validation (retry once, then fall back)
  -> date normalisation (non-dates are dropped and flagged)
  -> missing-field + ambiguity detection
  -> deterministic safety checks
  -> explanation (English; Bangla only when the AI actually wrote it)
  -> new version persisted with needs_review = true
  -> human review, correction and confirmation
```

### Validation and fallback

- The AI response is parsed as JSON and validated against `ExtractionContent`. On failure it is retried once with a repair hint; if it still fails, the deterministic fallback extractor is used and `ai_output_invalid` is added to `ambiguous_fields`.
- If the provider is unavailable (timeout, 429, 5xx) the API returns **503** and no extraction is stored. Nothing is fabricated.
- Without a `AI_API_KEY`, the deterministic extractor runs and the result is labelled `model_used: deterministic-fallback` with `needs_review: true`.

### Dates

Only explicit calendar dates written in the document are stored. Relative phrases ("after 7 days") are never converted into dates - they are flagged as ambiguous and left empty. Follow-up appointments are only created on confirmation when a date exists.

### Prompt injection

Document text is wrapped in `<discharge_document>` tags and declared as data. It is scanned for injection patterns ("ignore previous instructions", role tags, jailbreak phrases). Matches are recorded in `ambiguous_fields` and can never change system behaviour; the model is instructed to treat such text as content, and the output is validated regardless.

### Explanations and language honesty

- English explanation comes from the AI, or a factual deterministic summary without a key.
- Bangla explanation is shown only when the AI produced it. With no AI, the UI explicitly says the Bangla explanation is unavailable rather than inventing text.

## Warning signs and emergency path

- `POST /warnings/evaluate` is pure regex matching against warning rules - no model, no network.
- `GET /emergency-guidance` is served immediately and falls back to conservative 999 guidance if no rule is approved.
- Seeded warning rules are `in_review` until a clinician approves them; the API only serves approved rules and the evaluator labels unreviewed matches.

## Content review

Recovery guides and warning rules carry `review_status` (`draft` → `in_review` → `approved`/`retired`). Seeded content ships as `in_review`. Guide approvals write a `clinical_reviews` row so approval is recorded, never inferred.

## DxGPT clinical decision support (professionals only)

The professional portal can query **DxGPT** (Fundación 29) for differential diagnoses from a clinical description.

- It is available only to **verified professionals**, and only for records of their own hospital (when a record is referenced).
- Results are labelled "Unreviewed AI output" and shown with the provider's disclaimer ("not a medical device... not a diagnosis"). They are never shown to patients and never stored as a diagnosis.
- The clinical text and the returned diagnoses are not written to the audit log; only the provider and the suggestion count are recorded.
- The key stays server-side (`DXGPT_API_KEY`).

This is decision *support* for a clinician: the human remains responsible for the diagnosis.

## Stage 1: patient assistant and recovery tracking

- **Recovery tracking is patient-reported data.** The UI calls it "your own report, not a diagnosis"; pain is a 0-10 self-score and wound flags are what the patient sees. No AI interprets wound photos, and no text claims a wound is healthy or infected.
- **The warning engine always runs first** on a check-in, a wound note or an assistant message. It is regex-based and never calls DxGPT. An emergency match short-circuits the assistant: fixed escalation text is returned and the AI is not called at all.
- **Assistant context is minimised.** Only the patient's latest record, active medicines, next follow-up, pending-task count and last check-in are sent (capped at 1500 characters), and only for a patient the caller may access.
- **Answers are screened before display.** Patterns for stopping/changing medicines, dose increases, starting a new medicine by dose, false reassurance ("you are safe", "no need to see a doctor") and certain diagnoses cause the answer to be replaced by a safe fallback; the flags are stored on the message.
- **Provider failure is reported honestly**: the question is kept, the reply says the assistant is unavailable and points to the hospital or 999, and `provider_available` is false.
- **DxGPT differential diagnoses are clinician-only**, labelled "Unreviewed AI output", never shown to patients and never written into a diagnosis field.

### Provenance labels (assistant)

Every assistant message records what it was grounded on: `patient_record` only when patient context was actually sent, otherwise `general_information`, followed by any real provider citations. When an answer touches medicines or was screened, it carries a `verify_with_professional` flag. The UI displays these labels - it never claims clinician approval.

### Clinical review governance

Guide and warning-rule reviews record the reviewer's role and the review round. Only a **verified professional** can approve content; an administrator may comment, reject or retire it, but an administrator click is never treated as clinical approval. Retired content is removed from public lists.

## What the system never does

- Change or stop a medicine (only a human can, with a recorded reason).
- Create a follow-up without a date from the source.
- Claim an email was sent when SMTP did not accept it.
- Mark AI content as clinically verified.
- Diagnose, or replace emergency services.

## Testing

AI behaviour is tested with the provider monkeypatched (never a real network call): fallback extraction on realistic texts, relative-date handling, injection flagging, invalid AI output → fallback, provider unavailable → 503, version history, confirm idempotency, verify permissions, rate limiting.

## Limitations

- The AI path is implemented but was **not verified against the live provider** in this environment (no API key).
- Extraction quality depends on the document; OCR of Bangla images needs Tesseract Bengali data.
- Warning rules need local clinical sign-off before they should be trusted as approved content.
