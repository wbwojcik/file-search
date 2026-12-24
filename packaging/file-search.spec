# PyInstaller spec for macOS, Windows and Linux. Run from the project root:
#   uv run pyinstaller packaging/file-search.spec --noconfirm
# One-folder build. Two executables share the folder:
#   FileSearch      windowed GUI (no console window)
#   file-search-cli console exe, always the headless search (a windowed exe on Windows has no
#                   stdout, so `--cli` could not print anything there)
import sys
import tomllib
from pathlib import Path

root = Path(SPECPATH).parent  # noqa: F821  (SPECPATH is injected by PyInstaller)
version = tomllib.loads((root / "pyproject.toml").read_text())["project"]["version"]
icons = root / "file_search" / "assets" / "icons"
icon = {"win32": icons / "icon.ico", "darwin": icons / "icon.icns"}.get(sys.platform)
icon = str(icon) if icon else None

# Lazy imports in extractors.py/archives.py are not seen by the analysis.
hidden = [
    "openpyxl", "xlrd", "docx", "pptx", "pypdf", "py7zr", "py7zr.io",
    "bcj", "pyzstd", "pyppmd", "brotli", "inflate64", "zstandard", "multivolumefile", "pybcj",
    "Cryptodome", "texttable", "psutil",
]  # fmt: skip
from PyInstaller.utils.hooks import collect_data_files, collect_submodules  # noqa: E402

for pkg in ("py7zr", "docx", "pptx", "openpyxl"):
    hidden += collect_submodules(pkg)
hidden = sorted(set(hidden))
datas = [(str(root / "file_search" / "assets"), "file_search/assets")]
for pkg in ("docx", "pptx"):  # default templates
    datas += collect_data_files(pkg)

qt_exclude = [
    "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtWebEngineQuick",
    "PySide6.QtWebChannel", "PySide6.QtWebSockets", "PySide6.QtWebView",
    "PySide6.Qt3DCore", "PySide6.Qt3DRender", "PySide6.Qt3DInput", "PySide6.Qt3DLogic",
    "PySide6.Qt3DAnimation", "PySide6.Qt3DExtras",
    "PySide6.QtMultimedia", "PySide6.QtMultimediaWidgets",
    "PySide6.QtQuick", "PySide6.QtQuick3D", "PySide6.QtQuickWidgets", "PySide6.QtQuickControls2",
    "PySide6.QtQml", "PySide6.QtCharts", "PySide6.QtDataVisualization", "PySide6.QtPdf",
    "PySide6.QtPdfWidgets", "PySide6.QtNetwork", "PySide6.QtSql", "PySide6.QtTest",
    "PySide6.QtBluetooth", "PySide6.QtNfc", "PySide6.QtPositioning", "PySide6.QtSensors",
    "PySide6.QtSerialPort", "PySide6.QtRemoteObjects", "PySide6.QtDesigner",
    "PySide6.QtHelp", "PySide6.QtOpenGL", "PySide6.QtOpenGLWidgets", "PySide6.QtSvgWidgets",
    "PySide6.QtDBus", "PySide6.QtScxml", "PySide6.QtStateMachine", "PySide6.QtSpatialAudio",
    "PySide6.QtTextToSpeech", "PySide6.QtGraphs", "PySide6.QtHttpServer",
    "tkinter", "unittest", "pytest", "matplotlib", "numpy",
]  # fmt: skip

gui = Analysis(  # noqa: F821
    [str(root / "packaging" / "entry_gui.py")],
    pathex=[str(root)],
    datas=datas,
    hiddenimports=hidden,
    excludes=qt_exclude,
)
cli = Analysis(  # noqa: F821
    [str(root / "packaging" / "entry_cli.py")],
    pathex=[str(root)],
    datas=[],
    hiddenimports=hidden,
    excludes=qt_exclude + ["PySide6", "shiboken6", "file_search.gui"],
)
MERGE((gui, "FileSearch", "FileSearch"), (cli, "file-search-cli", "file-search-cli"))  # noqa: F821

gui_pyz = PYZ(gui.pure)  # noqa: F821
cli_pyz = PYZ(cli.pure)  # noqa: F821

gui_exe = EXE(  # noqa: F821
    gui_pyz,
    gui.scripts,
    [],
    exclude_binaries=True,
    name="FileSearch",
    console=False,
    icon=icon,
    upx=False,
)
cli_exe = EXE(  # noqa: F821
    cli_pyz,
    cli.scripts,
    [],
    exclude_binaries=True,
    name="file-search-cli",
    console=True,
    icon=icon,
    upx=False,
)
coll = COLLECT(  # noqa: F821
    gui_exe,
    gui.binaries,
    gui.datas,
    cli_exe,
    cli.binaries,
    cli.datas,
    upx=False,
    name="FileSearch",
)
if sys.platform == "darwin":
    app = BUNDLE(  # noqa: F821
        coll,
        name="File Search.app",
        icon=icon,
        bundle_identifier="local.filesearch.app",
        version=version,
        info_plist={
            "CFBundleName": "File Search",
            "CFBundleDisplayName": "File Search",
            "CFBundleShortVersionString": version,
            "CFBundleVersion": version,
            "NSHighResolutionCapable": True,
            # PyInstaller sets this to True on its own (the bundle also holds the console
            # file-search-cli). A background-only app gets no keyboard focus, Dock icon or menu
            # bar: the window shows but nothing can be typed into it.
            "LSBackgroundOnly": False,
        },
    )
