#!/usr/bin/env bash
set -eu
git -C /home/hi-z-k/Projects/WAM-Core rev-parse mork-hooks mork-metta-patches
git -C /home/hi-z-k/Projects/mork-metta rev-parse feat/wam-core integration/wam-core-library
git -C /home/hi-z-k/Projects/mork-metta show feat/wam-core:tests/golden/baseline-wam.txt
git -C /home/hi-z-k/Projects/mork-metta show feat/wam-core:tests/golden/passing-wam.txt | wc -l
