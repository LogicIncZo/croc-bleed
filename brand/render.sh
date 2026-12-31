#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
r() { rsvg-convert -w "$2" -h "$3" "$1" -o "$4"; }
r mark.svg 512 512 mark-512.png
r mark.svg 256 256 mark-256.png
r mark.svg 128 128 mark-128.png
r favicon.svg 32 32 favicon-32.png
r mark.svg 180 180 apple-touch-icon.png
r logo.svg 1240 360 logo.png
r logo-light.svg 1240 360 logo-light.png
r wordmark.svg 920 240 wordmark.png
r wordmark-light.svg 920 240 wordmark-light.png
r og.svg 1200 630 og.png
echo "brand PNGs rendered"
