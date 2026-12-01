"""
VafaSoft Image Optimizer Pro - Root Launcher
"""

import sys
from pathlib import Path

# Add VafaSoft_Image_Optimizer directory to sys.path
optimizer_dir = Path(__file__).resolve().parent / "VafaSoft_Image_Optimizer"
if str(optimizer_dir) not in sys.path:
    sys.path.insert(0, str(optimizer_dir))

from main import main

if __name__ == "__main__":
    main()
