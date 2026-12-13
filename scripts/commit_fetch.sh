#!/usr/bin/env bash
# Commit this workflow's data files and push them without clobbering a
# parallel workflow. data/signals.json is committed only when a source file
# changed. After a rebase it is rebuilt, so two generated copies are never
# merged by hand. Do not pass data/signals.json in the file list.
#
# Usage: commit_fetch.sh "commit message" path [path...]
# Writes changed=true to $GITHUB_OUTPUT when the push lands.
set -euo pipefail
export GIT_EDITOR=true
export GIT_TERMINAL_PROMPT=0

if [ "$#" -lt 2 ]; then
  echo "usage: commit_fetch.sh <message> <file> [file...]" >&2
  exit 2
fi

message="$1"
shift

write_out() {
  if [ -n "${GITHUB_OUTPUT:-}" ]; then
    printf '%s\n' "$1" >> "$GITHUB_OUTPUT"
  fi
}

git config user.name "github-actions[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"

added=0
for path in "$@"; do
  if [ "$path" = "data/signals.json" ]; then
    continue
  fi
  if [ -e "$path" ]; then
    git add -- "$path"
    added=1
  fi
done

if [ "$added" -eq 0 ] || git diff --staged --quiet; then
  echo "No data changes to commit"
  write_out "changed=false"
  exit 0
fi

if [ -f data/signals.json ] && [ -n "$(git status --porcelain -- data/signals.json)" ]; then
  git add -- data/signals.json
fi

git commit -m "$message"

# A fetcher can leave an unrelated file dirty. Rebase refuses to start then.
stashed=0
if ! git diff --quiet || [ -n "$(git ls-files --others --exclude-standard)" ]; then
  git stash push -u -m "commit-fetch unrelated"
  stashed=1
fi
cleanup() {
  if [ "$stashed" -eq 1 ]; then
    stashed=0
    git stash pop || true
  fi
}
trap cleanup EXIT

branch="${GITHUB_REF_NAME:-main}"

# During a rebase, "ours" is the upstream side. A signals.json conflict takes
# that copy, then the file is regenerated from the combined data.
resolve_signals_conflict() {
  local conflicted other
  conflicted="$(git diff --name-only --diff-filter=U || true)"
  if [ -z "$conflicted" ]; then
    return 1
  fi
  other="$(printf '%s\n' "$conflicted" | grep -v '^data/signals.json$' | grep -v '^$' || true)"
  if [ -n "$other" ]; then
    echo "Rebase conflict in files this workflow does not own: ${other}" >&2
    return 1
  fi
  git checkout --ours -- data/signals.json
  git add -- data/signals.json
  GIT_EDITOR=true git rebase --continue
}

for attempt in 1 2 3 4 5; do
  parent_before="$(git rev-parse 'HEAD^')"
  if ! git pull --rebase --no-edit origin "$branch"; then
    if ! resolve_signals_conflict; then
      git rebase --abort 2>/dev/null || true
      echo "Rebase failed (attempt ${attempt}); retrying" >&2
      sleep $((attempt * 5))
      continue
    fi
  fi
  parent_after="$(git rev-parse 'HEAD^')"
  if [ "$parent_before" != "$parent_after" ] && [ -f scripts/build_signals.py ]; then
    python scripts/build_signals.py
    if [ -n "$(git status --porcelain -- data/signals.json)" ]; then
      git add -- data/signals.json
      if git merge-base --is-ancestor HEAD "origin/${branch}" 2>/dev/null; then
        git commit -m "Refresh signals"
      else
        git commit --amend --no-edit
      fi
    fi
  fi
  if git push origin "HEAD:${branch}"; then
    write_out "changed=true"
    exit 0
  fi
  echo "Push rejected (attempt ${attempt}); retrying" >&2
  sleep $((attempt * 5))
done

echo "Could not push" >&2
exit 1
