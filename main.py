#!/usr/bin/env python3
"""Sandbox entrypoint: copy PREDICTED.json to /output (offline, deterministic)."""
import os
import shutil

SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "PREDICTED.json")
DST_DIR = "/output" if os.path.isdir("/output") else os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "output")
os.makedirs(DST_DIR, exist_ok=True)
shutil.copyfile(SRC, os.path.join(DST_DIR, "PREDICTED.json"))
print("PREDICTED.json copied")
