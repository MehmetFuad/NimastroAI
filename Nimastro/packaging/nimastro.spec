# Nimastro — PyInstaller spec
# Kullanim: pyinstaller packaging\nimastro.spec --noconfirm
from pathlib import Path

# SPECPATH: spec dosyasinin bulundugu klasor (packaging/).
project = Path(SPECPATH).parent

analysis = Analysis(
    [str(project / "app.py")],
    pathex=[str(project)],
    binaries=[],
    datas=[
        (str(project / "assets"), "assets"),
        (str(project / "skills"), "skills"),
        (str(project / ".env.example"), "."),
        (str(project / "README.md"), "."),
    ],
    hiddenimports=[
        "PyQt5", "PyQt5.QtCore", "PyQt5.QtGui", "PyQt5.QtWidgets",
        "pygame", "sounddevice", "uiautomation", "win32com.client",
        "win32gui", "win32process", "win32api", "psutil",
        "google.genai", "edge_tts", "mss", "PIL",
    ],
    hookspath=[],
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "pandas", "scipy"],
    noarchive=False,
)
pyz = PYZ(analysis.pure)
exe = EXE(
    pyz, analysis.scripts, [],
    exclude_binaries=True,
    name="Nimastro",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon=str(project / "assets" / "nimastro.ico"),
)
coll = COLLECT(
    exe, analysis.binaries, analysis.datas,
    strip=False, upx=False, name="Nimastro",
)
