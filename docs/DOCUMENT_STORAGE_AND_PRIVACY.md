# Document Storage and Privacy

## Where documents live

| Environment | Storage |
|---|---|
| Local development | `backend/storage/documents/<uuid>/<sha256><ext>` (outside the web root, git-ignored) |
| Render (free) | The instance filesystem - **ephemeral**: files are lost on redeploy or restart |
| Supabase | Not used for file storage yet (the database stores only metadata and paths) |

**Known limitation:** on the free Render plan, saved discharge papers do not survive a backend restart. Durable storage (Supabase Storage is the natural fit for this project) is the outstanding requirement. Metadata and confirmed instructions in the database are durable.

## Protection

- Uploads are validated by declared type **and** magic bytes (PDF header, Pillow decode for images) plus a size limit.
- Stored filenames are derived from the content hash inside a random directory - never from the user's filename - so paths cannot be guessed or traversed.
- Downloads require authentication and an access check on every request; the resolved path must remain inside the storage root.
- No document is ever served as a permanent public URL.

## Access rules

The patient owns the document. A caregiver sees it only with an active consent covering the scope, a professional only for their own hospital's records, and administrators through the audited admin surface. All checks are server-side.

## Gemini processing

Pages are sent to Google Gemini for reading (see GEMINI_INTEGRATION.md). Document contents and model payloads are never logged. Use synthetic documents for testing; do not upload papers you have no right to share.

## Deletion

Deleting a document row soft-deletes it and removes the stored file when no other row references it. Files on an ephemeral instance disappear with the instance.
