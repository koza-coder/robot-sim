# uv.sh (Claude 2026-12-26): used by the install scripts; UV = the pinned uv in tools/, all its files stay in this folder.
# Long timeout, 4 downloads at a time: on a slow USB stick unpacking stalls the downloads.
export UV_HTTP_TIMEOUT=900 UV_CONCURRENT_DOWNLOADS=4 UV_CACHE_DIR=$R/uv-cache UV_PYTHON_INSTALL_DIR=$R/python UV_LINK_MODE=copy; UV=$R/tools/uv
if [ ! -x "$UV" ]; then
  mkdir -p tools; curl -fL -o tools/uv.tar.gz https://github.com/astral-sh/uv/releases/download/0.13.7/uv-aarch64-unknown-linux-gnu.tar.gz
  echo "71279f8d3c67241e807b9d8db872d1bf541579fb9f08b7d1eb1682196d1e57dc  tools/uv.tar.gz" | sha256sum -c - || fail "uv hash"
  tar -xzf tools/uv.tar.gz -C tools --strip-components=1
fi
