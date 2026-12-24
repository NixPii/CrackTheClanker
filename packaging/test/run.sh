#!/usr/bin/env bash
# Test the packages in dist/ on real distributions. Needs Docker.
# CACHE=dir offers extra .apk files, for networks that break large downloads.
# DOCKER_ARGS are passed on. Gentoo (gentoo/stage3=gentoo) is not in the default list, being slow.
# usage: packaging/test/run.sh [IMAGE=FAMILY ...]
cd "$(dirname "$0")/../.."
[ $# -gt 0 ] || set -- debian:12=debian debian:13=debian ubuntu:24.04=debian ubuntu:latest=debian \
    fedora:latest=fedora almalinux:9=rhel almalinux:10=rhel opensuse/tumbleweed=suse \
    archlinux:latest=arch alpine:latest=alpine ghcr.io/void-linux/void-glibc-full=void
for target; do
    timeout "${LIMIT:-300}" docker run --rm --init ${DOCKER_ARGS:-} ${CACHE:+-v "$CACHE:/cache:ro"} -v "$PWD/dist:/dist:ro" -v "$PWD/packaging/test:/test:ro" \
        "${target%=*}" sh /test/inside.sh "${target##*=}" 2>&1 | sed "s#^#[${target%=*}] #" &
done
wait
