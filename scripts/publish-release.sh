#!/usr/bin/env bash
# Publish the installer that this workflow run built and tested. Arguments: the folder with the build's installer files.
# Needs GH_TOKEN, GITHUB_REPOSITORY and GITHUB_SHA. With RELEASE_REPOSITORY set, the installer goes to that public page instead. A version that is already on GitHub is never changed.
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
cd "$1"
version=$(jq -r .version build-info.json)
[[ $version =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo 'Bad version in build-info.json'; exit 1; }
[[ $(jq -r .commit build-info.json) == "$GITHUB_SHA" ]] || { echo 'The build is from another commit'; exit 1; }
tag="v$version"; name="Nexus-Setup-$version.exe"
out=$(mktemp -d)
tr -d '\r' < SHA256SUMS.txt > "$out/SHA256SUMS.txt"
sha=$(awk -v n="$name" '$2==n {print $1}' "$out/SHA256SUMS.txt")
[[ $sha =~ ^[0-9a-f]{64}$ ]] || { echo 'No checksum for the installer'; exit 1; }
echo "$sha  $name" | sha256sum --check --strict
if [[ -n ${RELEASE_REPOSITORY:-} ]]; then exec bash "$here/hand-over-release.sh" "$version" "$name" RELEASE-NOTES.md; fi

tags=$(gh api --paginate "repos/$GITHUB_REPOSITORY/releases?per_page=100" --jq '.[].tag_name')
refs=$(gh api "repos/$GITHUB_REPOSITORY/git/matching-refs/tags/$tag" --jq '.[].ref')
if grep -Fxq "$tag" <<< "$tags" || grep -Fxq "refs/tags/$tag" <<< "$refs"; then
  echo "::notice::$tag already exists. Nothing was published or changed."; exit 0
fi

# A draft is invisible to Nexus, so a half-uploaded release is never offered. A failed run removes its own draft.
id=$(gh api "repos/$GITHUB_REPOSITORY/releases" -f tag_name="$tag" -f target_commitish="$GITHUB_SHA" -f name="Nexus $version" -F body=@RELEASE-NOTES.md -F draft=true --jq .id)
trap 'gh api -X DELETE "repos/$GITHUB_REPOSITORY/releases/$id" || true' ERR
gh release upload "$tag" "$name" "$out/SHA256SUMS.txt" --repo "$GITHUB_REPOSITORY"
seen=$(gh api "repos/$GITHUB_REPOSITORY/releases/$id" --jq ".assets[] | select(.name==\"$name\") | .digest")
if [[ $seen != "sha256:$sha" ]]; then echo "GitHub reports $seen, expected sha256:$sha"; false; fi
gh api -X PATCH "repos/$GITHUB_REPOSITORY/releases/$id" -F draft=false -f make_latest=true --jq .html_url
trap - ERR
