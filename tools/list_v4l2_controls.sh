#!/usr/bin/env bash
DEV=${1:-/dev/video0}
echo "Device: $DEV"
v4l2-ctl -d "$DEV" --all || true
echo ""
echo "==== controls ===="
v4l2-ctl -d "$DEV" --list-ctrls || true
