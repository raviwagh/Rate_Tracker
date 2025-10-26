# AgriTracker.spec - PyInstaller spec file for one-file exe
# run with: pyinstaller AgriTracker.spec

# Adjust the tcl_dir, tk_dir, dlls paths to match your Python installation

import os
from PyInstaller.utils.hooks import collect_all
block_cipher = None

project_root = os.path.abspath(os.path.dirname(__file__))

# find tcl/tk library dirs (edit these manually if needed)
tcl_lib_dir = r"C:\Program Files\Python39\tcl\tk8.6"   # <- UPDATE
tk_lib_dir = r"C:\Program Files\Python39\tcl\tcl8.6"   # <- UPDATE

# collect dynamic libs for packages such as pandas/numpy (optional, safer)
datas_pandas, binaries_pandas, hiddenimports_pandas = collect_all("pandas")
datas_numpy, binaries_numpy, hiddenimports_numpy = collect_all("numpy")
datas_tkcalendar, binaries_tkcalendar, hiddenimports_tkcalendar = collect_all("tkcalendar")

# Additional datas: sample excel, sample CSVs, icons etc.
datas = [
    (os.path.join(project_root, "rate_tracker", "sample_excel_template.xlsx"), "rate_tracker"),
    # include the tcl/tk library files (directory)
    (tcl_lib_dir, "tcl"),
    (tk_lib_dir, "tk"),
]

# combine collected datas and binaries from libraries
datas += datas_pandas + datas_numpy + datas_tkcalendar
binaries = binaries_pandas + binaries_numpy + binaries_tkcalendar

# If you have a database or sample CSV you want bundled for first run:
# datas.append((os.path.join(project_root, "agri_product_list.csv"), "."))

a = Analysis(
    ['run.py'],
    pathex=[project_root],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports_pandas + hiddenimports_numpy + hiddenimports_tkcalendar,
    hookspath=[],
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='AgriTracker',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    name='AgriTracker'
)