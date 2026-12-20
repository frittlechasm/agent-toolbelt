#!/bin/sh
# The runner sends stdout as the complete instruction set for a release.
cd "$(dirname "$0")" || exit 1
cat shared.md release.md
