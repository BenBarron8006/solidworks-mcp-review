"""
Offline test setup: no SolidWorks, no Windows.

pywin32 (win32com, pythoncom, win32api) and winreg only exist on Windows. When they are missing,
stand-ins are put in sys.modules before the package is imported, so the pure-Python code can be
tested on Linux CI. Nothing here talks to SolidWorks.
"""

import os
import sys
from pathlib import Path
from unittest import mock

# Keep test runs out of the user's audit log (tests/offline/test_audit.py writes to tmp dirs).
os.environ.setdefault("SOLIDWORKS_MCP_AUDIT", "0")

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

for _name in ("pythoncom", "pywintypes", "win32api", "win32con", "win32gui", "winreg",
              "win32com", "win32com.client"):
    try:
        __import__(_name)
    except ImportError:
        sys.modules[_name] = mock.MagicMock(name=_name)
if isinstance(sys.modules.get("win32com"), mock.MagicMock):
    sys.modules["win32com"].client = sys.modules["win32com.client"]
