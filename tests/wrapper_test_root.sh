#!/usr/bin/env bash
# Shared fixture admission: arguments are a fresh absolute work path and an
# optional existing absolute build root (default /tmp/mkchad-v1). On success,
# sets canonical work/buildroot and a private umask; on invalid/reused/unrooted
# paths exits 2 before writing. Callers create work and put TMPDIR beneath it.
work=${1:?pass a fresh absolute test directory}
buildroot=${3:-/tmp/mkchad-v1}
test_repo=$(realpath "$(dirname "${BASH_SOURCE[0]}")/..")
if [[ $buildroot != /* || $buildroot == / || ! -d $buildroot \
  || $buildroot != "$(realpath "$buildroot")" \
  || $work != /* || $work != "$(realpath -m "$work")" \
  || $work != "$buildroot/"* || $work == "$test_repo" || $work == "$test_repo/"* ]]; then
  printf '%s\n' 'test directory must be a canonical absolute descendant of the existing build root, outside the checkout' >&2
  exit 2
fi
[[ ! -e $work && ! -L $work ]] || { printf '%s\n' 'test directory already exists' >&2; exit 2; }
umask 077
