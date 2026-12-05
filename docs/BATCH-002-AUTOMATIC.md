# Planned Batch 002 — one guarded automatic execution

Schedule: December 5, 2026, 03:37 ET (08:37 UTC). GitHub may delay scheduled workflows. The cron is calendar-day based and annual, not a recurring daily downloader; the guard permits only one post-cutoff main-branch attempt until a new reviewed plan is committed. A manual dispatch before the cutoff or a rerun cannot acquire files. Do not remove guard merely to retry.

Acquisition: 18 queued Kenney packs, models-first scope. Conservative 250 MiB archive-transfer cap (within the owner-authorized 350 MiB), 100 MiB per archive, existing identity exclusion and ZIP CRC. Repository unexpired artifact ceiling 450 MiB including planned batch transfer cap. This is only a conservative repository storage guard, not account-wide billing visibility or a guarantee of zero artifact storage charges. Use public-repository standard runner only; no paid runner or services authorized. Raw temporary artifacts are unreviewed. The 33-material pilot remains available until Dec 18; review and retain selected items durably before expiry. Future batches require reviewed catalog and retention decisions; do not just repeatedly reacquire.

The inventory is printed to the job log as well as included in the artifact for independent evidence even when binary retrieval is unavailable. No game or Viewer branch changes.

GitHub documentation: https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows ; https://docs.github.com/en/actions/concepts/billing-and-usage .
