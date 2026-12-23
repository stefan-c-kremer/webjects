#!/bin/sh
# Executed remotely with the build context on stdin. Helpdesk home directories
# can be unavailable even when SSH and the local Docker daemon are working.
set -eu
umask 077
scratch=$(mktemp -d /tmp/webjects-build.XXXXXXXXXX)
trap 'rm -rf -- "$scratch"' EXIT
trap 'exit 1' HUP INT TERM
export HOME="$scratch" DOCKER_CONFIG="$scratch/.docker" BUILDX_CONFIG="$scratch/.docker/buildx"
cd "$scratch"
docker build -t "$1" -
