# Semantic File Search Changelog

## [Simpler Engine Setup] - {PR_MERGE_DATE}

- Download the local engine installer directly from setup and follow separate engine and model installation steps.
- Retry the selected Apple Photos preview if a previous request is still in progress.
- Use Semantic Search Engine 0.7.5 to coordinate Core ML preparation after macOS updates while preserving existing models and indexes.

## [Initial Version] - 2026-11-03

- Search local documents, photographs, video scenes and sounds by meaning with on-device embeddings.
- Manage models, folders, exclusions and incremental indexing from Search Files.
- Include optional Apple Photos indexing, full-resolution photo copying and creation dates.
- Offer optional scheduled library updates with power conditions and pause/resume.
- Connect to a separately installed local engine with authenticated library requests; files and queries stay on the Mac.
