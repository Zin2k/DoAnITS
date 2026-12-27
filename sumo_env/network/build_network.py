import os, shutil, subprocess, sys
from pathlib import Path

here = Path(__file__).resolve().parent
exe = shutil.which("netconvert") or shutil.which(
    "netconvert", path=os.path.join(os.environ.get("SUMO_HOME", ""), "bin"))
if not exe:
    sys.exit("Không tìm thấy netconvert. Kiểm tra SUMO và SUMO_HOME.")
subprocess.run([exe, "-n", "intersection.nod.xml", "-e", "intersection.edg.xml",
                "-x", "intersection.con.xml", "-i", "intersection.tll.xml",
                "--no-turnarounds", "true", "-o", "intersection.net.xml"],
               cwd=here, check=True)
print("Đã tạo", here / "intersection.net.xml")
