#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
根据 Orbbec OpenNI_2.3.0.86 Windows 压缩包自动配置本项目的 OpenNI2 路径。

用法：
  python setup_openni_windows.py
或：
  python setup_openni_windows.py --zip D:/Downloads/OpenNI_2.3.0.86_202210111950_4c8f5aa4_beta6_windows.zip

脚本会：
1. 从 OpenNI zip 中仅解压 Win64-Release 到 third_party/OpenNI2/
2. 寻找 Win64-Release/sdk/libs
3. 把该路径写入 config.yaml 的 depth.openni2_redist
"""
from __future__ import annotations

import argparse
import sys
import zipfile
from pathlib import Path

import yaml

PROJECT_DIR = Path(__file__).resolve().parent
DEFAULT_ZIP_NAME = "OpenNI_2.3.0.86_202210111950_4c8f5aa4_beta6_windows.zip"


def looks_like_redist(path: Path) -> bool:
    return (
        path.exists()
        and (path / "OpenNI2.dll").exists()
        and (path / "OpenNI2" / "Drivers" / "orbbec.dll").exists()
    )


def find_zip(user_zip: str | None) -> Path:
    if user_zip:
        p = Path(user_zip)
        if not p.exists():
            raise FileNotFoundError(f"指定的 zip 不存在：{p}")
        return p

    candidates = [
        PROJECT_DIR / "installers" / DEFAULT_ZIP_NAME,
        PROJECT_DIR / DEFAULT_ZIP_NAME,
        PROJECT_DIR.parent / DEFAULT_ZIP_NAME,
        Path.cwd() / DEFAULT_ZIP_NAME,
    ]
    for p in candidates:
        if p.exists():
            return p

    zips = list((PROJECT_DIR / "installers").glob("OpenNI*.zip"))
    zips += list(PROJECT_DIR.glob("OpenNI*.zip")) + list(PROJECT_DIR.parent.glob("OpenNI*.zip"))
    if zips:
        return zips[0]

    raise FileNotFoundError(
        "没有找到 OpenNI zip。请把 OpenNI_2.3.0.86_..._windows.zip 放到 installers 目录，"
        "或者使用 --zip 指定路径。"
    )


def find_redist(root: Path) -> Path:
    candidates = list(root.glob("**/Win64-Release/sdk/libs"))
    candidates += list(root.glob("**/Win32-Release/sdk/libs"))
    candidates += list(root.glob("**/samples/bin"))
    for c in candidates:
        if looks_like_redist(c):
            return c
    raise RuntimeError("解压后没有找到可用的 OpenNI2 运行库目录。应包含 OpenNI2.dll 和 OpenNI2/Drivers/orbbec.dll。")


def update_config(redist: Path, config_path: Path) -> None:
    if config_path.exists():
        cfg = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    else:
        cfg = {}
    cfg.setdefault("depth", {})
    cfg["depth"]["openni2_redist"] = str(redist).replace("\\", "/")
    config_path.write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--zip", dest="zip_path", default=None, help="OpenNI Windows zip 路径")
    ap.add_argument("--config", default=str(PROJECT_DIR / "config.yaml"), help="要写入的 config.yaml 路径")
    args = ap.parse_args()

    zip_path = find_zip(args.zip_path)
    target_root = PROJECT_DIR / "third_party" / "OpenNI2"
    target_root.mkdir(parents=True, exist_ok=True)

    print(f"[setup] 使用 OpenNI zip: {zip_path}")
    print(f"[setup] 仅解压 Win64-Release 到: {target_root}")
    with zipfile.ZipFile(zip_path, "r") as zf:
        members = [
            name for name in zf.namelist()
            if "/Win64-Release/" in name.replace("\\", "/")
        ]
        if not members:
            raise RuntimeError("OpenNI zip 中没有找到 Win64-Release 目录。")
        zf.extractall(target_root, members=members)

    redist = find_redist(target_root)
    print(f"[setup] 找到 OpenNI2 libs: {redist}")

    config_path = Path(args.config)
    update_config(redist, config_path)
    print(f"[setup] 已写入配置: {config_path}")
    print("[setup] 接下来可以运行：python capture_dataset.py --mode check --config config.yaml")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as e:
        print(f"[setup] 失败：{e}", file=sys.stderr)
        raise SystemExit(1)
