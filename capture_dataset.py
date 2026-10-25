#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Astra Pro Plus RGB + Depth 数据集采集程序

功能：
- RGB 使用 OpenCV/UVC 读取
- Depth 使用 OpenNI2 读取，并保存为 16-bit PNG
- 可配置曝光、对比度、增益等相机属性
- 可配置自动拍摄间隔、起始编号、一次拍摄数量、文件命名格式

退出：预览窗口按 q；或 Ctrl+C。
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

import cv2
import numpy as np
import yaml


CV2_PROP_MAP = {
    "brightness": cv2.CAP_PROP_BRIGHTNESS,
    "contrast": cv2.CAP_PROP_CONTRAST,
    "saturation": cv2.CAP_PROP_SATURATION,
    "hue": cv2.CAP_PROP_HUE,
    "gain": cv2.CAP_PROP_GAIN,
    "exposure": cv2.CAP_PROP_EXPOSURE,
    "auto_exposure": cv2.CAP_PROP_AUTO_EXPOSURE,
    "gamma": cv2.CAP_PROP_GAMMA,
    "sharpness": getattr(cv2, "CAP_PROP_SHARPNESS", 20),
    "auto_wb": cv2.CAP_PROP_AUTO_WB,
    "wb_temperature": cv2.CAP_PROP_WB_TEMPERATURE,
    "focus": cv2.CAP_PROP_FOCUS,
}


@dataclass
class FramePair:
    color: Optional[np.ndarray]
    depth: Optional[np.ndarray]
    color_timestamp: Optional[float]
    depth_timestamp: Optional[float]


def load_config(path: str) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def deep_get(d: Dict[str, Any], keys: Tuple[str, ...], default: Any = None) -> Any:
    cur = d
    for k in keys:
        if not isinstance(cur, dict) or k not in cur:
            return default
        cur = cur[k]
    return cur


def looks_like_openni_redist(path: Path) -> bool:
    """Return True if path is an OpenNI2 runtime/lib directory usable by openni2.initialize()."""
    return (
        path.exists()
        and (path / "OpenNI2.dll").exists()
        and (path / "OpenNI2" / "Drivers").exists()
    )


def find_openni_redist_from_config_value(value: str) -> str:
    """
    Accept either the exact libs directory, the SDK root directory, or an empty value.
    This is tuned for Orbbec OpenNI_2.3.0.86 Windows package layout:
    <root>/Win64-Release/sdk/libs/OpenNI2.dll
    """
    candidates = []
    raw = (value or "").strip().strip('"')
    here = Path(__file__).resolve().parent
    if raw:
        base = Path(raw)
        bases = [base]
        if not base.is_absolute():
            bases.append(here / base)
        for b in bases:
            candidates.extend([
                b,
                b / "Win64-Release" / "sdk" / "libs",
                b / "Win32-Release" / "sdk" / "libs",
                b / "sdk" / "libs",
            ])

    # Useful defaults for this project.
    candidates.extend([
        here / "third_party" / "OpenNI2" / "OpenNI_2.3.0.86_202210111950_4c8f5aa4_beta6_windows" / "Win64-Release" / "sdk" / "libs",
        here / "third_party" / "OpenNI_2.3.0.86_202210111950_4c8f5aa4_beta6_windows" / "Win64-Release" / "sdk" / "libs",
        here / "OpenNI_2.3.0.86_202210111950_4c8f5aa4_beta6_windows" / "Win64-Release" / "sdk" / "libs",
    ])

    for c in candidates:
        if looks_like_openni_redist(c):
            return str(c)

    return raw


def format_index(index: int, width: int) -> str:
    if width and width > 0:
        return f"{index:0{width}d}"
    return str(index)


def build_filename(pattern: str, index: int, width: int) -> str:
    idx = format_index(index, width)
    return pattern.format(index=idx, raw_index=index)


