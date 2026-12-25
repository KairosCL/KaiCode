#!/usr/bin/env bash
set -euo pipefail

# Upstream tags releases before bumping the package manifest. The fork has its own tags.
git fetch --quiet --no-tags --filter=blob:none https://github.com/pingdotgg/t3code.git \
  '+refs/tags/v*:refs/upstream-releases/v*'
version=$(
  git for-each-ref --merged HEAD --sort=version:refname \
    --format='%(refname:strip=2)' refs/upstream-releases/ |
    sed -nE 's/^v([0-9]+\.[0-9]+\.[0-9]+)$/\1/p' | tail -n 1
)
if [[ -z "$version" ]]; then
  echo "::error::No stable T3 Code release tag is reachable from the candidate." >&2
  exit 1
fi
candidate="$version-kaicode.g${GITHUB_SHA:0:12}"
if [[ -n "${GITHUB_STEP_SUMMARY:-}" ]]; then
  printf 'KaiCode version: `%s` · Run ID: `%s`\n' "$candidate" "$GITHUB_RUN_ID" >> "$GITHUB_STEP_SUMMARY"
fi
echo "$candidate"
