import datetime,hashlib,json,os,platform,subprocess
from pathlib import Path
import numpy,pulp
root=Path(__file__).resolve().parent
h=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
cbc=Path(pulp.PULP_CBC_CMD().path)
def cmd(args):return subprocess.check_output(args,text=True).strip()
raw=dict(host=platform.node(),kernel=platform.release(),python=platform.python_version(),numpy=numpy.__version__,pulp=pulp.__version__,
         cpp_version=cmd(["g++","--version"]).splitlines()[0],cbc_path=str(cbc),cbc_sha256=h(cbc),cbc_version=cmd([str(cbc),"-version","-quit"]).splitlines()[:4],
         gxx_flags=["-O3","-std=c++20","-lboost_json"],binary_sha256=h(root/"robust_rf"),wide_binary_sha256=h(root/"robust_rf_wide"),
         cpp_source_sha256={p.name:h(p) for p in list(root.glob("*.hpp"))+list(root.glob("*.cpp"))},
         frozen_headers_sha256={p.name:h(p) for p in (root.parent.parent/"cpp").glob("*.hpp")},
         boost_json=cmd(["dpkg-query","-W","-f=${Version}","libboost-json1.83.0"]),
         solver_affinities=[44,45,46,47],threads=dict(OMP_NUM_THREADS=1,OPENBLAS_NUM_THREADS=1,MKL_NUM_THREADS=1,cbc_threads=0),nice=15,
         limits_gib_per_solver=4,host_load_preflight=[76.97,73.60,53.62],idle_percent_preflight_1s={"44":31.68,"45":25.25,"46":28.71,"47":31.31},
         preflight_local_time="2026-12-01 19:40:03 +08:00",smt_siblings={i:Path(f"/sys/devices/system/cpu/cpu{i}/topology/thread_siblings_list").read_text().strip() for i in [44,45,46,47]})
(root/"environment.json").write_text(json.dumps(raw,indent=2)+"\n")
