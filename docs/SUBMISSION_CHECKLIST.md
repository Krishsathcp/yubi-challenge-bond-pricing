# Submission checklist

## Prepared in the workspace

- [x] [README.md](../README.md) contains Docker startup, the demo command and CLI instructions.
- [x] [SUBMISSION.md](../SUBMISSION.md) includes candidate details, technical evidence and the AI audit within the 800-word maximum.
- [x] [Dockerfile](../Dockerfile) builds the single-container application from digest-pinned images.
- [x] [Python lockfile](../uv.lock) and [frontend lockfile](../frontend/package-lock.json) are present.
- [x] [Source](../src/) and [tests](../tests/) are present.
- [x] [Sample data](../data/sample/) and [frozen financial fixtures](../data/reference/phase9_pricing.json) are present.
- [x] [Reproducible startup and one-command demo](REVIEWER_GUIDE.md) were verified against the Phase 11 image.
- [x] [Performance measurements](BENCHMARKS.md), [financial validation](VALIDATION_REPORT.md) and [AI assistance audit](AI_AUDIT_LOG.md) are documented.
- [x] The candidate passed all eight manual Docker-hosted browser checks on the release image. See the [verification record](DEVELOPMENT_STATUS.md#phase-13-manual-browser-verification).

## Pending for Phase 13 and final submission

- [ ] Confirm candidate metadata with the candidate before submission.
- [ ] Publish the repository and check reviewer access. Insert the verified GitHub URL in the report.
- [ ] Identify the frozen commit SHA and fill the report placeholder. Use the intended submission snapshot when verifying it.
- [ ] Build and run the reviewer workflow from a clean checkout of the intended snapshot. Verify that assets, locks and fixtures are tracked and available.
- [ ] Recount the complete report after filling the publication metadata.
- [ ] Confirm the organizer's current submission channel, required attachments and deadline from candidate-provided instructions. The inspected workspace supplies no verified portal or email destination.
- [ ] Submit through the confirmed channel and retain delivery evidence.

From the repository root in PowerShell, count all whitespace-separated tokens, including headings, Markdown markers, metadata and table cells.

```powershell
((Get-Content SUBMISSION.md -Raw) -split '\s+' | Where-Object { $_ }).Count
```
