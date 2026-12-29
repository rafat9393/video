#!/usr/bin/env bash
# Installs what the videos are made with, at the versions of tools/pins.env, then checks it all with tools_check.py. What is there
# already is not installed again.
#
#   bash tools/install_tools.sh
#
# Where: the folder this repository was cloned into as tools/repo, or VIDEO_ROOT, or ~/video (as lib/paths.py finds it), in tools/.
# Never in a video's folder.
# Needs: Linux x86_64 or aarch64, the network, curl, Python 3.12 or newer, ffmpeg, the cairo library.
# From: VectorCraft, AniCraft, EffectCraft and FilmCraft, the GitHub releases of storytold/<app>, checked against each release's
# SHA256SUMS.txt; the fonts, google/fonts at the pinned commit, checked against pins.env; Pillow, numpy and CairoSVG, PyPI, in a venv.
# Each line says ok or FAIL. Exit 1 when something is missing.
set -u -o pipefail      # no -e: every part is tried and reported
unset PYTHONPATH      # pip would take a package it finds there for installed, and leave it out of the venv

HERE="$(cd "$(dirname "$0")" && pwd -P)"
case "$HERE" in
  */tools/repo/tools) CLONED="${HERE%/tools/repo/tools}" ;;
  *) CLONED="$HOME/video" ;;
esac
export VIDEO_ROOT="${VIDEO_ROOT:-$CLONED}"
T="$VIDEO_ROOT/tools"
. "$HERE/pins.env"
case "$(uname -m)" in arm64) ARCH=aarch64 ;; amd64) ARCH=x86_64 ;; *) ARCH="$(uname -m)" ;; esac
mkdir -p "$T/bin" "$T/fonts"

fetch() { curl -fsSL --retry 3 --retry-all-errors -o "$2" "$1"; }      # a connection that drops is tried again too

craft() {  # app version
  local app="$1" ver="$2" file="$1-$2-linux-$ARCH.tar.gz" dest="$T/$1/$2" dl
  if [ ! -x "$dest/bin/$app-cli" ]; then
    dl="$(mktemp -d "$T/.$app.XXXXXX")"
    for f in SHA256SUMS.txt "$file"; do
      fetch "https://github.com/storytold/$app/releases/download/v$ver/$f" "$dl/$f" || { echo "FAIL $app $ver: no $f in its release"; rm -rf "$dl"; return; }
    done
    if ! (cd "$dl" && grep " \*\?$file\$" SHA256SUMS.txt | sha256sum -c --status -); then
      echo "FAIL $app $ver: $file does not match its SHA256SUMS.txt"; rm -rf "$dl"; return
    fi
    mkdir -p "$dl/new" "$T/$app" && tar -xzf "$dl/$file" -C "$dl/new" --strip-components=1 && [ -x "$dl/new/bin/$app-cli" ] && rm -rf "$dest" && mv "$dl/new" "$dest" \
      || { echo "FAIL $app $ver: $file did not unpack to bin/$app-cli"; rm -rf "$dl"; return; }
    rm -rf "$dl"
  fi
  ln -sf "$dest/bin/$app-cli" "$T/bin/$app-cli"
  echo "ok $app $ver"
}

font() {  # path in google/fonts, sha256
  local file="$T/fonts/${1##*/}" at="${1//\[/%5B}"
  if ! echo "$2  $file" | sha256sum -c --status - 2>/dev/null; then
    fetch "https://raw.githubusercontent.com/google/fonts/$FONTS_COMMIT/${at//\]/%5D}" "$file.part" || { echo "FAIL font ${1##*/}: no download"; return; }
    echo "$2  $file.part" | sha256sum -c --status - || { rm -f "$file.part"; echo "FAIL font ${1##*/}: not the pinned file"; return; }
    mv "$file.part" "$file"
  fi
  echo "ok font ${1##*/}"
}

python_packages() {
  local want="Pillow==$PILLOW_VERSION numpy==$NUMPY_VERSION cairosvg==$CAIROSVG_VERSION" py="$T/venv/bin/python" p
  if [ ! -x "$py" ]; then
    for p in python3 python3.14 python3.13 python3.12; do
      "$p" -c 'import sys; sys.exit(sys.version_info < (3, 12))' 2>/dev/null && { "$p" -m venv "$T/venv" || true; break; }
    done
  fi
  [ -x "$py" ] || { echo "FAIL no venv: it needs Python 3.12 or newer, with its venv module"; return; }
  # shellcheck disable=SC2086
  "$py" -m pip install -q --disable-pip-version-check $want && echo "ok $want" || echo "FAIL pip install $want"
}

echo "into $T ($ARCH)"
craft vectorcraft "$VECTORCRAFT_VERSION" &
craft anicraft "$ANICRAFT_VERSION" &
craft effectcraft "$EFFECTCRAFT_VERSION" &
craft filmcraft "$FILMCRAFT_VERSION" &
font "ofl/cairo/Cairo[slnt,wght].ttf" "$CAIRO_SHA" &
font "ofl/readexpro/ReadexPro[HEXP,wght].ttf" "$READEX_SHA" &
font "ofl/amiri/Amiri-Bold.ttf" "$AMIRI_SHA" &
font "ofl/elmessiri/ElMessiri[wght].ttf" "$MESSIRI_SHA" &
font "ofl/reemkufi/ReemKufi[wght].ttf" "$REEM_SHA" &
font "ofl/arefruqaa/ArefRuqaa-Bold.ttf" "$RUQAA_SHA" &
font "ofl/notonaskharabic/NotoNaskhArabic[wght].ttf" "$NASKH_SHA" &
python_packages &
wait
"$T/venv/bin/python" -c 'import cairosvg' 2>/dev/null || echo "FAIL cairosvg finds no cairo library: install it with the system's package manager (apt-get install -y libcairo2)"
command -v ffmpeg >/dev/null && command -v ffprobe >/dev/null || echo "FAIL no ffmpeg: install it with the system's package manager (apt-get install -y ffmpeg)"

echo
python3 "$HERE/tools_check.py"
