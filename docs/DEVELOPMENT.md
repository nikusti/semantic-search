# Development and release builds

These instructions are for contributors building from source. End users should use the [ready-to-use installation](INSTALL.md).

## Source setup

Use Apple silicon, macOS 26+, Python 3.12 and Node.js 22.14+. The lock file selects MLX 0.32.3 wheels built for macOS 14 because its macOS 26 wheels require 26.2. Use a clean runtime and codec build directory when changing deployment targets. FFmpeg and Poppler are optional for the legacy command-line decoder path; the packaged engine uses PyAV and PDFium instead.

```sh
brew install python@3.12 node ffmpeg poppler
gh repo clone nikusti/semantic-search
cd semantic-search
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install --no-deps -r requirements.lock.txt
python -m pip install --no-deps -e .
python scripts/configure.py --root "$HOME/Documents"
./scripts/start.sh
```

For this development service, enter `http://127.0.0.1:8765` in the extension's optional Custom Local Service preference. The packaged engine uses port 8766 and shared configuration instead. Do not run two services indexing the same database concurrently.

To test Apple Photos from source, build its native helper with `python scripts/build_photos.py` before connecting the library. This requires Xcode Command Line Tools. The helper requests its own macOS Photos permission; tests use synthetic data and do not require access to a real library.

## Console use without a launcher

The service and CLI can run without Tinycast or Raycast. After extracting the ready package, extract `assets/runtime.zip` with macOS Archive Utility. Use its embedded `python/bin/python3.12`; a system Python installation is unnecessary. Run `python3.12 -I -B -m tinysearch.runtime` to start the service and create shared settings. Configure folders/model through the local `/v1/settings` API or the generated `config.toml` before indexing. This is an advanced flow; launcher setup is the ordinary user path.

For an already configured engine, use the embedded executable with the shared config:

```sh
python3.12 -I -B -m tinysearch --config "$HOME/Library/Application Support/Semantic Search/config.toml" status
python3.12 -I -B -m tinysearch --config "$HOME/Library/Application Support/Semantic Search/config.toml" index
python3.12 -I -B -m tinysearch --config "$HOME/Library/Application Support/Semantic Search/config.toml" search "data migration"
```

Here `python3.12` means the path to the embedded executable, not a requirement to install a system interpreter. The service must be running; the CLI sends requests to it over loopback. The release intentionally does not install a global CLI or shell startup item.

## Extension development

```sh
cd extension
npm ci --ignore-scripts
npm run check
npm test
npm run build
```

Tinycast can import `extension/dist`. Raycast developers can use `npm run dev` or `npm run build:raycast`. The automatic engine requires the runtime assets generated below; a source checkout intentionally excludes binary runtime assets.

`npm run check` first generates manifest types with the official Raycast compiler into ignored `.build/extension-typecheck`, then checks source and tests. `npm test` runs runtime-installation and UI regression tests with a mocked launcher and local API; it does not start a launcher or touch your library. Store packages reuse the same UI regression suite.

## Tests

```sh
python -m pytest -q
```

Tests create synthetic files and fake inference workers. The packaged decoder tests exercise real PDF, video and audio decoding without Homebrew tools. CI installs the lightweight `requirements.testing.txt`, audits staged source, and runs Python tests, the extension tests, typechecking and the Tinycast build. Apple's VideoToolbox preview encoding is tested on a separate macOS runner; the remaining service tests run on Linux. CI does not download model weights.

## Build a ready-to-use release

From the repository root on an Apple silicon Mac:

```sh
python scripts/build_runtime.py
python scripts/package_native_sources.py
cd extension
npm ci --ignore-scripts
npm run check
npm test
npm run build
npm run bundle:raycast -- -o ../../semantic-search-v0.7.4.rayext
cd ..
python scripts/package_release.py --raycast ../semantic-search-v0.7.4.rayext
```

The runtime build also requires Xcode Command Line Tools (Swift, clang, make and pkg-config). It compiles the Core ML bridge and rebuilds PyAV against LGPL-only FFmpeg; `--no-deps` intentionally omits unused GPL codec wheels. Complete native dependency source archives and build recipes accompany binary releases.

The runtime builder verifies the pinned portable Python archive, installs pinned libraries, copies the service, preserves third-party license files and removes local build metadata and bytecode. Its outputs are ignored `extension/assets/runtime.zip` and `runtime-manifest.json`. The extension verifies the archive SHA-256 before extracting it atomically into shared storage.

