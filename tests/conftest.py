"""テスト共通のヘルパー。"""

from __future__ import annotations

from pathlib import Path

JET_HEADER = b"\x00\x01\x00\x00Standard Jet DB" + b"\x00" * 12
ACE_HEADER = b"\x00\x01\x00\x00Standard ACE DB" + b"\x00" * 12


def write_jet_mdb(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(JET_HEADER + b"\x00" * 64)
    return path


def write_ace_named_mdb(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(ACE_HEADER + b"\x00" * 64)
    return path
