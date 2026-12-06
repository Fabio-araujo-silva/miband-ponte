#!/usr/bin/env sh
# Baixa os códigos de terceiros usados como referência (não versionados).
set -e
cd "$(dirname "$0")/.."
mkdir -p referencias/prs
[ -d referencias/gadgetbridge ] || git clone --depth 1 https://codeberg.org/Freeyourgadget/Gadgetbridge.git referencias/gadgetbridge
[ -d referencias/ha-zepp ] || git clone --depth 1 https://github.com/ga2mer/ha-zepp.git referencias/ha-zepp
for n in 7290 7472; do
  curl -sL -o "referencias/prs/pr$n.diff" "https://codeberg.org/Freeyourgadget/Gadgetbridge/pulls/$n.diff"
done
echo "ok"
