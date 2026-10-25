#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Astra Pro Plus RGB + Depth 数据集采集 GUI

Windows 重点支持：
- 在窗口中修改输出目录、起始编号、采集数量、采集间隔、文件命名格式
- 在窗口中修改 RGB 相机参数：曝光、亮度、对比度、饱和度、增益、白平衡等
- 实时预览 Color 和 DepthVis
- 手动保存 / 自动保存

说明：
- RGB 走 OpenCV/UVC；Depth 走 OpenNI2。
- 部分 UVC 参数在不同 Windows 驱动下可能不生效，界面会尽量读取实际值并在日志里显示。
"""

from __future__ import annotations

import copy
import json
import threading
import time
import zipfile
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Any, Dict, Optional

import cv2
import numpy as np
import yaml
from PIL import Image, ImageTk

from capture_dataset import (
    CV2_PROP_MAP,
    ColorCamera,
    DepthCamera,
    FramePair,
    deep_get,
    load_config,
    looks_like_openni_redist,
    make_depth_vis,
    save_frame_pair,
)


DEFAULT_PROP_ORDER = [
    "auto_exposure",
    "exposure",
    "brightness",
    "contrast",
    "saturation",
    "gain",
    "gamma",
    "sharpness",
    "auto_wb",
    "wb_temperature",
    "focus",
]

# GUI 显示用中文；config.yaml 内部仍使用英文键名，确保 OpenCV 属性映射稳定。
PROP_LABELS = {
    "auto_exposure": "自动曝光",
    "exposure": "曝光",
    "brightness": "亮度",
    "contrast": "对比度",
    "saturation": "饱和度",
    "gain": "增益",
    "gamma": "伽马",
    "sharpness": "锐度",
    "auto_wb": "自动白平衡",
    "wb_temperature": "白平衡色温",
    "focus": "焦距/对焦",
}


def prop_label(name: str) -> str:
    return PROP_LABELS.get(name, name)


class CaptureGUI:
    def __init__(self, root: tk.Tk, config_path: str = "config.yaml"):
        self.root = root
        self.root.title("Astra Pro Plus RGB + Depth 数据集采集 GUI")
        self.root.geometry("1320x820")

        self.config_path = Path(config_path)
        self.cfg = load_config(str(self.config_path)) if self.config_path.exists() else {}
        self.cfg_original = copy.deepcopy(self.cfg)

        self.color_cam: Optional[ColorCamera] = None
        self.depth_cam: Optional[DepthCamera] = None
        self.running_camera = False
        self.auto_capturing = False
        self.last_auto_save_time = 0.0
        self.saved_count = 0
        self.next_index = int(deep_get(self.cfg, ("output", "start_index"), 1) or 1)

        self.last_color: Optional[np.ndarray] = None
        self.last_depth: Optional[np.ndarray] = None
        self.last_color_ts: Optional[float] = None
        self.last_depth_ts: Optional[float] = None

        self.tk_color_img = None
        self.tk_depth_img = None

        self._build_ui()
        self._load_cfg_into_widgets()
        self._log("GUI 已启动。先确认 OpenNI2 运行库路径，再点击『打开相机/预览』。")

        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.bind("<KeyRelease-s>", self.on_manual_save_shortcut)
        self.root.bind("<KeyRelease-S>", self.on_manual_save_shortcut)

    # ---------------- UI ----------------
    def _build_ui(self) -> None:
        self.root.columnconfigure(0, weight=0)
        self.root.columnconfigure(1, weight=1)
        self.root.rowconfigure(0, weight=1)

        left = ttk.Frame(self.root, padding=10)
        left.grid(row=0, column=0, sticky="ns")

        right = ttk.Frame(self.root, padding=8)
        right.grid(row=0, column=1, sticky="nsew")
        right.columnconfigure(0, weight=1)
        right.columnconfigure(1, weight=1)
        right.rowconfigure(0, weight=1)
        right.rowconfigure(1, weight=0)

        # Output group
        out_box = ttk.LabelFrame(left, text="采集与文件保存", padding=8)
        out_box.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        for i in range(3):
            out_box.columnconfigure(i, weight=1)

        self.var_out_dir = tk.StringVar()
        self.var_start_index = tk.IntVar()
        self.var_count = tk.IntVar()
        self.var_interval = tk.DoubleVar()
        self.var_color_pattern = tk.StringVar()
        self.var_depth_pattern = tk.StringVar()
        self.var_save_depth_vis = tk.BooleanVar()
        self.var_save_info = tk.BooleanVar()
        self.var_overwrite = tk.BooleanVar()

        ttk.Label(out_box, text="输出目录").grid(row=0, column=0, sticky="w")
        ttk.Entry(out_box, textvariable=self.var_out_dir, width=32).grid(row=0, column=1, sticky="ew")
        ttk.Button(out_box, text="选择", command=self.choose_output_dir).grid(row=0, column=2, padx=(6, 0))

        ttk.Label(out_box, text="起始编号").grid(row=1, column=0, sticky="w")
        ttk.Spinbox(out_box, from_=0, to=999999, textvariable=self.var_start_index, width=10).grid(row=1, column=1, sticky="w")
        ttk.Label(out_box, text="一次数量").grid(row=2, column=0, sticky="w")
        ttk.Spinbox(out_box, from_=1, to=999999, textvariable=self.var_count, width=10).grid(row=2, column=1, sticky="w")
        ttk.Label(out_box, text="间隔秒").grid(row=3, column=0, sticky="w")
        ttk.Spinbox(out_box, from_=0.1, to=9999, increment=0.5, textvariable=self.var_interval, width=10).grid(row=3, column=1, sticky="w")

        ttk.Label(out_box, text="彩色图文件名").grid(row=4, column=0, sticky="w")
        ttk.Entry(out_box, textvariable=self.var_color_pattern, width=24).grid(row=4, column=1, columnspan=2, sticky="ew")
        ttk.Label(out_box, text="深度图文件名").grid(row=5, column=0, sticky="w")
        ttk.Entry(out_box, textvariable=self.var_depth_pattern, width=24).grid(row=5, column=1, columnspan=2, sticky="ew")

        ttk.Checkbutton(out_box, text="保存深度预览图", variable=self.var_save_depth_vis).grid(row=6, column=0, sticky="w")
        ttk.Checkbutton(out_box, text="保存信息文件", variable=self.var_save_info).grid(row=6, column=1, sticky="w")
        ttk.Checkbutton(out_box, text="允许覆盖", variable=self.var_overwrite).grid(row=6, column=2, sticky="w")

        # Camera group
        cam_box = ttk.LabelFrame(left, text="相机基础设置", padding=8)
        cam_box.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        cam_box.columnconfigure(1, weight=1)

        self.var_device_index = tk.IntVar()
        self.var_backend = tk.StringVar()
        self.var_width = tk.IntVar()
        self.var_height = tk.IntVar()
        self.var_fps = tk.IntVar()
        self.var_openni = tk.StringVar()
        self.var_depth_width = tk.IntVar()
        self.var_depth_height = tk.IntVar()
        self.var_depth_fps = tk.IntVar()

        row = 0
        ttk.Label(cam_box, text="RGB 相机编号").grid(row=row, column=0, sticky="w")
        ttk.Spinbox(cam_box, from_=0, to=20, textvariable=self.var_device_index, width=8).grid(row=row, column=1, sticky="w")
        row += 1
        ttk.Label(cam_box, text="后端").grid(row=row, column=0, sticky="w")
        ttk.Combobox(cam_box, textvariable=self.var_backend, values=["auto", "msmf", "dshow", "v4l2"], width=10, state="readonly").grid(row=row, column=1, sticky="w")
        row += 1
        ttk.Label(cam_box, text="RGB 宽高/帧率").grid(row=row, column=0, sticky="w")
        size_frame = ttk.Frame(cam_box)
        size_frame.grid(row=row, column=1, sticky="w")
        ttk.Entry(size_frame, textvariable=self.var_width, width=6).pack(side="left")
        ttk.Label(size_frame, text=" × ").pack(side="left")
        ttk.Entry(size_frame, textvariable=self.var_height, width=6).pack(side="left")
        ttk.Label(size_frame, text=" @ ").pack(side="left")
        ttk.Entry(size_frame, textvariable=self.var_fps, width=5).pack(side="left")
        row += 1
        ttk.Label(cam_box, text="OpenNI2 运行库路径").grid(row=row, column=0, sticky="w")
        ttk.Entry(cam_box, textvariable=self.var_openni, width=30).grid(row=row, column=1, sticky="ew")
        openni_btns = ttk.Frame(cam_box)
        openni_btns.grid(row=row, column=2, padx=(6, 0), sticky="w")
        ttk.Button(openni_btns, text="选择目录", command=self.choose_openni_dir).pack(side="left")
        ttk.Button(openni_btns, text="从zip配置", command=self.choose_openni_zip).pack(side="left", padx=(4, 0))
        row += 1
        ttk.Label(cam_box, text="深度图宽高/帧率").grid(row=row, column=0, sticky="w")
        dsize_frame = ttk.Frame(cam_box)
        dsize_frame.grid(row=row, column=1, sticky="w")
        ttk.Entry(dsize_frame, textvariable=self.var_depth_width, width=6).pack(side="left")
        ttk.Label(dsize_frame, text=" × ").pack(side="left")
        ttk.Entry(dsize_frame, textvariable=self.var_depth_height, width=6).pack(side="left")
        ttk.Label(dsize_frame, text=" @ ").pack(side="left")
        ttk.Entry(dsize_frame, textvariable=self.var_depth_fps, width=5).pack(side="left")

        # Properties group
        prop_box = ttk.LabelFrame(left, text="RGB 相机属性（空白表示不设置）", padding=8)
        prop_box.grid(row=2, column=0, sticky="ew", pady=(0, 8))
        prop_box.columnconfigure(1, weight=1)
        self.prop_vars: Dict[str, tk.StringVar] = {}
        for i, name in enumerate(DEFAULT_PROP_ORDER):
            ttk.Label(prop_box, text=prop_label(name)).grid(row=i, column=0, sticky="w")
            var = tk.StringVar()
            self.prop_vars[name] = var
            ttk.Entry(prop_box, textvariable=var, width=12).grid(row=i, column=1, sticky="w")
            ttk.Button(prop_box, text="读取", command=lambda n=name: self.read_one_prop(n)).grid(row=i, column=2, padx=(4, 0))

        # Action group
        btn_box = ttk.LabelFrame(left, text="操作", padding=8)
        btn_box.grid(row=3, column=0, sticky="ew")
        for i in range(2):
            btn_box.columnconfigure(i, weight=1)
        ttk.Button(btn_box, text="保存配置", command=self.save_config_file).grid(row=0, column=0, sticky="ew", padx=2, pady=2)
        ttk.Button(btn_box, text="应用参数", command=self.apply_params_live).grid(row=0, column=1, sticky="ew", padx=2, pady=2)
        ttk.Button(btn_box, text="打开相机/预览", command=self.start_camera).grid(row=1, column=0, sticky="ew", padx=2, pady=2)
        ttk.Button(btn_box, text="关闭相机", command=self.stop_camera).grid(row=1, column=1, sticky="ew", padx=2, pady=2)
        ttk.Button(btn_box, text="开始自动采集", command=self.start_auto_capture).grid(row=2, column=0, sticky="ew", padx=2, pady=2)
        ttk.Button(btn_box, text="停止自动采集", command=self.stop_auto_capture).grid(row=2, column=1, sticky="ew", padx=2, pady=2)
        ttk.Button(btn_box, text="手动保存一组（S）", command=self.manual_save).grid(row=3, column=0, columnspan=2, sticky="ew", padx=2, pady=2)

        self.var_status = tk.StringVar(value="未打开相机")
        ttk.Label(left, textvariable=self.var_status, foreground="#0b5394", wraplength=360).grid(row=4, column=0, sticky="ew", pady=(8, 0))
        ttk.Label(
            left,
            text="提示：看不到完整操作界面时，可调整显示器分辨率，以 1920×1440 为基准；手动保存按 S。",
            foreground="#7f6000",
            wraplength=360,
            justify="left",
        ).grid(row=5, column=0, sticky="ew", pady=(6, 0))

        # Preview area
        preview_box_color = ttk.LabelFrame(right, text="彩色图 / RGB 预览", padding=6)
        preview_box_depth = ttk.LabelFrame(right, text="深度伪彩色预览", padding=6)
        preview_box_color.grid(row=0, column=0, sticky="nsew", padx=(0, 4))
        preview_box_depth.grid(row=0, column=1, sticky="nsew", padx=(4, 0))
        preview_box_color.columnconfigure(0, weight=1)
        preview_box_color.rowconfigure(0, weight=1)
        preview_box_depth.columnconfigure(0, weight=1)
        preview_box_depth.rowconfigure(0, weight=1)
        self.label_color = ttk.Label(preview_box_color, anchor="center")
        self.label_depth = ttk.Label(preview_box_depth, anchor="center")
        self.label_color.grid(row=0, column=0, sticky="nsew")
        self.label_depth.grid(row=0, column=0, sticky="nsew")

        log_box = ttk.LabelFrame(right, text="日志", padding=6)
        log_box.grid(row=1, column=0, columnspan=2, sticky="nsew", pady=(8, 0))
        log_box.columnconfigure(0, weight=1)
        self.text_log = tk.Text(log_box, height=9, wrap="word")
        self.text_log.grid(row=0, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(log_box, orient="vertical", command=self.text_log.yview)
        scroll.grid(row=0, column=1, sticky="ns")
        self.text_log.configure(yscrollcommand=scroll.set)

    def _load_cfg_into_widgets(self) -> None:
        self.var_out_dir.set(str(deep_get(self.cfg, ("output", "dir"), "dataset")))
        self.var_start_index.set(int(deep_get(self.cfg, ("output", "start_index"), 1) or 1))
        self.var_count.set(int(deep_get(self.cfg, ("output", "count"), 20) or 20))
        self.var_interval.set(float(deep_get(self.cfg, ("capture", "interval_seconds"), 10.0) or 10.0))
        self.var_color_pattern.set(str(deep_get(self.cfg, ("output", "filename", "color"), "{index}_Color.jpg")))
        self.var_depth_pattern.set(str(deep_get(self.cfg, ("output", "filename", "depth"), "{index}_Depth.png")))
        self.var_save_depth_vis.set(bool(deep_get(self.cfg, ("output", "save_depth_vis"), True)))
        self.var_save_info.set(bool(deep_get(self.cfg, ("output", "save_info"), True)))
        self.var_overwrite.set(bool(deep_get(self.cfg, ("output", "overwrite"), False)))

        self.var_device_index.set(int(deep_get(self.cfg, ("color", "device_index"), 0) or 0))
        self.var_backend.set(str(deep_get(self.cfg, ("color", "backend"), "dshow") or "dshow"))
        self.var_width.set(int(deep_get(self.cfg, ("color", "width"), 1920) or 1920))
        self.var_height.set(int(deep_get(self.cfg, ("color", "height"), 1080) or 1080))
        self.var_fps.set(int(deep_get(self.cfg, ("color", "fps"), 30) or 30))
        self.var_openni.set(str(deep_get(self.cfg, ("depth", "openni2_redist"), "") or ""))
        self.var_depth_width.set(int(deep_get(self.cfg, ("depth", "width"), 640) or 640))
        self.var_depth_height.set(int(deep_get(self.cfg, ("depth", "height"), 480) or 480))
        self.var_depth_fps.set(int(deep_get(self.cfg, ("depth", "fps"), 30) or 30))

        props = deep_get(self.cfg, ("color", "cv2_properties"), {}) or {}
        for name, var in self.prop_vars.items():
            value = props.get(name, None)
            var.set("" if value is None else str(value))

    def _widgets_to_cfg(self) -> Dict[str, Any]:
        cfg = copy.deepcopy(self.cfg)
        cfg.setdefault("output", {})
        cfg.setdefault("capture", {})
        cfg.setdefault("color", {})
        cfg.setdefault("depth", {})
        cfg.setdefault("output", {}).setdefault("filename", {})

        cfg["output"]["dir"] = self.var_out_dir.get().strip() or "dataset"
        cfg["output"]["start_index"] = int(self.var_start_index.get())
        cfg["output"]["count"] = int(self.var_count.get())
        cfg["capture"]["interval_seconds"] = float(self.var_interval.get())
        cfg["output"]["filename"]["color"] = self.var_color_pattern.get().strip() or "{index}_Color.jpg"
        cfg["output"]["filename"]["depth"] = self.var_depth_pattern.get().strip() or "{index}_Depth.png"
        cfg["output"]["save_depth_vis"] = bool(self.var_save_depth_vis.get())
        cfg["output"]["save_info"] = bool(self.var_save_info.get())
        cfg["output"]["overwrite"] = bool(self.var_overwrite.get())

        cfg["color"]["device_index"] = int(self.var_device_index.get())
        cfg["color"]["backend"] = self.var_backend.get().strip() or "dshow"
        cfg["color"]["width"] = int(self.var_width.get())
        cfg["color"]["height"] = int(self.var_height.get())
        cfg["color"]["fps"] = int(self.var_fps.get())
        cfg["depth"]["openni2_redist"] = self.var_openni.get().strip()
        cfg["depth"]["width"] = int(self.var_depth_width.get())
        cfg["depth"]["height"] = int(self.var_depth_height.get())
        cfg["depth"]["fps"] = int(self.var_depth_fps.get())

        props: Dict[str, Optional[float]] = {}
        for name, var in self.prop_vars.items():
            s = var.get().strip()
            if s == "":
                props[name] = None
            else:
                try:
                    props[name] = float(s)
                except ValueError:
                    raise ValueError(f"相机属性 {prop_label(name)} 的值不是数字：{s}")
        cfg["color"]["cv2_properties"] = props
        return cfg

    # ---------------- Helpers ----------------
    def _log(self, msg: str) -> None:
        t = time.strftime("%H:%M:%S")
        self.text_log.insert("end", f"[{t}] {msg}\n")
        self.text_log.see("end")

    def choose_output_dir(self) -> None:
        d = filedialog.askdirectory(title="选择输出目录")
        if d:
            self.var_out_dir.set(d)

    def choose_openni_dir(self) -> None:
        d = filedialog.askdirectory(
            title="选择 OpenNI2 运行库目录，例如 Win64-Release/sdk/libs"
        )
        if d:
            p = Path(d)
            # 用户有时会选择 SDK 根目录，这里自动补全到 Win64-Release/sdk/libs。
            candidates = [
                p,
                p / "Win64-Release" / "sdk" / "libs",
                p / "Win32-Release" / "sdk" / "libs",
                p / "sdk" / "libs",
            ]
            for c in candidates:
                if looks_like_openni_redist(c):
                    self.var_openni.set(str(c))
                    self._log(f"OpenNI2 路径已设置：{c}")
                    return
            self.var_openni.set(d)
            self._log("已设置 OpenNI2 路径，但未检测到 OpenNI2.dll/OpenNI2/Drivers；如果打开深度失败，请重新选择 Win64-Release/sdk/libs。")

    def choose_openni_zip(self) -> None:
        zip_path = filedialog.askopenfilename(
            title="选择 Orbbec OpenNI2 Windows zip",
            filetypes=[("Zip files", "*.zip"), ("All files", "*.*")],
        )
        if not zip_path:
            return
        try:
            project_dir = Path(__file__).resolve().parent
            target_dir = project_dir / "third_party" / "OpenNI2"
            target_dir.mkdir(parents=True, exist_ok=True)
            self._log(f"开始解压 OpenNI2：{zip_path}")
            with zipfile.ZipFile(zip_path, "r") as zf:
                zf.extractall(target_dir)

            candidates = list(target_dir.glob("**/Win64-Release/sdk/libs"))
            candidates += list(target_dir.glob("**/Win32-Release/sdk/libs"))
            good = [c for c in candidates if looks_like_openni_redist(c)]
            if not good:
                raise RuntimeError("解压完成，但没有找到 Win64-Release/sdk/libs/OpenNI2.dll")
            redist = good[0]
            self.var_openni.set(str(redist))
            self.save_config_file()
            self._log(f"OpenNI2 已配置并写入 config.yaml：{redist}")
            messagebox.showinfo("OpenNI2 配置完成", f"已设置 OpenNI2 运行库路径，并已写入配置文件：\n{redist}")
        except Exception as e:
            messagebox.showerror("OpenNI2 zip 配置失败", str(e))

    def save_config_file(self) -> None:
        """Save GUI values directly back to the config file used to start the GUI."""
        try:
            cfg = self._widgets_to_cfg()
            save_path = self.config_path
            with open(save_path, "w", encoding="utf-8") as f:
                yaml.safe_dump(cfg, f, allow_unicode=True, sort_keys=False)
            self.cfg = cfg
            self._log(f"已同步保存到配置文件：{save_path}")
        except Exception as e:
            messagebox.showerror("保存配置失败", str(e))

    def read_one_prop(self, name: str) -> None:
        if self.color_cam is None or self.color_cam.cap is None:
            messagebox.showwarning("未打开相机", "请先点击『打开相机/预览』。")
            return
        prop_id = CV2_PROP_MAP.get(name)
        if prop_id is None:
            return
        val = self.color_cam.cap.get(prop_id)
        self.prop_vars[name].set(str(val))
        self._log(f"读取 {prop_label(name)}: {val}")

    def apply_params_live(self) -> None:
        try:
            self.cfg = self._widgets_to_cfg()
            if self.color_cam is not None and self.color_cam.cap is not None:
                for name, var in self.prop_vars.items():
                    s = var.get().strip()
                    if s == "":
                        continue
                    prop_id = CV2_PROP_MAP.get(name)
                    if prop_id is None:
                        continue
                    value = float(s)
                    ok = self.color_cam.cap.set(prop_id, value)
                    actual = self.color_cam.cap.get(prop_id)
                    self._log(f"应用 {prop_label(name)}={value}, ok={ok}, actual={actual}")
            else:
                self._log("配置已更新；相机未打开，参数会在下次打开时应用。")
        except Exception as e:
            messagebox.showerror("应用参数失败", str(e))

    # ---------------- Camera loop ----------------
    def start_camera(self) -> None:
        if self.running_camera:
            self._log("相机已经打开。")
            return
        try:
            self.cfg = self._widgets_to_cfg()
            self.color_cam = ColorCamera(self.cfg) if deep_get(self.cfg, ("color", "enabled"), True) else None
            self.depth_cam = DepthCamera(self.cfg) if deep_get(self.cfg, ("depth", "enabled"), True) else None
            if self.color_cam:
                self.color_cam.open()
            if self.depth_cam:
                self.depth_cam.open()
            self.running_camera = True
            self.var_status.set("相机已打开，正在预览")
            self._log("相机已打开。")
            self.root.after(10, self._update_loop)
        except Exception as e:
            self.stop_camera()
            messagebox.showerror("打开相机失败", str(e))
            self._log(f"打开相机失败：{e}")

    def stop_camera(self) -> None:
        self.auto_capturing = False
        self.running_camera = False
        try:
            if self.color_cam:
                self.color_cam.release()
            if self.depth_cam:
                self.depth_cam.release()
        finally:
            self.color_cam = None
            self.depth_cam = None
            self.var_status.set("相机已关闭")
            self._log("相机已关闭。")

    def _update_loop(self) -> None:
        if not self.running_camera:
            return
        try:
            if self.color_cam:
                c, cts = self.color_cam.read()
                if c is not None:
                    self.last_color, self.last_color_ts = c, cts
            if self.depth_cam:
                d, dts = self.depth_cam.read()
                if d is not None:
                    self.last_depth, self.last_depth_ts = d, dts

            self._update_preview_images()
            self._maybe_auto_save()
        except Exception as e:
            self._log(f"循环错误：{e}")

        self.root.after(15, self._update_loop)

    def _update_preview_images(self) -> None:
        if self.last_color is not None:
            img = self._cv_to_tk(self.last_color, max_size=(620, 520))
            self.tk_color_img = img
            self.label_color.configure(image=img)
        if self.last_depth is not None:
            max_depth = int(deep_get(self.cfg, ("depth_vis", "max_depth_mm"), 3000) or 3000)
            invalid_black = bool(deep_get(self.cfg, ("depth_vis", "invalid_to_black"), True))
            depth_vis = make_depth_vis(self.last_depth, max_depth, invalid_black)
            # 中心十字方便看中心深度
            h, w = depth_vis.shape[:2]
            cv2.drawMarker(depth_vis, (w // 2, h // 2), (255, 255, 255), cv2.MARKER_CROSS, 18, 2)
            img = self._cv_to_tk(depth_vis, max_size=(620, 520))
            self.tk_depth_img = img
            self.label_depth.configure(image=img)

        stats = self._depth_stats_text()
        auto = "自动采集中" if self.auto_capturing else "预览中"
        self.var_status.set(f"{auto} | 已保存 {self.saved_count}/{self.var_count.get()} | 当前编号 {self.next_index} | {stats}")

    def _cv_to_tk(self, bgr: np.ndarray, max_size=(600, 450)) -> ImageTk.PhotoImage:
        if bgr.ndim == 2:
            rgb = cv2.cvtColor(bgr, cv2.COLOR_GRAY2RGB)
        else:
            rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        pil = Image.fromarray(rgb)
        pil.thumbnail(max_size, Image.Resampling.LANCZOS)
        return ImageTk.PhotoImage(pil)

    def _depth_stats_text(self) -> str:
        if self.last_depth is None:
            return "Depth: 无"
        valid = self.last_depth[self.last_depth > 0]
        if valid.size == 0:
            return "Depth: 有效 0%"
        h, w = self.last_depth.shape
        roi = self.last_depth[max(0, h//2-4):min(h, h//2+5), max(0, w//2-4):min(w, w//2+5)]
        roi_valid = roi[roi > 0]
        center = float(np.median(roi_valid)) if roi_valid.size else None
        med = float(np.median(valid))
        ratio = valid.size / self.last_depth.size * 100
        if center is None:
            return f"Depth: 有效 {ratio:.1f}%, 中位 {med:.0f}mm"
        return f"Depth: 有效 {ratio:.1f}%, 中位 {med:.0f}mm, 中心 {center:.0f}mm"

    # ---------------- Capture ----------------
    def start_auto_capture(self) -> None:
        if not self.running_camera:
            self.start_camera()
            if not self.running_camera:
                return
        try:
            self.cfg = self._widgets_to_cfg()
            self.next_index = int(self.var_start_index.get())
            self.saved_count = 0
            self.auto_capturing = True
            self.last_auto_save_time = 0.0  # 启动后立即保存第一组
            self._log(f"开始自动采集：start={self.next_index}, count={self.var_count.get()}, interval={self.var_interval.get()}s")
        except Exception as e:
            messagebox.showerror("开始自动采集失败", str(e))

    def stop_auto_capture(self) -> None:
        self.auto_capturing = False
        self._log("已停止自动采集。")

    def _maybe_auto_save(self) -> None:
        if not self.auto_capturing:
            return
        count = int(self.var_count.get())
        if self.saved_count >= count:
            self.auto_capturing = False
            self._log(f"自动采集完成，共保存 {self.saved_count} 组。")
            return
        now = time.time()
        interval = float(self.var_interval.get())
        if self.last_auto_save_time == 0.0 or now - self.last_auto_save_time >= interval:
            self._save_current_pair()
            self.last_auto_save_time = time.time()

    def manual_save(self) -> None:
        if not self.running_camera:
            messagebox.showwarning("未打开相机", "请先打开相机。")
            return
        try:
            self.cfg = self._widgets_to_cfg()
            if self.next_index < int(self.var_start_index.get()):
                self.next_index = int(self.var_start_index.get())
            self._save_current_pair()
        except Exception as e:
            messagebox.showerror("手动保存失败", str(e))

    def on_manual_save_shortcut(self, event: tk.Event) -> Optional[str]:
        """按 S 手动保存；编辑输入框时不触发，避免输入文件名时误拍。"""
        if isinstance(event.widget, (tk.Entry, ttk.Entry, ttk.Spinbox)):
            return None
        self.manual_save()
        return "break"

    def _save_current_pair(self) -> None:
        if self.last_color is None:
            raise RuntimeError("没有 RGB 帧，无法保存")
        if self.last_depth is None:
            raise RuntimeError("没有 Depth 帧，无法保存")
        pair = FramePair(self.last_color, self.last_depth, self.last_color_ts, self.last_depth_ts)
        save_frame_pair(self.cfg, self.next_index, pair)
        self._log(f"已保存编号 {self.next_index}")
        self.next_index += 1
        self.saved_count += 1

    def on_close(self) -> None:
        self.stop_camera()
        self.root.destroy()


def main() -> None:
    import argparse
    parser = argparse.ArgumentParser(description="Astra 数据集可视化采集 GUI")
    parser.add_argument("--config", default="config.yaml", help="配置文件路径")
    args = parser.parse_args()

    root = tk.Tk()
    app = CaptureGUI(root, args.config)
    root.mainloop()


if __name__ == "__main__":
    main()
