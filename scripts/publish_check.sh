#!/usr/bin/env bash
# Publishes what `pipeline update-data` just wrote, from a clean checkout of main.
#
# status.json is committed to main. New data is never put on main: it goes to one pull request,
# and is published when that is merged. Needs git, python3 and an authenticated gh.
# TEST_CHANGE=true rehearses the pull request on a separate branch and leaves main alone.
set -euo pipefail

test_change="${TEST_CHANGE:-false}"
branch="data-update"

field() { python3 -c 'import json, sys; print(json.load(sys.stdin)[sys.argv[1]])' "$1"; }

if [ "$test_change" = true ]; then
    branch="data-update-test"
    python3 - <<'PY'
import json
from pathlib import Path

path = Path("data/latest.json")
path.write_text(json.dumps(json.loads(path.read_text()) | {"test": True}, indent=1) + "\n")
PY
fi

pr="$(gh pr list --head "$branch" --base main --state open --json number --jq '.[0].number // empty')"

if [ "$test_change" != true ]; then
    git add data/status.json
    if ! git diff --cached --quiet; then
        git commit -m "Record USGS check"
        git pull --rebase --autostash origin main
        git push origin HEAD:main
    fi
fi

if git diff --quiet -- data/latest.json; then
    echo "USGS matches the published data."
    if [ -n "$pr" ]; then
        gh pr close "$pr" --delete-branch --comment "USGS matches the published data again."
    fi
    exit 0
fi

usgs="$(field content_hash < data/latest.json)"
version="$(field data_version < data/latest.json)"
folder="$(field folder < data/latest.json)"

if [ -n "$pr" ]; then
    git fetch origin "$branch"
    if [ "$(git show FETCH_HEAD:data/latest.json | field content_hash)" = "$usgs" ]; then
        echo "This change is already waiting in pull request $pr."
        exit 0
    fi
fi

title="New fault data: $version"
body="USGS data or styling changed. Merging publishes version \`$version\`; closing leaves the
published data as it is, and next week's check opens this again."
if [ "$test_change" = true ]; then
    title="TEST, do not merge: $version"
    body="A rehearsal of the data pull request. Close it and delete the branch."
fi

git switch -C "$branch"
git add data/latest.json "data/$folder"
git commit -m "$title"
git push --force origin "$branch"

if [ -n "$pr" ]; then
    gh pr edit "$pr" --title "$title" --body "$body"
else
    gh pr create --base main --head "$branch" --title "$title" --body "$body"
fi
