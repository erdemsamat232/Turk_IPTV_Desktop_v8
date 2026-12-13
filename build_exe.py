import os
import subprocess
import shutil

repo_dir = r"C:\Users\ERDEM EV\Turk_IPTV_Desktop_v8"
source_dir = os.path.join(repo_dir, "TurkIPTV_Desktop_Tasinabilir", "_internal")

os.chdir(source_dir)

cmd = [
    "pyinstaller",
    "--noconfirm",
    "--onedir",
    "--windowed",
    "--name=TurkIPTV_Desktop",
    "--add-data=index.html;.",
    "--add-data=icon.jpg;.",
    "--add-data=default_playlist.m3u;.",
    "--add-data=version.json;.",
    "--add-data=legacy_map.json;.",
    "--add-data=vendor;vendor",
    "--add-data=assets;assets",
    "turk_iptv_desktop.py"
]

print("Running PyInstaller compilation in:", source_dir)
res = subprocess.run(cmd, capture_output=True, text=True)
print("STDOUT:", res.stdout[-1000:])
print("STDERR:", res.stderr[-1000:])
print("Exit code:", res.returncode)
