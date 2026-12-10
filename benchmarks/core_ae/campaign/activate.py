"""Activate fresh statistics on the isolated copy without editing the existing estimators."""
from pathlib import Path
import shutil
root=Path(__file__).resolve().parents[1]
p=root/'python/analyze_results.py'
source=p.read_text()
needle='if __name__=="__main__":\n    main()'
assert source.count(needle)==1
dest=root/'campaign/original/python/analyze_results.py'
if not dest.exists():shutil.copy2(p,dest)
p.write_text(source.replace(needle,'''if __name__=="__main__":
    if sys.argv[1:]==["--fresh"]:
        sys.path.insert(0,str(ROOT/"campaign"))
        from analyze_fresh import run
        run(sys.modules[__name__])
    else:
        main()'''))

