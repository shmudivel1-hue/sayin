# PyInstaller spec — Skazal.exe (onedir, без консоли). Собирать на Windows: python -m PyInstaller packaging/skazal.spec.
# Модели сюда НЕ входят: их кладёт установщик (installer.iss) в {app}\models — сборка остаётся лёгкой.
# personal/ (личный словарь), tests/, tools/, stand/ в сборку не попадают: берётся только пакет diktovka и data/.
import os
import re

from PyInstaller.utils.hooks import collect_dynamic_libs, collect_submodules
from PyInstaller.utils.win32.versioninfo import (FixedFileInfo, StringFileInfo, StringStruct, StringTable,
                                                  VarFileInfo, VarStruct, VSVersionInfo)

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
VERSION = re.search(r'VERSION = "([\d.]+)"', open(os.path.join(ROOT, "diktovka", "__init__.py"), encoding="utf-8").read()).group(1)
NUMBERS = tuple(int(x) for x in (VERSION.split(".") + ["0", "0", "0"])[:4])

version_info = VSVersionInfo(
    ffi=FixedFileInfo(filevers=NUMBERS, prodvers=NUMBERS, mask=0x3F, flags=0x0, OS=0x40004, fileType=0x1,
                      subtype=0x0, date=(0, 0)),
    kids=[
        StringFileInfo([StringTable("041904B0", [
            StringStruct("CompanyName", "Сказал"),
            StringStruct("FileDescription", "Сказал — голосовой ввод"),
            StringStruct("FileVersion", VERSION),
            StringStruct("InternalName", "Skazal"),
            StringStruct("LegalCopyright", "Сказал. Лицензии компонентов — THIRD_PARTY_NOTICES.md"),
            StringStruct("OriginalFilename", "Skazal.exe"),
            StringStruct("ProductName", "Сказал"),
            StringStruct("ProductVersion", VERSION),
        ])]),
        VarFileInfo([VarStruct("Translation", [0x0419, 1200])]),
    ],
)

datas = [
    (os.path.join(ROOT, "data", "base_dictionary.json"), "data"),
    (os.path.join(ROOT, "data", "selftest.wav"), "data"),
    (os.path.join(ROOT, "THIRD_PARTY_NOTICES.md"), "."),
]
for name in ("skazal.ico", "skazal_recording.ico", "skazal_busy.ico"):
    datas.append((os.path.join(ROOT, "data", "icon", name), os.path.join("data", "icon")))

# onnxruntime.dll и библиотеки sherpa-onnx — в _internal\sherpa_onnx\lib; ort_preload грузит их по полному пути
# раньше, чем Windows найдёт старый C:\Windows\System32\onnxruntime.dll.
binaries = collect_dynamic_libs("sherpa_onnx")

# Тексты лицензий всего, что едет в сборке → _internal\licenses (перечень — THIRD_PARTY_NOTICES.md).
import glob
import site
import sys

SITE = site.getsitepackages()[-1]
PY_HOME = os.path.dirname(sys.executable)
LICENSE_FILES = {
    "python-LICENSE.txt": os.path.join(PY_HOME, "LICENSE.txt"),
    "tcl-tk-license.terms": os.path.join(PY_HOME, "tcl", "tk8.6", "license.terms"),  # Tcl и Tk — одни условия
    "inno-setup-license.txt": os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "InnoSetup7", "license.txt"),
    "portaudio-binaries-README.md": os.path.join(SITE, "_sounddevice_data", "portaudio-binaries", "README.md"),
}
for pattern, prefix in (("sherpa_onnx-*.dist-info/licenses/*", "sherpa-onnx"), ("numpy-*.dist-info/licenses/LICENSE.txt", "numpy"),
                        ("sounddevice-*.dist-info/licenses/*", "sounddevice"), ("comtypes-*.dist-info/licenses/*", "comtypes"),
                        ("cffi-*.dist-info/licenses/*", "cffi"), ("pycparser-*.dist-info/licenses/*", "pycparser"),
                        ("pyinstaller-*.dist-info/licenses/COPYING.txt", "pyinstaller"),
                        ("pywin32-*.dist-info/licenses/win32/License.txt", "pywin32-win32"),
                        ("pywin32-*.dist-info/licenses/com/License.txt", "pywin32-com")):
    for path in glob.glob(os.path.join(SITE, pattern)):
        LICENSE_FILES[f"{prefix}-{os.path.basename(path)}"] = path
LICENSE_STAGE = os.path.join(workpath, "license_stage")   # внутри рабочей папки сборки, не рядом с репо
os.makedirs(LICENSE_STAGE, exist_ok=True)
import shutil
for name, path in LICENSE_FILES.items():
    if os.path.isfile(path):
        shutil.copyfile(path, os.path.join(LICENSE_STAGE, name))
        datas.append((os.path.join(LICENSE_STAGE, name), "licenses"))
    else:
        print(f"LICENSE_MISSING={name} PATH={path}")

hiddenimports = collect_submodules("comtypes.gen") + ["comtypes.client", "comtypes.stream"]

a = Analysis(
    [os.path.join(ROOT, "diktovka", "__main__.py")],
    pathex=[ROOT],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["pytest", "matplotlib", "PIL", "IPython", "scipy", "pandas", "unittest", "pydoc_data"],
    noarchive=False,
)
# PortAudio: только libportaudio64bit.dll. ASIO-сборка (SDK Steinberg, не наша лицензия), 32-бит, ARM и macOS — не нужны.
def _wanted(entry):
    name = os.path.basename(entry[0]).lower()
    return not ("portaudio" in name and ("asio" in name or "32bit" in name or "arm64" in name or name.endswith(".dylib")))


a.binaries = [b for b in a.binaries if _wanted(b)]
a.datas = [d for d in a.datas if _wanted(d)]
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="Skazal",
    icon=os.path.join(ROOT, "data", "icon", "skazal.ico"),
    version=version_info,
    console=False,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="Skazal")
