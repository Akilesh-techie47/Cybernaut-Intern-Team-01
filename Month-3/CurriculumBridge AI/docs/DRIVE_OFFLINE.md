# Offline Drive metadata staging

Use a private coordinator terminal and a privately held v1 JSON export.
Configure the approved root and scope attestation on the server. Independently
verify export scope and SHA256 through a trusted channel. No token is needed.
Keep the export and database outside source control. A snapshot does not prove
current permissions, freshness, rights, or curriculum equivalence.

Preview with manage.py import_drive_snapshot --actor COORDINATOR --snapshot-file PRIVATE_JSON --sha256 TRUSTED_SHA256.
After reviewing the preview, repeat with --commit --digest REVIEWED_DIGEST.
Staging is transactional, private and pending. It never reconciles or publishes.
Limits are 32 MiB, 15,000 documents, 1,000 folders and depth 12.