def ensure_output_paths(cfg: Dict[str, Any], index: int) -> Dict[str, Path]:
    out_dir = Path(deep_get(cfg, ("output", "dir"), "dataset"))
    out_dir.mkdir(parents=True, exist_ok=True)

    width = int(deep_get(cfg, ("output", "index_width"), 0) or 0)
    filename_cfg = deep_get(cfg, ("output", "filename"), {})

    paths = {
        "color": out_dir / build_filename(filename_cfg.get("color", "{index}_Color.jpg"), index, width),
        "depth": out_dir / build_filename(filename_cfg.get("depth", "{index}_Depth.png"), index, width),
        "depth_vis": out_dir / build_filename(filename_cfg.get("depth_vis", "{index}_DepthVis.jpg"), index, width),
        "info": out_dir / build_filename(filename_cfg.get("info", "{index}_Info.json"), index, width),
    }

    overwrite = bool(deep_get(cfg, ("output", "overwrite"), False))
    if not overwrite:
        for key, p in paths.items():
            if key == "depth_vis" and not deep_get(cfg, ("output", "save_depth_vis"), True):
                continue
            if key == "info" and not deep_get(cfg, ("output", "save_info"), True):
                continue
            if p.exists():
                raise FileExistsError(f"文件已存在，为避免覆盖已停止：{p}\n"
                                      f"可修改 output.start_index 或设置 output.overwrite: true")
    return paths


class ColorCamera:
    def __init__(self, cfg: Dict[str, Any]):
        self.cfg = cfg
        self.cap: Optional[cv2.VideoCapture] = None

    def open(self) -> None:
        color_cfg = self.cfg.get("color", {})
        device_index = int(color_cfg.get("device_index", 0))
        backend_name = str(color_cfg.get("backend", "auto")).lower()

        backend = 0
        if backend_name == "dshow":
            backend = cv2.CAP_DSHOW
        elif backend_name == "msmf":
            backend = cv2.CAP_MSMF
        elif backend_name == "v4l2":
            backend = cv2.CAP_V4L2
        elif backend_name == "auto":
            if platform.system().lower().startswith("win") and color_cfg.get("windows_prefer_dshow", True):
                backend = cv2.CAP_DSHOW
            else:
                backend = 0
        else:
            raise ValueError(f"未知 color.backend: {backend_name}，可选 auto/msmf/dshow/v4l2")

        self._apply_linux_v4l2_controls_before_open()

        if backend:
            cap = cv2.VideoCapture(device_index, backend)
        else:
            cap = cv2.VideoCapture(device_index)

        if not cap.isOpened():
            if platform.system().lower().startswith("win"):
                hint = "请尝试修改 config.yaml 里的 color.device_index，或运行 tools/list_rgb_devices_windows.bat 查看可用编号。"
            else:
                hint = "请尝试修改 config.yaml 里的 color.device_index，或运行 tools/list_video_devices.sh。"
            raise RuntimeError(
                f"无法打开 RGB 相机 device_index={device_index}。" + hint
            )

        self.cap = cap
        self._apply_basic_stream_settings()
        self._apply_cv2_properties()

    def _apply_linux_v4l2_controls_before_open(self) -> None:
        if platform.system().lower() != "linux":
            return
        color_cfg = self.cfg.get("color", {})
        controls = color_cfg.get("linux_v4l2_controls") or {}
        if not controls:
            return
        dev = str(color_cfg.get("linux_v4l2_device", "/dev/video0"))
        for name, value in controls.items():
            cmd = ["v4l2-ctl", "-d", dev, "-c", f"{name}={value}"]
            try:
                subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                print(f"[v4l2] 已设置 {dev}: {name}={value}")
            except FileNotFoundError:
                print("[v4l2] 未找到 v4l2-ctl；如需 Linux 下设置曝光/增益，请安装 v4l-utils。", file=sys.stderr)
                return
            except subprocess.CalledProcessError as e:
                print(f"[v4l2] 设置失败 {name}={value}: {e.stderr.strip()}", file=sys.stderr)

    def _apply_basic_stream_settings(self) -> None:
        assert self.cap is not None
        color_cfg = self.cfg.get("color", {})

        fourcc = color_cfg.get("fourcc", None)
        if fourcc:
            fourcc_str = str(fourcc)
            if len(fourcc_str) == 4:
                self.cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*fourcc_str))

        width = color_cfg.get("width", None)
        height = color_cfg.get("height", None)
        fps = color_cfg.get("fps", None)
        if width:
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, int(width))
        if height:
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, int(height))
        if fps:
            self.cap.set(cv2.CAP_PROP_FPS, int(fps))

    def _apply_cv2_properties(self) -> None:
        assert self.cap is not None
        props = deep_get(self.cfg, ("color", "cv2_properties"), {}) or {}
        for name, value in props.items():
            if value is None:
                continue
            prop_id = CV2_PROP_MAP.get(name)
            if prop_id is None:
                print(f"[cv2] 未知属性，跳过：{name}", file=sys.stderr)
                continue
            ok = self.cap.set(prop_id, float(value))
            actual = self.cap.get(prop_id)
            print(f"[cv2] set {name}={value}, ok={ok}, actual={actual}")

    def read(self) -> Tuple[Optional[np.ndarray], Optional[float]]:
        if self.cap is None:
            return None, None
        ret, frame = self.cap.read()
        if not ret or frame is None:
            return None, None
        return frame, time.time()

    def release(self) -> None:
        if self.cap is not None:
            self.cap.release()
            self.cap = None


