#!/usr/bin/env bash
# Register this machine once (REPO and RUNNER_TOKEN), then take jobs. Refuses while the repository is public.
set -euo pipefail
: "${REPO:?Set REPO to owner/name}"
# Asked without signing in, GitHub answers 404 for a private repository. Anything else is not proof that it is private.
code=$(curl -s -o /dev/null -w '%{http_code}' "https://api.github.com/repos/$REPO" || true)
if [[ $code != 404 ]]; then echo "Stopped: could not confirm that $REPO is private (HTTP $code). Next try in 10 minutes."; sleep 600; exit 1; fi
if [[ ! -f .runner ]]; then
  : "${RUNNER_TOKEN:?The first start needs RUNNER_TOKEN from the repository page Settings > Actions > Runners}"
  ./config.sh --unattended --url "https://github.com/$REPO" --token "$RUNNER_TOKEN" --name nexus-linux --labels nexus-linux --replace
fi
unset RUNNER_TOKEN
exec ./run.sh
