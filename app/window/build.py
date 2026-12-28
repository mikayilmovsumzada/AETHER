"""Builds AETHER.exe with the C# compiler that is part of Windows:  python app/window/build.py

It needs three files of Microsoft's WebView2 SDK in app/window/lib (they are not kept in Git):
Microsoft.Web.WebView2.Core.dll, Microsoft.Web.WebView2.WinForms.dll and the 64-bit WebView2Loader.dll,
all from the NuGet package Microsoft.Web.WebView2 (lib/net4* and runtimes/win-x64/native).
"""
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOME = HERE.parent.parent
LIB = HERE / "lib"
NEEDED = ["Microsoft.Web.WebView2.Core.dll", "Microsoft.Web.WebView2.WinForms.dll", "WebView2Loader.dll"]


def main():
    missing = [name for name in NEEDED if not (LIB / name).is_file()]
    if missing:
        sys.exit(f"{LIB} qovluğunda çatışmır: {', '.join(missing)}")
    compiler = Path(os.environ["SystemRoot"], "Microsoft.NET", "Framework64", "v4.0.30319", "csc.exe")
    new = HERE / "AETHER.new.exe"  # a running AETHER.exe cannot be written over, so the old one stays until this one is ready
    done = subprocess.run([str(compiler), "/nologo", "/utf8output", "/codepage:65001", "/target:winexe", "/platform:x64", "/optimize+", "/warn:4", f"/out:{new}",
                           f"/win32icon:{HERE / 'AETHER.ico'}", f"/win32manifest:{HERE / 'AETHER.manifest'}",
                           *(f"/r:{LIB / name}" for name in NEEDED[:2]), str(HERE / "AETHER.cs")], capture_output=True, encoding="utf-8", errors="replace")
    print(done.stdout.strip())
    if done.returncode:
        sys.exit(done.returncode)
    try:
        os.replace(new, HOME / "AETHER.exe")
    except PermissionError:
        new.unlink()
        sys.exit("AETHER.exe açıqdır. Onu bağlayıb yenidən qurun.")
    print(HOME / "AETHER.exe")


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")
    main()
