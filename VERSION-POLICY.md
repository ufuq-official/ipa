# Version and variant policy

- Identify installed apps by actual IPA Bundle ID, not filename or channel.
- Compare numeric marketing version, then numeric build version. Never promote an older upload. Retain older versions in the version history.
- Distinct bundle IDs remain distinct catalog entries even if names match.
- Same bundle ID with conflicting variant tags, ambiguous version syntax, or a different binary at the same version/build is recorded in review-queue.json rather than replacing the live app.
- Existing manually curated names and icon overrides remain in effect.
- No binary modification or re-signing. Two variants with identical bundle IDs may not coexist in a signing client; do not invent bundle IDs.
- Telegram integration is not installed. Future ingest should preserve original filename, channel/message reference and verified thumbnail, and only ingest approved channels and redistributable files.
