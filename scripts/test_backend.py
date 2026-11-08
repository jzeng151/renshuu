"""Run pytest with private temp/cache paths, including extra CLI arguments."""
import sys
import tempfile
from pathlib import Path

import pytest


def main():
    # A fresh directory avoids stale Linux caches and Windows ACLs attached to
    # pytest's shared per-user temp directory after a run in another account.
    with tempfile.TemporaryDirectory(prefix="renshuu-pytest-") as temporary:
        root = Path(temporary)
        return pytest.main([
            "-q", "--basetemp", str(root / "tests"),
            "-o", f"cache_dir={root / 'cache'}", *sys.argv[1:],
        ])


if __name__ == "__main__":
    raise SystemExit(main())
