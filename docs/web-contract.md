# Spawn release contract

The internal exporter writes a UTF-8 JSON envelope with a trailing LF. The
website consumes this as build-time input. Spawn owns CLI facts and tagged
technical documentation. Spawnweb owns routes, UI text, presentation, and
evidence captures.

## Version 1

| Field | Meaning |
|---|---|
| `contract.schemaVersion` | Structural version of the envelope. The current version is 1. |
| `contract.package` | Distribution name, version, and Python requirement. |
| `contract.commands` | Root invocation and supported commands, sorted by ID. Each entry has usage, ordered arguments and options sorted by ID. Option flags include aliases and secondary boolean flags. |
| `contract.templates` | Template IDs and registry lists, including framework-specific providers, CLI types, data types and extras. Custom is a separate interactive entry. |
| `contract.exitCodes` | Numerically sorted exit codes and meanings. Diagnose exit 9 represents a partial report even without `--fail-on`. Exit 8 requires a matching finding in a complete report. |
| `contract.documentation` | Logical identifiers mapped to tagged Markdown paths and optional GitHub heading fragments. |
| `contract.releaseReferences` | Upstream repository and PyPI project identity. |
| `provenance` | Either `source-only`, or `tagged-wheel` with the tag, peeled commit, wheel filename, and SHA-256. |

Option defaults are parser defaults. JSON `null` means there is no fixed
value at the parser boundary. Template and provider defaults resolved by
planning are the first item of each nonempty applicable registry list. An
empty registry list means that dimension does not apply. `choices: null`
means there is no enumerated global set in the contract. For example, the
template entry governs valid `--framework` values. A condition is an
authored constraint, intended for readers. Consumers should avoid treating
condition prose as executable input or assuming options can be combined
freely. Prefer Spawn's planner and release fixtures for execution checks.

Commands, flags, and templates can differ across Spawn versions while the
JSON structure stays at version 1. Review capability additions, removals,
and semantic changes before promoting a new release. Version 1 rejects
unknown object properties. A structural or field-semantics change requires
a new schema version and a reader migration. Support both schema versions
during a transition, pin validation to the declared version, and keep old
manifests immutable.

## Produce a release contract

1. Resolve the stable, published GitHub release and peel its tag to the
   upstream commit. Confirm the exact matching non-yanked PyPI wheel and
   obtain its expected SHA-256 from PyPI. Download and hash the wheel
   before installing it in a fresh virtual environment. Use the matching
   tag's locked runtime dependencies for reproducible CLI metadata.
2. Check out the tag in a clean Git checkout. If that tag lacks the
   exporter, use a separately pinned exporter revision which has been
   reviewed against the tag. Keep that exporter and output outside the
   tagged checkout. Run with the wheel environment's Python and the tag
   checkout path. Use a shell that preserves stdout bytes on redirection.

   ```sh
   "$WHEEL_PYTHON" /path/to/exporter/tools/export_web_contract.py \
     --source-root /path/to/clean/tag --tag "$TAG" --commit "$UPSTREAM_COMMIT" \
     --wheel "$WHEEL" --wheel-sha256 "$PYPI_SHA256" > "$CONTRACT_PATH"
   ```

   The exporter reads local inputs only. It verifies the passed digest,
   the tag and HEAD against the supplied commit, completeness of the
   package file list, and matching package bytes across Git, the wheel,
   and the installed distribution. For wheel resources included through
   Hatch's `force-include` mapping, it compares the bytes against the mapped
   file in the tagged source. It also checks package metadata.
   `tagged-wheel` describes that local evidence. The invoking consumer
   owns upstream release verification and must supply the independently
   obtained PyPI digest. A locally built rehearsal wheel cannot establish
   publication.
3. Validate against [the version 1 schema](web-contract.schema.json).
   A release can attach the resulting envelope as an external
   `spawn-web-contract.json` asset. Keep the envelope outside the wheel
   so the digest never refers to a file that contains itself. If no asset
   exists, repeat the same verified-tag and verified-wheel procedure.
   Validate asset provenance against the upstream inputs before use.
4. Resolve older releases using a reviewed, version-pinned exporter
   adapter or existing historical evidence. If a tag cannot be verified
   or the adapter is incompatible with it, retain the last verified
   snapshot and request review. Never fill in historical commands from
   a newer checkout.

For review and CI, `uv run --locked python tools/export_web_contract.py
--source-only` produces the [source sample](baseline/spawn-web-contract-source.json).
It may name a version that has already been published. Its origin remains
the checkout and it is ineligible for production promotion. Import support,
asset publication and update automation are separate changes.

## Documentation synchronization

Spawn is the authoritative source for CLI contracts, command references, report
schemas, and release changelogs. After updating canonical documentation in
`docs/` or CLI/template metadata in `src/spawn/`:

1. Run `uv run --locked pytest tests/test_docs.py tests/test_web_contract.py`
   and `uv run --locked ruff check . && uv run --locked ruff format --check .`.
2. Regenerate `docs/baseline/spawn-web-contract-source.json` whenever the
   contract output changes and review the diff before tagging a release.
3. In `Spawnweb`, synchronize against the verified tag via
   `npm run docs:import -- --spawn-root ../Spawn` (or `npm run release:sync`),
   review changes—especially curated articles marked `requiresVersionReview`—and
   run `npm run test:docs`, `npm run test:release`, `npm run lint`, and
   `npm run build`.

## Release automation handoff

Post-publish synchronization in `.github/workflows/publish.yml` (`notify-spawnweb`
job and `.github/scripts/notify-spawnweb.sh`) sends only `{version, tag, source,
commit}` to `Abhiix0/Spawnweb` after PyPI trusted publishing succeeds, skipping
prereleases and drafts. Automated dispatch stays disabled until `SPAWNWEB_SYNC_ENABLED`
is set to `'true'` and `spawnweb-sync` environment credentials are provisioned.
See `Spawnweb/docs/release-automation.md` for the full permission matrix, owner
setup checklist, and rollback runbook.


