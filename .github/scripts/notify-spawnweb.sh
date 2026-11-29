#!/usr/bin/env bash
# Validate the release identifiers before sending a repository_dispatch event.
set -euo pipefail

if [[ ! ${RELEASE_TAG:-} =~ ^v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$ ]]; then
  echo 'Spawnweb sync skipped: tag is not a stable vMAJOR.MINOR.PATCH release.'
  exit 0
fi

repo_pattern='^[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9][A-Za-z0-9._-]*$'
if [[ ! ${SPAWNWEB_REPOSITORY:-} =~ $repo_pattern ||
      ! ${GITHUB_REPOSITORY:-} =~ $repo_pattern ||
      ! ${GITHUB_SHA:-} =~ ^[a-f0-9]{40}$ ]]; then
  echo 'Spawnweb sync requires valid source and destination repository names and a source commit.' >&2
  exit 1
fi

payload=$(jq -cn \
  --arg version "${RELEASE_TAG#v}" \
  --arg tag "$RELEASE_TAG" \
  --arg source "$GITHUB_REPOSITORY" \
  --arg commit "$GITHUB_SHA" \
  '{event_type: "spawn-release-published", client_payload: {$version, $tag, $source, $commit}}')

if [[ ${SPAWNWEB_DISPATCH_DRY_RUN:-false} == true ]]; then
  printf '%s\n' "$payload"
  exit 0
fi
if [[ -z ${GH_TOKEN:-} ]]; then
  echo 'The spawnweb-sync environment requires SPAWNWEB_DISPATCH_TOKEN.' >&2
  exit 1
fi

printf '%s\n' "$payload" |
  gh api --method POST "repos/$SPAWNWEB_REPOSITORY/dispatches" --input -
