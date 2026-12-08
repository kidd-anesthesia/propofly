"""Size of Brian's on-disk Cython cache (reported before/after runs; read-only)."""
from pathlib import Path

CACHE_DIR = Path.home() / "Library" / "Caches" / "cython" / "brian_extensions"


def cache_stats(path=CACHE_DIR):
    path = Path(path)
    if not path.exists():
        return {"path": "~/Library/Caches/cython/brian_extensions", "n_files": 0, "n_so": 0, "mb": 0.0}
    files = [p for p in path.rglob("*") if p.is_file()]
    return {"path": "~/Library/Caches/cython/brian_extensions", "n_files": len(files),
            "n_so": sum(p.suffix == ".so" for p in files),
            "mb": round(sum(p.stat().st_size for p in files) / 2**20, 1)}
