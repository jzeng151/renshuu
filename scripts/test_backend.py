import subprocess
import sys
import tempfile
from pathlib import Path


def main():
    with tempfile.TemporaryDirectory(prefix="renshuu-pytest-") as temporary:
        root = Path(temporary)
        return subprocess.call([
            sys.executable, "-m", "pytest",
            "-q", "--basetemp", str(root / "tests"),
            "-o", f"cache_dir={root / 'cache'}", *sys.argv[1:],
        ])


if __name__ == "__main__":
    raise SystemExit(main())