The installer compiles a Python bytecode cache locally, once per runtime, before finalizing the installation. Cache entries use the final install path for tracebacks. Workers can read this cache even with `-B`, avoiding repeated source parsing while model workers still exit after inactivity. The distributable archive contains no bytecode or user paths.

The release packager creates a prebuilt ZIP for Tinycast and Raycast and cleans source maps out of the official Raycast bundle, preventing build-machine source paths from appearing in distributed files. It produces SHA-256 checksums next to the archives. Models, indexed files, configuration and personal libraries are never release inputs.

Before uploading, stage the intended source and run `python scripts/check_release.py`. Test a fresh archive installation with empty settings and a minimal `PATH`; test model inference on Metal separately. Keep all local smoke-test data in ignored `.build` or a temporary directory.

## Downloaded-installer smoke test

Run `python scripts/smoke_installer.py --installer /path/to/installer.zip --work /path/to/new-test-folder --models-copy-from /path/to/downloaded/models` on Apple silicon. The work folder must be new and the test port unoccupied. It runs the installer's own core with a minimal system PATH, verifies fresh/repeat installation, and starts the embedded Python engine. Optional built-in model copies exercise synthetic text/photo indexing and search, PDF/photo previews, unchanged-vector reuse, incremental edits/deletion, exclusions, one-minute unloading, restart and model deletion with index preservation. Models are copied with APFS clones, never changed at the source; Complete text/vision Core ML assets and processor checksums are checked before settings are applied. Hugging Face offline mode is enabled; incomplete copies are rejected instead of downloading missing assets. Without model copies, it checks installation and an empty engine only. For version 0.7.0, an optional `--launcher-owner-report /path/to/local-probe-report.json` also verifies opt-in scheduling, saved pause/resume, due incremental updates, schedule persistence across restarts and rejection of a removed synthetic extension. The report must come from a currently running native launcher; only the test's synthetic marker folder and independent storage are changed.

This is fresh isolated storage on the test Mac, not a separate macOS account or factory-clean device. A Gatekeeper assessment is separate: unsigned installer opening can require user approval.

## Architecture

The bundled launcher installs its included runtime once; the Store variant discovers an explicit companion installation. Both start the same detached local Python service. A filesystem installation lock serializes extraction across launchers. The service holds its own lock, so concurrent command launches cannot start duplicate engines for one storage folder.

Core ML preparation uses one persistent kernel file lock per model across compilation, processor setup and all encoder groups. Repeated foreground openings wait for the current preparation and recheck the OS/bridge marker under the lock. Native helpers inherit the lock descriptor, so termination of a Python owner cannot permit overlapping preparations. A helper surviving a forcibly terminated owner retains the lock until it exits; waiting clients time out rather than remove a live lock. The readiness probe is read-only, and failed preparation never publishes a success marker.

The parent service remains available while inference workers load on demand and exit after inactivity. Query/session activation loads text only, preserving the configured index identity. An image/video operation replaces that worker with a combined text/vision worker. During a pinned indexing pass it is reused for text and vision, then released; a query outside indexing returns to text-only. Previous workers exit before replacement. The audio worker is loaded only for indexing sound. Bounded decoder subprocesses use the bundled PyAV/FFmpeg libraries and PDFium, with operation timeouts. The HTTP API accepts loopback requests and rejects browser origins. Starting with 0.7.1, library requests also require the installation token from `auth-token` in configured storage. The CLI reads it automatically. For a custom service using separate storage, set the extension's **Custom Service Token File** preference to that storage's absolute `auth-token` path; leave it blank for the usual shared storage. Minimal `/v1/info` identity discovery remains public.

The Core ML bridge source is in `native/coreml`; vendor code retains its Apache-2.0 license and provenance. Verified pinned Core ML artifacts and processor files are listed in `tinysearch/coreml_assets.json`. Media has bounded input sizes: at most 10 seconds per audio window, 3 video frames and 512 input tokens. MLX and Core ML have separate vector spaces. Model profiles restore each backend's settings; index reuse compares model revision, dimensions and chunk pipeline before copying unchanged vectors.

