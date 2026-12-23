"""Runtime dependencies shared by the original V3 training and inference scripts."""
import json
import os
from pathlib import Path
import sys
import time

os.chdir(Path(__file__).resolve().parent)
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"

import laya
import numpy as np
import torch


def norm(text):
    return text if text.startswith(("用户：", "上下文：")) else "用户： " + text