class DepthCamera:
    def __init__(self, cfg: Dict[str, Any]):
        self.cfg = cfg
        self.openni2 = None
        self.c_api = None
        self.dev = None
        self.stream = None
        self.width = int(deep_get(cfg, ("depth", "width"), 640))
        self.height = int(deep_get(cfg, ("depth", "height"), 480))

    def open(self) -> None:
        try:
            from openni import openni2  # type: ignore
            from openni import _openni2 as c_api  # type: ignore
        except Exception:
            try:
                from primesense import openni2  # type: ignore
                from primesense import _openni2 as c_api  # type: ignore
            except Exception as e:
                raise RuntimeError(
                    "无法导入 openni/primesense Python bindings。请先执行 pip install openni，"
                    "并安装/解压 OpenNI2 SDK。"
                ) from e

        self.openni2 = openni2
        self.c_api = c_api

        redist_raw = str(deep_get(self.cfg, ("depth", "openni2_redist"), "") or "").strip()
        redist = find_openni_redist_from_config_value(redist_raw)
        if redist:
            redist_path = Path(redist)
            if not looks_like_openni_redist(redist_path):
                raise RuntimeError(
                    "depth.openni2_redist 不是可用的 OpenNI2 运行库目录：\n"
                    f"  {redist}\n"
                    "请确认该目录下有 OpenNI2.dll 以及 OpenNI2/Drivers/orbbec.dll。\n"
                    "针对你上传的 OpenNI_2.3.0.86 Windows 包，应该选择：\n"
                    "  .../Win64-Release/sdk/libs"
                )
            print(f"[depth] OpenNI2 redist/libs: {redist_path}")
            openni2.initialize(str(redist_path))
        else:
            # 如果系统已配置 OPENNI2_REDIST 或 PATH，允许直接初始化。
            openni2.initialize()

        self.dev = openni2.Device.open_any()
        self.stream = self.dev.create_depth_stream()
        self._set_video_mode()
        self.stream.start()
        print("[depth] OpenNI2 depth stream started")

    def _set_video_mode(self) -> None:
        assert self.stream is not None
        assert self.c_api is not None
        fps = int(deep_get(self.cfg, ("depth", "fps"), 30))
        pixel_format_name = str(deep_get(self.cfg, ("depth", "pixel_format"), "depth_1_mm")).lower()

        if pixel_format_name == "depth_1_mm":
            pix = self.c_api.OniPixelFormat.ONI_PIXEL_FORMAT_DEPTH_1_MM
        elif pixel_format_name in ("depth_100_um", "depth_100um"):
            pix = self.c_api.OniPixelFormat.ONI_PIXEL_FORMAT_DEPTH_100_UM
        else:
            raise ValueError(f"未知 depth.pixel_format: {pixel_format_name}")

        mode = self.c_api.OniVideoMode(
            pixelFormat=pix,
            resolutionX=self.width,
            resolutionY=self.height,
            fps=fps,
        )
        try:
            self.stream.set_video_mode(mode)
        except Exception as e:
            print(f"[depth] 设置视频模式失败，将尝试使用默认模式：{e}", file=sys.stderr)

    def read(self) -> Tuple[Optional[np.ndarray], Optional[float]]:
        if self.stream is None:
            return None, None
        frame = self.stream.read_frame()
        ts = time.time()
        h = frame.height
        w = frame.width
        try:
            buf = frame.get_buffer_as_uint16()
            depth = np.ndarray((h, w), dtype=np.uint16, buffer=buf).copy()
        except Exception:
            data = np.asarray(frame.get_buffer_as_uint16(), dtype=np.uint16)
            depth = data.reshape((h, w)).copy()
        return depth, ts

    def release(self) -> None:
        try:
            if self.stream is not None:
                self.stream.stop()
        except Exception:
            pass
        try:
            if self.openni2 is not None:
                self.openni2.unload()
        except Exception:
            pass
        self.stream = None
        self.dev = None


