#!/bin/sh
# Recreate the gcn-recomp checkout this project builds against: upstream at the pinned
# commit plus patches/gcn-recomp-ssxot.patch. Run from anywhere; safe to re-run.
set -e
cd "$(dirname "$0")/.."
PIN=9e93f1b
if [ ! -d gcn-recomp/.git ]; then
  git clone https://github.com/ethannicholas/gcn-recomp.git gcn-recomp
fi
cd gcn-recomp
if git rev-parse --verify -q ssxot >/dev/null; then
  echo "gcn-recomp: branch ssxot already exists"; git checkout -q ssxot; exit 0
fi
git checkout -q -b ssxot "$PIN"
git -c user.name="${GIT_AUTHOR_NAME:-ssxot}" -c user.email="${GIT_AUTHOR_EMAIL:-ssxot@localhost}" am -q ../patches/gcn-recomp-ssxot.patch
echo "gcn-recomp: ssxot = $PIN + patches/gcn-recomp-ssxot.patch"
