"""Build an arithmetic-only derivative of the four Phase-1 headers inside this output directory."""
from pathlib import Path
import sys
src,dest=map(Path,sys.argv[1:])
dest.mkdir(parents=True,exist_ok=True)
for name in ["model.hpp","cut.hpp","oracle.hpp","forest.hpp"]:
    source=(src/name).read_text()
    if name=="model.hpp":
        for old,new in [
            ("using C = __int128_t;", "using C = boost::multiprecision::number<boost::multiprecision::cpp_int_backend<>, boost::multiprecision::et_off>;"),
            ("const C INF = C(1) << 120;", "inline C INF = C(1) << 120;"),
            ('require(abs(v) < (Z(1) << 108) / (Z(n) + R + P + 1) / (Z(n) + R + P + 1),\n                "scaled costs exceed exact arithmetic envelope");','')]:
            if source.count(old)!=1:raise ValueError("Phase-1 arithmetic adapter requires source review")
            source=source.replace(old,new)
    (dest/name).write_text(source)