def make_depth_vis(depth: np.ndarray, max_depth_mm: int = 3000, invalid_to_black: bool = True) -> np.ndarray:
    clipped = np.clip(depth.astype(np.float32), 0, float(max_depth_mm))
    vis_gray = cv2.convertScaleAbs(clipped, alpha=255.0 / max(1, max_depth_mm))
    vis = cv2.applyColorMap(vis_gray, cv2.COLORMAP_JET)
    if invalid_to_black:
        vis[depth == 0] = (0, 0, 0)
    return vis


def save_frame_pair(cfg: Dict[str, Any], index: int, pair: FramePair) -> None:
    paths = ensure_output_paths(cfg, index)

    if pair.color is None:
        raise RuntimeError("本次保存失败：没有 RGB 帧")
    if pair.depth is None:
        raise RuntimeError("本次保存失败：没有 Depth 帧")

    ok_color = cv2.imwrite(str(paths["color"]), pair.color)
    if not ok_color:
        raise RuntimeError(f"RGB 保存失败：{paths['color']}")

    # 16-bit PNG，保留真实深度值。不要转成 8-bit。
    if pair.depth.dtype != np.uint16:
        depth_to_save = pair.depth.astype(np.uint16)
    else:
        depth_to_save = pair.depth
    ok_depth = cv2.imwrite(str(paths["depth"]), depth_to_save)
    if not ok_depth:
        raise RuntimeError(f"Depth 保存失败：{paths['depth']}")

    if bool(deep_get(cfg, ("output", "save_depth_vis"), True)):
        max_depth = int(deep_get(cfg, ("depth_vis", "max_depth_mm"), 3000))
        invalid_black = bool(deep_get(cfg, ("depth_vis", "invalid_to_black"), True))
        vis = make_depth_vis(depth_to_save, max_depth, invalid_black)
        cv2.imwrite(str(paths["depth_vis"]), vis)

    if bool(deep_get(cfg, ("output", "save_info"), True)):
        info = {
            "index": index,
            "saved_at": datetime.now().isoformat(timespec="milliseconds"),
            "files": {k: str(v) for k, v in paths.items()},
            "color": {
                "shape": list(pair.color.shape),
                "timestamp_unix": pair.color_timestamp,
                "device_index": deep_get(cfg, ("color", "device_index"), None),
                "width_config": deep_get(cfg, ("color", "width"), None),
                "height_config": deep_get(cfg, ("color", "height"), None),
                "fps_config": deep_get(cfg, ("color", "fps"), None),
                "cv2_properties": deep_get(cfg, ("color", "cv2_properties"), {}),
                "linux_v4l2_controls": deep_get(cfg, ("color", "linux_v4l2_controls"), {}),
            },
            "depth": {
                "shape": list(pair.depth.shape),
                "dtype": str(pair.depth.dtype),
                "timestamp_unix": pair.depth_timestamp,
                "unit_assumption": "mm when depth.pixel_format=depth_1_mm",
                "width_config": deep_get(cfg, ("depth", "width"), None),
                "height_config": deep_get(cfg, ("depth", "height"), None),
                "fps_config": deep_get(cfg, ("depth", "fps"), None),
                "valid_pixel_ratio": float(np.count_nonzero(pair.depth > 0) / pair.depth.size),
                "min_nonzero_mm": int(pair.depth[pair.depth > 0].min()) if np.any(pair.depth > 0) else None,
                "max_nonzero_mm": int(pair.depth[pair.depth > 0].max()) if np.any(pair.depth > 0) else None,
            },
        }
        with open(paths["info"], "w", encoding="utf-8") as f:
            json.dump(info, f, ensure_ascii=False, indent=2)

    print(f"[save] {index}: {paths['color'].name}, {paths['depth'].name}")



