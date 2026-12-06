#!/usr/bin/env sh
# Compila as classes ORIGINAIS do Gadgetbridge (de referencias/, sem alteração) com os
# substitutos mínimos daqui, roda o GerarVetores e grava os resultados em tests/vetores/.
# Requer: JDK 17+ e scripts/baixar-referencias.sh já rodado.
set -e
cd "$(dirname "$0")/../.."
GB=referencias/gadgetbridge/app/src/main/java/nodomain/freeyourgadget/gadgetbridge
R=ferramentas/referencia-java
OUT=$R/build
rm -rf "$OUT" && mkdir -p "$OUT/extraidos" tests/vetores

# ZeppOsJsMessage ainda não está no master: extrai do diff do PR #7290.
awk '/^diff --git.*ZeppOsJsMessage.java/{p=1;next} /^diff --git/{p=0} p && /^\+/ && !/^\+\+\+/{print substr($0,2)}' \
    referencias/prs/pr7290.diff > "$OUT/extraidos/ZeppOsJsMessage.java"

ORIGINAIS="
$GB/util/ECDH_B163.java
$GB/util/CryptoUtils.java
$GB/service/devices/huami/Huami2021ChunkedEncoder.java
$GB/service/devices/huami/Huami2021ChunkedDecoder.java
$GB/service/devices/huami/Huami2021Handler.java
$OUT/extraidos/ZeppOsJsMessage.java
"
javac -nowarn -encoding UTF-8 -d "$OUT/classes" \
    $(find "$R/substitutos" -name '*.java') $ORIGINAIS "$R/GerarVetores.java"
java -cp "$OUT/classes" GerarVetores tests/vetores
