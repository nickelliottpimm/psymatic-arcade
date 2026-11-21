# Source this before starting any game on the Pi.

# Pads: correct mapping for the 0e6f:1113 N64 clone pads, and hide the wireless keyboard
# receiver (0c45:8101), which SDL otherwise lists as a pad with every axis stuck at -32768.
export SDL_GAMECONTROLLERCONFIG_FILE="$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/gamecontrollerdb.txt"
export SDL_GAMECONTROLLER_IGNORE_DEVICES="0x0c45/0x8101"

# Display: native Wayland under labwc (Pi OS default, needed for Pi Connect screen
# sharing), else X11 :0.
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
if [ -S "$XDG_RUNTIME_DIR/wayland-0" ]; then
  export WAYLAND_DISPLAY="${WAYLAND_DISPLAY:-wayland-0}" SDL_VIDEODRIVER=wayland
else
  export DISPLAY="${DISPLAY:-:0}"
fi
