"""Перевіряє, що готовий ZIP містить EXE, _internal та README.md."""
import sys, zipfile

def check(path):
    with zipfile.ZipFile(path) as z:
        assert z.testzip() is None, "архів пошкоджений"
        names = {n.replace("\\", "/") for n in z.namelist()}
    for f in ("GTATravelExplorer/GTATravelExplorer.exe", "GTATravelExplorer/README.md"):
        assert f in names, f"немає {f}"
    assert any(n.startswith("GTATravelExplorer/_internal/") and not n.endswith("/") for n in names), "немає _internal"

if __name__ == "__main__":
    try:
        check(sys.argv[1])
    except Exception as e:
        print("ZIP FAIL:", ascii(str(e)))
        sys.exit(1)
    print("ZIP OK")
