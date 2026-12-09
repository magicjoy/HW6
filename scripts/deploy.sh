#!/usr/bin/env bash
# Linux Docker host. Invoked by GitHub-hosted Actions, never a self-hosted runner.
set -euo pipefail
image="${1:?image required}"
version="${2:?commit required}"
[[ "$image" =~ ^ghcr.io/[a-z0-9._/-]+:[a-f0-9]{40}$ ]] || exit 2
[[ "$version" =~ ^[a-f0-9]{40}$ && "$image" == *":$version" ]] || exit 2
deploy_dir="$HOME/hw6"
mkdir -p "$deploy_dir"
exec 9>"$deploy_dir/.deploy.lock"
flock -n 9 || { echo 'Another deployment is active'; exit 1; }
[[ -f "$deploy_dir/.env" ]] || { echo 'Runtime .env missing'; exit 1; }
docker pull "$image"
docker volume create hw6-meal-data >/dev/null

health() {
  local expected="$1"
  docker exec -e EXPECTED_VERSION="$expected" hw6-meals python -c '
import json, os, urllib.request
with urllib.request.urlopen("http://127.0.0.1:8000/health",timeout=3) as r:
    obj=json.load(r)
assert obj["status"] == "ok" and obj["version"] == os.environ["EXPECTED_VERSION"]
' >/dev/null 2>&1
}

previous=false
stage=untouched

rollback() {
  trap - ERR INT TERM
  if [[ "$stage" == replacing ]]; then
    docker rm -f hw6-meals >/dev/null 2>&1 || true
  fi
  if [[ "$previous" == true ]]; then
    if [[ "$stage" == renamed || "$stage" == replacing ]]; then
      docker rename hw6-meals-previous hw6-meals
    fi
    docker start hw6-meals >/dev/null
    for _ in {1..15}; do
      if health "$previous_version"; then
        echo "Rolled back to $previous_version"
        exit 1
      fi
      sleep 2
    done
    echo 'Rollback container started but health check failed; manual recovery required'
  else
    echo 'Initial deployment failed; no previous version exists'
  fi
  exit 1
}
# Install recovery before the first mutation, and track which name owns the old app.
trap rollback ERR INT TERM
if docker container inspect hw6-meals >/dev/null 2>&1; then
  if docker container inspect hw6-meals-previous >/dev/null 2>&1; then
    trap - ERR INT TERM
    echo 'Recovery container already exists; inspect it before redeploying'
    exit 1
  fi
  previous_version=$(docker inspect --format '{{ index .Config.Labels "org.opencontainers.image.revision" }}' hw6-meals)
  previous=true
  stage=stopping
  docker stop --time 20 hw6-meals >/dev/null
  stage=stopped
  docker rename hw6-meals hw6-meals-previous
  stage=renamed
fi
stage=replacing
docker run -d --name hw6-meals --restart unless-stopped --init \
  -p 8000:8000 --read-only --tmpfs /tmp:rw,noexec,nosuid,size=32m \
  --cap-drop ALL --security-opt no-new-privileges:true \
  --env-file "$deploy_dir/.env" -v hw6-meal-data:/data "$image" >/dev/null
for _ in {1..30}; do
  if health "$version"; then
    trap - ERR INT TERM
    if [[ "$previous" == true ]]; then docker rm hw6-meals-previous >/dev/null; fi
    echo "Deployed and verified $version"
    exit 0
  fi
  sleep 2
done
rollback
