#!/usr/bin/env bash
# Builds the Android project from www/ (run in CI, or locally).
set -euo pipefail
npm install --no-audit --no-fund
[ -d android ] || npx cap add android
python3 patch_android.py
npx cap sync android
