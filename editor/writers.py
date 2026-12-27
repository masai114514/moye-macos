from pathlib import Path
import numpy as np

def available():
    return ["sdt","1241","1250","1252"]

def dataset(writer):
    if writer == "sdt":
        writer = "1241"
    if writer not in ("1241", "1250", "1252"):
        raise ValueError("请选择内置笔迹")
    return np.load(Path(__file__).with_name(writer+".npz"),allow_pickle=False)