def get_visual_cfg(cfg: Dict[str, Any]) -> Dict[str, Any]:
    """兼容旧版 capture.show_preview/preview_scale，同时支持新版 visualization 配置。"""
    vis = cfg.get("visualization", {}) or {}
    capture_cfg = cfg.get("capture", {}) or {}

    enabled = vis.get("enabled", capture_cfg.get("show_preview", True))
    scale = vis.get("scale", capture_cfg.get("preview_scale", 0.5))
    window_name = vis.get("window_name", "Astra RGB + Depth Capture")

    return {
        "enabled": bool(enabled),
        "window_name": str(window_name),
        "scale": float(scale or 1.0),
        "layout": str(vis.get("layout", "horizontal")).lower(),
        "show_color": bool(vis.get("show_color", True)),
        "show_depth": bool(vis.get("show_depth", True)),
        "show_overlay": bool(vis.get("show_overlay", False)),
        "show_status": bool(vis.get("show_status", True)),
        "show_depth_stats": bool(vis.get("show_depth_stats", True)),
        "show_center_depth": bool(vis.get("show_center_depth", True)),
        "center_roi_size": int(vis.get("center_roi_size", 9) or 9),
        "manual_save_key": str(vis.get("manual_save_key", "s")),
        "pause_key": str(vis.get("pause_key", "p")),
    }


def put_text(img: np.ndarray, text: str, org: Tuple[int, int], scale: float = 0.7,
             color: Tuple[int, int, int] = (255, 255, 255), thickness: int = 2) -> None:
    # 先画黑色描边，再画白字，复杂背景下更容易看清。
    x, y = org
    cv2.putText(img, text, (x, y), cv2.FONT_HERSHEY_SIMPLEX, scale, (0, 0, 0), thickness + 2, cv2.LINE_AA)
    cv2.putText(img, text, (x, y), cv2.FONT_HERSHEY_SIMPLEX, scale, color, thickness, cv2.LINE_AA)


def add_panel_title(img: np.ndarray, title: str) -> np.ndarray:
    out = img.copy()
    overlay = out.copy()
    cv2.rectangle(overlay, (0, 0), (out.shape[1], 38), (0, 0, 0), -1)
    out = cv2.addWeighted(overlay, 0.45, out, 0.55, 0)
    put_text(out, title, (12, 26), scale=0.7)
    return out


def resize_to_height(img: np.ndarray, height: int) -> np.ndarray:
    if img.shape[0] == height:
        return img
    scale = height / img.shape[0]
    width = max(1, int(img.shape[1] * scale))
    return cv2.resize(img, (width, height), interpolation=cv2.INTER_AREA)


def resize_to_width(img: np.ndarray, width: int) -> np.ndarray:
    if img.shape[1] == width:
        return img
    scale = width / img.shape[1]
    height = max(1, int(img.shape[0] * scale))
    return cv2.resize(img, (width, height), interpolation=cv2.INTER_AREA)


