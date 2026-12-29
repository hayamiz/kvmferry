"""Script that PyInstaller turns into the executable."""

import sys

from kvmferry.__main__ import main

sys.exit(main())
