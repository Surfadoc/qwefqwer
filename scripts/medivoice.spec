# PyInstaller spec for MediVoice (Windows 11 build).
#
# Build with:
#     pip install -r requirements.txt pyinstaller
#     pyinstaller scripts/medivoice.spec --clean --noconfirm
#
# Output: dist/MediVoice/MediVoice.exe  (and a single-folder distribution)

# -*- mode: python ; coding: utf-8 -*-
import os

block_cipher = None

# Resources to ship inside the bundle.
datas = [
    ("medivoice/resources/medical_terms.txt", "medivoice/resources"),
    ("medivoice/resources/icon.ico", "medivoice/resources"),
]

# faster-whisper pulls these in lazily at runtime.
hiddenimports = [
    "ctranslate2",
    "tokenizers",
    "huggingface_hub",
    "onnxruntime",
    "av",
]

a = Analysis(
    ["..\\run_medivoice.py"],
    pathex=["."],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib"],
    cipher=block_cipher,
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="MediVoice",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon="..\\medivoice\\resources\\icon.ico",
)
coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="MediVoice",
)
