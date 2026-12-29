# Build with: uv run --group build pyinstaller --noconfirm packaging/kvmferry.spec
# PyInstaller cannot cross-build: run it on the OS that the result is for.
import os
import sys

sys.path.insert(0, SPECPATH)

from PyInstaller.utils.hooks import collect_data_files

from kvmferry import APP_NAME, __version__
from third_party import license_files

analysis = Analysis(
    ["launch.py"],
    # The OCR models and their configuration.
    datas=collect_data_files("rapidocr")
    + [(os.path.join(SPECPATH, "..", "LICENSE"), "licenses")]
    + license_files(),
    hiddenimports=["rapidocr.inference_engine.onnxruntime"],
    excludes=["tkinter"],
)
exe = EXE(
    PYZ(analysis.pure),
    analysis.scripts,
    exclude_binaries=True,
    name="kvmferry",
    console=False,
)
bundle = COLLECT(exe, analysis.binaries, analysis.datas, name="kvmferry")
if sys.platform == "darwin":
    app = BUNDLE(
        bundle,
        name=f"{APP_NAME}.app",
        # macOS ties the granted permissions to this identifier and to the signature.
        bundle_identifier="io.github.hayamiz.kvmferry",
        version=__version__,
        # The oldest version that the Qt and ONNX Runtime packages support.
        info_plist={"LSMinimumSystemVersion": "14.0"},
    )
