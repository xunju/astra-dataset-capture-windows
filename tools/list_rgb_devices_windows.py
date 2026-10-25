#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Try OpenCV camera indexes on Windows and print which ones can be opened."""
import cv2

MAX_INDEX = 10

print("正在检测 Windows/OpenCV 可打开的 RGB 摄像头编号...")
print("提示：Astra Pro Plus 的 RGB 相机通常是其中一个编号；笔记本内置摄像头也会占一个编号。")

found = []
for i in range(MAX_INDEX):
    cap = cv2.VideoCapture(i, cv2.CAP_DSHOW)
    ok = cap.isOpened()
    if ok:
        ret, frame = cap.read()
        if ret and frame is not None:
            h, w = frame.shape[:2]
            print(f"[OK] device_index={i}, frame={w}x{h}")
            found.append(i)
        else:
            print(f"[OPENED BUT NO FRAME] device_index={i}")
    else:
        print(f"[--] device_index={i}")
    cap.release()

print("\n检测完成。")
if found:
    print("可尝试在 GUI 的『RGB 编号』中填写：", ", ".join(map(str, found)))
else:
    print("没有发现可打开的 RGB 摄像头。请检查 Astra RGB 线缆/驱动，或 Windows 隐私设置是否允许相机访问。")
input("按回车退出...")