Core ML text functions load on demand: single inputs select `embed_32`, `embed_48`, `embed_64`, `embed_128`, `embed_256` or `embed_512`; document batches retain the original `pack_256` inputs and ordering. Each function is cached until its worker exits. Model setup explicitly warms all seven functions with predictions. Runtime installation and service startup also check existing downloaded text assets offline. Preparation markers include model revisions, the helper checksum and OS build, so ordinary restarts reuse specialization. This loading change does not alter vector or index identity. MLX follows its existing loading path.

Maintainers can verify native text-vector parity against a previous bridge without downloading weights:

```sh
python scripts/check_coreml_inference.py --model /path/to/coreml-assets --helper /path/to/new-bridge --baseline-helper /path/to/previous-bridge
```

This optional macOS check exercises all six text lengths and mixed packed document batches using synthetic text. Keep model assets and local benchmark output outside Git.

Core ML storage and index identity also include a hash of the complete text/vision/audio/processor manifest. Updated artifacts receive separate model folders and indexes, including updates that leave the text model revision unchanged. Existing experimental Core ML folders predating this manifest require a one-time verified migration or new index; they are preserved. The optional `reference` source extra installs the old PyTorch comparison backend. It is omitted from ready packages; Torch remains for upstream media preprocessing, while inference uses MLX or Core ML.

## Release review checklist

After every release, review the repository description, README, installation guide, usage/model options, troubleshooting, Store status and roadmap against the shipped code. Update stale claims before announcing the release. Keep the README short; detailed behavior belongs in linked guides.

- Verify version numbers and download links with `python scripts/check_documentation.py`.
- Audit intended tracked/staged source with `python scripts/check_release.py`; inspect the actual archives as well. Never use personal library data in documentation, screenshots or tests committed to Git.
- Confirm privacy/network behavior, supported models and their separate index identities. Preserve upstream license notices and matching native source archives.
- Run the relevant service, native and extension checks and a fresh package installation. Record remaining limitations; do not describe planned features as shipped.
- Before a release or Store PR update, have an independent reviewer inspect the exact candidate changes since the last submitted version. Reproduce actionable findings, add regression coverage, and request another review after fixing them. Review pending requests/polling, in-flight indexing, offline and retained sources, and combinations of content switches. Record the reviewed commit and unresolved limitations; passing tests alone do not complete this step.
- Before public distribution, complete an independent privacy/license review of source, history and release assets, plus Store requirements and installer signing checks.

CI runs documentation checks on changes and again when a GitHub release is published. Automated checks supplement this review; they do not judge every prose claim.

## Companion and Store builds

Version 0.5.0 includes an unsigned companion installer and a Store preparation package. Its native installer and small Store package are built with `scripts/build_installer.py` and `scripts/build_store.py`; see [Store packaging](STORE.md) for the ordered build, signing and validation steps. The Store package reuses the same Search/Manage Library components, rather than maintaining a second engine. Model downloads and existing index identities are unchanged.

Run the generated Store package's official `npm run build` and `npm run lint`. The author must be the actual Raycast username, not necessarily the GitHub handle. A local development build does not publish anything. Clearly disclose unsigned companion distribution during Store review. Never submit private test data. Developer ID signing/notarization improve macOS installation but are not a documented prerequisite for submitting a Raycast PR.

## Automatic indexing

The 0.7.0 `automatic-index` command is a short no-view background command with a 15-minute launcher interval. It checks opt-in preferences and asks the engine to start a due pass. It never waits for indexing or runs installation/preparation. Launcher activation is explicit. The default bundled service reads its saved opt-in state before starting; a custom local service supplies its own preferences.

`tinysearch.automatic` persists schedule and continuation state atomically in the chosen storage folder. Its monitor exists only during an authorized job, verifies launcher process birth and extension directory identity, and applies automatic power conditions. Native owner discovery uses macOS `ps`, `stat` and PlistBuddy, including when Tinycast omits filesystem identity fields. No administrative privileges or LaunchAgent are needed. Tests cover concurrent hosts, interruption before acquiring the index lock, early resume, cancellation races, power changes and restart recovery with synthetic files.

Keep native host/sleep/power tests separate from simulated state transitions. Test an actual scheduled launcher invocation, verify that the command finishes promptly while the engine job can continue, and remove temporary test extensions afterward. Do not change a user's model, sources, real index or automatic opt-in to test the candidate.
