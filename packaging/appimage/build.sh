#!/bin/bash
# Build the launcher AppImage with pyproject-appimage.
# Needs: pyproject-appimage (AUR, or `uv tool install pyproject-appimage`)
# and FUSE to run the result (see README.md here).
set -euo pipefail
cd "$(dirname "$0")/../.."

OUT_DIR="${1:-packaging/appimage/dist}"
mkdir -p "$OUT_DIR"
# Versioned bundle name (release assets carry the version).
if TAG="$(git describe --tags --exact-match 2>/dev/null)"; then
    VER="${TAG#v}"
elif DESCRIBE="$(git describe --tags 2>/dev/null)"; then
    VER="${DESCRIBE#v}"
else
    VER="$(python3 -c 'from importlib.metadata import version; print(version("tkarcade"))' 2>/dev/null || echo dev)"
fi
NAME="TKArcade-${VER}.AppImage"
# Drop any previous bundle first: overwriting a running AppImage fails
# with "Text file busy" (unlinking a running file is fine on Linux).
rm -f "$OUT_DIR"/TKArcade*.AppImage
WORK_DIR="$(mktemp -d)"
# Separate dir: pyproject-appimage removes an existing --work-dir first.
TOOL_DIR="$(mktemp -d)"
trap 'rm -rf "$WORK_DIR" "$TOOL_DIR"' EXIT

# The 2026 continuous appimagetool rejects the 0700 directories inside the
# Python base image; 1.9.0 only warns, so the bundle still builds. Drop the
# pin once appimagetool accepts that runtime again.
APPIMAGETOOL_URL="https://github.com/AppImage/appimagetool/releases/download/1.9.0/appimagetool-x86_64.AppImage"
APPIMAGETOOL_SHA256="46fdd785094c7f6e545b61afcfb0f3d98d8eab243f644b4b17698c01d06083d1"

# pyproject-appimage only downloads the tool itself (requests, no checksum
# and no local-file support), so fetch it here, verify the pinned digest
# and hand the bundler the verified copy over a loopback-only HTTP server
# that lives just for this build.
curl -fsSL -o "$TOOL_DIR/appimagetool.AppImage" "$APPIMAGETOOL_URL"
echo "$APPIMAGETOOL_SHA256  $TOOL_DIR/appimagetool.AppImage" | sha256sum -c -

PORT="$(python3 -c 'import socket; sock = socket.socket(); sock.bind(("127.0.0.1", 0)); print(sock.getsockname()[1]); sock.close()')"
python3 -m http.server "$PORT" --bind 127.0.0.1 --directory "$TOOL_DIR" >/dev/null 2>&1 &
SERVER_PID=$!
trap 'kill "$SERVER_PID" 2>/dev/null || true; rm -rf "$WORK_DIR" "$TOOL_DIR"' EXIT
for _ in $(seq 1 50); do
    curl -fsI "http://127.0.0.1:$PORT/appimagetool.AppImage" >/dev/null 2>&1 && break
    sleep 0.1
done
curl -fsI "http://127.0.0.1:$PORT/appimagetool.AppImage" >/dev/null 2>&1 || {
    echo "error: local appimagetool server did not start on port $PORT" >&2
    exit 1
}

pyproject-appimage \
    --output "$OUT_DIR/$NAME" \
    --appimagekit-url "http://127.0.0.1:$PORT/appimagetool.AppImage" \
    --work-dir "$WORK_DIR"
kill "$SERVER_PID" 2>/dev/null || true
chmod +x "$OUT_DIR/$NAME"
echo "built: $OUT_DIR/$NAME"
