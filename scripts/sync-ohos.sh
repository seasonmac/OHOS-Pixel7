#!/usr/bin/env bash
# Create a new pinned checkout only. Never update a caller's working tree.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd -P)
dest=${1:-"$root/../openharmony-7.0"}
mkdir "$dest"
cd "$dest"
repo init --standalone-manifest -u "file://$root/baselines/openharmony.xml" \
  -g all --repo-url=https://github.com/GerritCodeReview/git-repo
repo sync -c -j4 --fail-fast
repo forall -e -c 'git lfs pull'
repo manifest -r -o - | sed 's/[[:blank:]]*$//' | cmp "$root/baselines/openharmony.xml" -
bash build/prebuilts_download.sh
