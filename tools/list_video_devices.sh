#!/usr/bin/env bash
v4l2-ctl --list-devices || true
ls -l /dev/video* 2>/dev/null || true
