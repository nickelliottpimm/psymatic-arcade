# Source this before starting any game on the Pi.
# Correct mapping for the 0e6f:1113 N64 clone pads, and hide the wireless keyboard
# receiver (0c45:8101), which SDL otherwise lists as a pad with every axis stuck at -32768.
export SDL_GAMECONTROLLERCONFIG_FILE="$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/gamecontrollerdb.txt"
export SDL_GAMECONTROLLER_IGNORE_DEVICES="0x0c45/0x8101"