def depth_statistics(depth: Optional[np.ndarray], center_roi_size: int = 9) -> Dict[str, Any]:
    if depth is None:
        return {"valid_ratio": None, "min": None, "median": None, "max": None, "center": None}

    valid = depth[depth > 0]
    stats = {
        "valid_ratio": float(valid.size / depth.size) if depth.size else 0.0,
        "min": int(valid.min()) if valid.size else None,
        "median": float(np.median(valid)) if valid.size else None,
        "max": int(valid.max()) if valid.size else None,
        "center": None,
    }

    h, w = depth.shape
    r = max(1, center_roi_size // 2)
    cy, cx = h // 2, w // 2
    roi = depth[max(0, cy - r):min(h, cy + r + 1), max(0, cx - r):min(w, cx + r + 1)]
    roi_valid = roi[roi > 0]
    if roi_valid.size:
        stats["center"] = float(np.median(roi_valid))
    return stats


def make_visualization(
    color: Optional[np.ndarray],
    depth: Optional[np.ndarray],
    cfg: Dict[str, Any],
    saved: Optional[int] = None,
    count: Optional[int] = None,
    next_capture: Optional[float] = None,
    current_index: Optional[int] = None,
    paused: bool = False,
    mode_label: str = "capture",
) -> Optional[np.ndarray]:
    """生成一个实时可视化面板：RGB、DepthVis、可选 Overlay、状态栏、深度统计。"""
    vis_cfg = get_visual_cfg(cfg)
    panels = []

    if color is not None and vis_cfg["show_color"]:
        c_panel = color.copy()
        c_panel = add_panel_title(c_panel, "Color / RGB")
        panels.append(c_panel)

    depth_vis_img = None
    if depth is not None:
        max_depth = int(deep_get(cfg, ("depth_vis", "max_depth_mm"), 3000))
        invalid_black = bool(deep_get(cfg, ("depth_vis", "invalid_to_black"), True))
        depth_vis_img = make_depth_vis(depth, max_depth, invalid_black)
        if vis_cfg["show_center_depth"]:
            h, w = depth_vis_img.shape[:2]
            cv2.drawMarker(depth_vis_img, (w // 2, h // 2), (255, 255, 255), markerType=cv2.MARKER_CROSS, markerSize=18, thickness=2)
        if vis_cfg["show_depth"]:
            d_panel = add_panel_title(depth_vis_img, "Depth visualization")
            panels.append(d_panel)

    if color is not None and depth_vis_img is not None and vis_cfg["show_overlay"]:
        d_resized = cv2.resize(depth_vis_img, (color.shape[1], color.shape[0]), interpolation=cv2.INTER_NEAREST)
        overlay = cv2.addWeighted(color, 0.62, d_resized, 0.38, 0)
        overlay = add_panel_title(overlay, "Rough RGB-depth overlay")
        panels.append(overlay)

    if not panels:
        return None

    if vis_cfg["layout"] == "vertical":
        target_w = max(p.shape[1] for p in panels)
        panels = [resize_to_width(p, target_w) for p in panels]
        dashboard = np.vstack(panels)
    else:
        target_h = max(p.shape[0] for p in panels)
        panels = [resize_to_height(p, target_h) for p in panels]
        dashboard = np.hstack(panels)

    if vis_cfg["show_status"]:
        status_lines = []
        if saved is not None and count is not None:
            status_lines.append(f"mode={mode_label} | saved {saved}/{count}")
        else:
            status_lines.append(f"mode={mode_label}")
        if current_index is not None:
            status_lines.append(f"next index={current_index}")
        if next_capture is not None and not paused:
            status_lines.append(f"next capture in {max(0.0, next_capture - time.time()):.1f}s")
        if paused:
            status_lines.append("PAUSED")

        exit_key = str(deep_get(cfg, ("capture", "exit_key"), "q"))
        status_lines.append(f"keys: {vis_cfg['manual_save_key']}=save now, {vis_cfg['pause_key']}=pause, {exit_key}=quit")

        if vis_cfg["show_depth_stats"] and depth is not None:
            stats = depth_statistics(depth, vis_cfg["center_roi_size"])
            valid = stats["valid_ratio"]
            med = stats["median"]
            center = stats["center"]
            if valid is not None:
                status_lines.append(f"depth valid={valid*100:.1f}% | median={med:.0f}mm | center={center:.0f}mm" if med is not None and center is not None else f"depth valid={valid*100:.1f}%")

        # 顶部半透明状态条
        overlay = dashboard.copy()
        bar_h = 34 * len(status_lines) + 10
        cv2.rectangle(overlay, (0, 0), (dashboard.shape[1], min(bar_h, dashboard.shape[0])), (0, 0, 0), -1)
        dashboard = cv2.addWeighted(overlay, 0.42, dashboard, 0.58, 0)
        y = 30
        for line in status_lines:
            put_text(dashboard, line, (18, y), scale=0.7)
            y += 32

    scale = vis_cfg["scale"]
    if scale != 1.0:
        dashboard = cv2.resize(dashboard, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    return dashboard

def apply_cli_overrides(cfg: Dict[str, Any], args: argparse.Namespace) -> Dict[str, Any]:
    if args.out is not None:
        cfg.setdefault("output", {})["dir"] = args.out
    if args.start_index is not None:
        cfg.setdefault("output", {})["start_index"] = args.start_index
    if args.count is not None:
        cfg.setdefault("output", {})["count"] = args.count
    if args.interval is not None:
        cfg.setdefault("capture", {})["interval_seconds"] = args.interval
    if args.no_preview:
        cfg.setdefault("capture", {})["show_preview"] = False
    if args.color_device is not None:
        cfg.setdefault("color", {})["device_index"] = args.color_device
    if args.openni_redist is not None:
        cfg.setdefault("depth", {})["openni2_redist"] = args.openni_redist
    return cfg


def capture_loop(cfg: Dict[str, Any]) -> None:
    color_enabled = bool(deep_get(cfg, ("color", "enabled"), True))
    depth_enabled = bool(deep_get(cfg, ("depth", "enabled"), True))

    if not color_enabled and not depth_enabled:
        raise RuntimeError("color.enabled 和 depth.enabled 不能同时为 false")

    color_cam = ColorCamera(cfg) if color_enabled else None
    depth_cam = DepthCamera(cfg) if depth_enabled else None

    try:
        if color_cam:
            color_cam.open()
        if depth_cam:
            depth_cam.open()

        warmup_frames = int(deep_get(cfg, ("capture", "warmup_frames"), 30) or 0)
        print(f"[warmup] 丢弃 {warmup_frames} 帧")
        last_color = None
        last_depth = None
        last_color_ts = None
        last_depth_ts = None
        for _ in range(warmup_frames):
            if color_cam:
                last_color, last_color_ts = color_cam.read()
            if depth_cam:
                last_depth, last_depth_ts = depth_cam.read()

        start_index = int(deep_get(cfg, ("output", "start_index"), 1))
        count = int(deep_get(cfg, ("output", "count"), 1))
        interval = float(deep_get(cfg, ("capture", "interval_seconds"), 10.0))
        immediate = bool(deep_get(cfg, ("capture", "capture_first_immediately"), True))
        vis_cfg = get_visual_cfg(cfg)
        show_preview = bool(vis_cfg["enabled"])
        exit_key = str(deep_get(cfg, ("capture", "exit_key"), "q"))
        manual_save_key = str(vis_cfg["manual_save_key"])
        pause_key = str(vis_cfg["pause_key"])
        paused = False

        saved = 0
        index = start_index
        next_capture = time.time() if immediate else time.time() + interval

        print("[run] 开始采集")
        print(f"[run] start_index={start_index}, count={count}, interval={interval}s")
        print("[run] 预览窗口按 q 退出；也可 Ctrl+C")

        while saved < count:
            if color_cam:
                c, cts = color_cam.read()
                if c is not None:
                    last_color, last_color_ts = c, cts
            if depth_cam:
                d, dts = depth_cam.read()
                if d is not None:
                    last_depth, last_depth_ts = d, dts

            now = time.time()
            should_save = (not paused) and (now >= next_capture)

            if show_preview:
                preview = make_visualization(
                    last_color,
                    last_depth,
                    cfg,
                    saved=saved,
                    count=count,
                    next_capture=next_capture,
                    current_index=index,
                    paused=paused,
                    mode_label="capture",
                )
                if preview is not None:
                    cv2.imshow(vis_cfg["window_name"], preview)
                    key = cv2.waitKey(1) & 0xFF
                    if key == ord(exit_key):
                        print("[run] 用户退出")
                        break
                    if key == ord(pause_key):
                        paused = not paused
                        if not paused:
                            next_capture = time.time() + interval
                        print(f"[run] paused={paused}")
                    if key == ord(manual_save_key):
                        should_save = True
            else:
                time.sleep(0.01)

            if should_save:
                pair = FramePair(
                    color=last_color,
                    depth=last_depth,
                    color_timestamp=last_color_ts,
                    depth_timestamp=last_depth_ts,
                )
                save_frame_pair(cfg, index, pair)
                saved += 1
                index += 1
                next_capture = time.time() + interval

        print(f"[done] 已保存 {saved} 组数据")

    finally:
        if color_cam:
            color_cam.release()
        if depth_cam:
            depth_cam.release()
        cv2.destroyAllWindows()



def preview_loop(cfg: Dict[str, Any]) -> None:
    """只预览不保存，用于调焦、调曝光、确认深度是否正常。"""
    color_enabled = bool(deep_get(cfg, ("color", "enabled"), True))
    depth_enabled = bool(deep_get(cfg, ("depth", "enabled"), True))
    color_cam = ColorCamera(cfg) if color_enabled else None
    depth_cam = DepthCamera(cfg) if depth_enabled else None
    vis_cfg = get_visual_cfg(cfg)
    exit_key = str(deep_get(cfg, ("capture", "exit_key"), "q"))

    try:
        if color_cam:
            color_cam.open()
        if depth_cam:
            depth_cam.open()
        print("[preview] 只预览不保存；按 q 退出")
        while True:
            color, _ = color_cam.read() if color_cam else (None, None)
            depth, _ = depth_cam.read() if depth_cam else (None, None)
            preview = make_visualization(color, depth, cfg, mode_label="preview")
            if preview is not None:
                cv2.imshow(vis_cfg["window_name"], preview)
            key = cv2.waitKey(1) & 0xFF
            if key == ord(exit_key):
                break
    finally:
        if color_cam:
            color_cam.release()
        if depth_cam:
            depth_cam.release()
        cv2.destroyAllWindows()

def check_camera_once(cfg: Dict[str, Any]) -> None:
    color_enabled = bool(deep_get(cfg, ("color", "enabled"), True))
    depth_enabled = bool(deep_get(cfg, ("depth", "enabled"), True))
    color_cam = ColorCamera(cfg) if color_enabled else None
    depth_cam = DepthCamera(cfg) if depth_enabled else None
    try:
        if color_cam:
            color_cam.open()
            color, ts = color_cam.read()
            if color is None:
                print("[check] RGB 打开了，但读取失败")
            else:
                print(f"[check] RGB OK: shape={color.shape}, timestamp={ts}")
        if depth_cam:
            depth_cam.open()
            depth, ts = depth_cam.read()
            if depth is None:
                print("[check] Depth 打开了，但读取失败")
            else:
                valid = np.count_nonzero(depth > 0) / depth.size
                print(f"[check] Depth OK: shape={depth.shape}, dtype={depth.dtype}, valid_ratio={valid:.3f}, timestamp={ts}")
    finally:
        if color_cam:
            color_cam.release()
        if depth_cam:
            depth_cam.release()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Astra Pro Plus RGB + Depth 数据集采集程序")
    parser.add_argument("--config", default="config.yaml", help="配置文件路径")
    parser.add_argument("--mode", choices=["capture", "check", "preview"], default="capture", help="capture=采集；check=只检查相机；preview=只预览不保存")
    parser.add_argument("--out", default=None, help="覆盖 output.dir")
    parser.add_argument("--start-index", type=int, default=None, help="覆盖 output.start_index")
    parser.add_argument("--count", type=int, default=None, help="覆盖 output.count")
    parser.add_argument("--interval", type=float, default=None, help="覆盖 capture.interval_seconds")
    parser.add_argument("--color-device", type=int, default=None, help="覆盖 color.device_index")
    parser.add_argument("--openni-redist", default=None, help="覆盖 depth.openni2_redist")
    parser.add_argument("--no-preview", action="store_true", help="关闭预览窗口")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    cfg = load_config(args.config)
    cfg = apply_cli_overrides(cfg, args)

    if args.mode == "check":
        check_camera_once(cfg)
    elif args.mode == "preview":
        preview_loop(cfg)
    else:
        capture_loop(cfg)


if __name__ == "__main__":
    main()
