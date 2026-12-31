#!/usr/bin/env bash
# Hand a tested installer to the public page (public-page/), whose own workflow publishes it, and wait until it is there.
# Arguments: version, installer, release notes. Needs RELEASE_REPOSITORY (owner/name) and GH_TOKEN, a token for that repository only
# (Contents and Actions: read and write). A version that is already there is never changed.
set -euo pipefail
version=$1; installer=$2; notes=$3
[[ $version =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo 'Bad version'; exit 1; }
[[ $(basename "$installer") == "Nexus-Setup-$version.exe" ]] || { echo 'The installer is not of this version'; exit 1; }
api="repos/${RELEASE_REPOSITORY:?owner/name of the public page}"; tag="v$version"; draft="handover-$tag"
sha=$(sha256sum < "$installer" | cut -d ' ' -f 1)

releases=$(gh api --paginate "$api/releases?per_page=100" --jq '.[] | "\(.tag_name) \(.draft) \(.id)"')
if grep -q "^$tag " <<< "$releases"; then echo "::notice::$tag already exists. Nothing was published or changed."; exit 0; fi
# Left over from an earlier try of this version. Only drafts with exactly this name.
while read -r id; do if [[ -n $id ]]; then gh api -X DELETE "$api/releases/$id"; fi; done < <(awk -v t="$draft" '$1==t && $2=="true" {print $3}' <<< "$releases")

id=$(gh api "$api/releases" -f tag_name="$draft" -f name="Nexus $version (being checked)" -F body=@"$notes" -F draft=true --jq .id)
gh release upload "$draft" "$installer" --repo "$RELEASE_REPOSITORY"
branch=$(gh api "$api" --jq .default_branch)
gh api "$api/actions/workflows/publish.yml/dispatches" -f ref="$branch" -f "inputs[release_id]=$id" -f "inputs[version]=$version" -f "inputs[sha256]=$sha"

for _ in {1..60}; do
  sleep "${HANDOVER_PAUSE:-10}"
  # A release that is not published yet gives 404 here.
  seen=$(gh api "$api/releases/tags/$tag" --jq ".assets[] | select(.name==\"Nexus-Setup-$version.exe\") | .digest" 2>/dev/null || true)
  if [[ $seen == "sha256:$sha" ]]; then echo "$tag is published on $RELEASE_REPOSITORY."; exit 0; fi
done
echo "$tag did not appear. See the Actions page of $RELEASE_REPOSITORY."; exit 1
