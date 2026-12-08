"""Filesystem roots shared by every local domain module."""
import os
from pathlib import Path

# 业务数据一律落在工程外的数据目录，避免污染代码库；可用环境变量覆盖。
DATA_ROOT = Path(os.environ.get("WORK_OS_DATA_DIR", r"D:\Work-OS-V3-Data"))
