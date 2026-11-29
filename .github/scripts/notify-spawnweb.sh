#!/usr/bin/env bash
# Validate release identifiers before sending a repository_dispatch event to Spawnweb.
{ set +x; } 2>/dev/null
set -euo pipefail

if [[ ! ${RELEASE_TAG:-} =~ ^v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$ ]]; then
  echo 'Spawnweb sync skipped: tag is not a stable vMAJOR.MINOR.PATCH release.'
  exit 0
fi

repo_pattern='^[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9][A-Za-z0-9._-]*$'
canonical_source='Abhiix0/Spawn'
if [[ ${GITHUB_REPOSITORY:-} != "$canonical_source" ]]; then
  echo 'Spawnweb dispatch requires the canonical Abhiix0/Spawn publisher.' >&2
  exit 1
fi
if [[ ! ${SPAWNWEB_REPOSITORY:-} =~ $repo_pattern ||
      ! ${GITHUB_SHA:-} =~ ^[a-f0-9]{40}$ ]]; then
  echo 'Spawnweb sync requires valid source and destination repository names and a 40-char source commit.' >&2
  exit 1
fi

expected_version="${RELEASE_TAG#v}"
if [[ -f pyproject.toml ]]; then
  project_version=$(sed -n 's/^version = "\([^"]*\)"/\1/p' pyproject.toml | head -n 1)
  if [[ -n "$project_version" && "$project_version" != "$expected_version" ]]; then
    echo "Spawnweb sync aborted: pyproject.toml version '$project_version' does not match tag '$RELEASE_TAG'." >&2
    exit 1
  fi
fi

payload=$(jq -cn \
  --arg version "$expected_version" \
  --arg tag "$RELEASE_TAG" \
  --arg source "$canonical_source" \
  --arg commit "$GITHUB_SHA" \
  '{event_type: "spawn-release-published", client_payload: {$version, $tag, $source, $commit}}')

if [[ ${SPAWNWEB_DISPATCH_DRY_RUN:-false} == true ]]; then
  echo "Dry-run dispatch to $SPAWNWEB_REPOSITORY:"
  printf '%s\n' "$payload"
  exit 0
fi

if [[ -z ${GH_TOKEN:-} ]]; then
  echo 'The spawnweb-sync environment requires SPAWNWEB_DISPATCH_TOKEN or a GitHub App token.' >&2
  exit 1
fi

max_attempts=3
attempt=1
delay=5
while true; do
  if printf '%s\n' "$payload" | gh api --method POST "repos/$SPAWNWEB_REPOSITORY/dispatches" --input - >/dev/null; then
    echo "Dispatched spawn-release-published for $RELEASE_TAG ($GITHUB_SHA) to $SPAWNWEB_REPOSITORY."
    if [[ -n ${GITHUB_STEP_SUMMARY:-} ]]; then
      {
        echo "### Spawnweb Dispatch Sent"
        echo "- Target: \`$SPAWNWEB_REPOSITORY\`"
        echo "- Release tag: \`$RELEASE_TAG\` (\`$GITHUB_SHA\`)"
      } >> "$GITHUB_STEP_SUMMARY"
    fi
    exit 0
  fi
  if (( attempt >= max_attempts )); then
    echo "Spawnweb dispatch failed after $max_attempts attempts." >&2
    exit 1
  fi
  echo "Dispatch attempt $attempt failed; retrying in ${delay}s..." >&2
  sleep "$delay"
  attempt=$((attempt + 1))
  delay=$((delay * 2))
done
