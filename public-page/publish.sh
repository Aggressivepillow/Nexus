#!/usr/bin/env bash
# Publish one handed-over installer as GitHub's build robot. Needs GH_TOKEN, GITHUB_REPOSITORY, GITHUB_REPOSITORY_OWNER, RELEASE_ID, VERSION, SHA256.
# A version that is already here is never changed.
set -euo pipefail
stop() { echo "Stopped: $1"; exit 1; }
[[ $RELEASE_ID =~ ^[0-9]+$ ]] || stop 'bad release number'
[[ $VERSION =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || stop 'bad version'
[[ $SHA256 =~ ^[0-9a-f]{64}$ ]] || stop 'bad checksum'
api="repos/$GITHUB_REPOSITORY"; tag="v$VERSION"; name="Nexus-Setup-$VERSION.exe"
work=$(mktemp -d); new=''
clean() { if [[ -n $new ]]; then gh api -X DELETE "$api/releases/$new" || true; fi; rm -rf "$work"; }
trap clean EXIT

gh api "$api/releases/$RELEASE_ID" > "$work/draft.json"
jq -e --arg tag "handover-$tag" --arg owner "$GITHUB_REPOSITORY_OWNER" --arg name "$name" --arg digest "sha256:$SHA256" '
  .draft and .tag_name == $tag and .author.login == $owner and (.assets | length) == 1
  and (.assets[0] | .name == $name and .state == "uploaded" and .uploader.login == $owner and .digest == $digest and .size >= 1048576 and .size <= 1073741824)
' "$work/draft.json" > /dev/null || stop 'the draft is not the installer that was announced'

tags=$(gh api --paginate "$api/releases?per_page=100" --jq '.[].tag_name')
refs=$(gh api "$api/git/matching-refs/tags/$tag" --jq '.[].ref')
if grep -Fxq "$tag" <<< "$tags" || grep -Fxq "refs/tags/$tag" <<< "$refs"; then stop "$tag is already here. Nothing was changed."; fi

gh api -H 'Accept: application/octet-stream' "$api/releases/assets/$(jq -r '.assets[0].id' "$work/draft.json")" > "$work/$name"
(cd "$work" && echo "$SHA256  $name" | tee SHA256SUMS.txt | sha256sum --check --strict)
jq -r '.body // ""' "$work/draft.json" > "$work/notes.md"

# An older version, added later for the upgrade tests, must not become the one that Nexus offers.
newest=$( { echo "$tag"; grep -xE 'v[0-9]+\.[0-9]+\.[0-9]+' <<< "$tags" || true; } | sort -V | tail -n 1)
latest=false; if [[ $newest == "$tag" ]]; then latest=true; fi

# A draft is invisible to Nexus, so a half-uploaded release is never offered. A failed run removes its own draft.
new=$(gh api "$api/releases" -f tag_name="$tag" -f name="Nexus $VERSION" -F body=@"$work/notes.md" -F draft=true --jq .id)
gh release upload "$tag" "$work/$name" "$work/SHA256SUMS.txt" --repo "$GITHUB_REPOSITORY"
gh api "$api/releases/$new" | jq -e --arg name "$name" --arg digest "sha256:$SHA256" '
  [.assets[] | select(.name == $name and .state == "uploaded" and .digest == $digest and .uploader.login == "github-actions[bot]")] | length == 1
' > /dev/null || stop 'GitHub does not report the installer as uploaded by the robot'
gh api -X PATCH "$api/releases/$new" -F draft=false -f make_latest="$latest" --jq .html_url
new=''
gh api -X DELETE "$api/releases/$RELEASE_ID" || echo '::warning::The handed-over draft could not be removed.'
