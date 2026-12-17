"""Archive et restaure les partitions data_lake/ pour l'exécution incrémentale GitHub Actions (Release data-lake-v3)."""

from __future__ import annotations

import argparse
from pathlib import Path
import tarfile

ROOT = Path(__file__).resolve().parents[1]
HISTORY_DIRS = ("data_lake/20242025", "data_lake/20252026", "data_lake/history", "data_lake/benchmarks")


def _pack_paths(rel_paths: list[str], out_archive: Path) -> None:
    out_archive.parent.mkdir(parents=True, exist_ok=True)
    files_added = 0
    with tarfile.open(out_archive, "w:gz", compresslevel=6) as tf:
        for rel in rel_paths:
            src = ROOT / rel
            if not src.exists():
                print(f"[WARN] Absent ignoré : {rel}")
                continue
            for f in sorted(src.rglob("*")):
                if f.is_file():
                    tf.add(f, arcname=f.relative_to(ROOT).as_posix())
                    files_added += 1
    size_mb = out_archive.stat().st_size / 1e6
    print(f"[PACK OK] {out_archive} ({files_added} fichiers, {size_mb:.1f} Mo)")


def _unpack_archive(archive: Path) -> None:
    if not archive.exists():
        raise FileNotFoundError(f"Archive introuvable : {archive}")
    with tarfile.open(archive, "r:gz") as tf:
        for m in tf.getmembers():
            norm = Path(m.name)
            if norm.is_absolute() or ".." in norm.parts or not m.name.startswith("data_lake/"):
                raise ValueError(f"Chemin interdit dans l'archive : {m.name}")
        tf.extractall(path=ROOT, filter="data")
    print(f"[UNPACK OK] {archive} -> {ROOT / 'data_lake'}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Pack/unpack data_lake partitions for CI persistence")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_hist = sub.add_parser("pack-history", help="Empaquette 20242025, 20252026, history et benchmarks")
    p_hist.add_argument("--out", default="dist_lake/history_2024_2026.tar.gz")

    p_sea = sub.add_parser("pack-season", help="Empaquette la saison en cours (ex: 20262027)")
    p_sea.add_argument("--season", default="20262027")
    p_sea.add_argument("--out", default=None)

    p_un = sub.add_parser("unpack", help="Extrait une archive tar.gz dans data_lake/")
    p_un.add_argument("archive", help="Chemin de l'archive .tar.gz")

    args = parser.parse_args()
    if args.cmd == "pack-history":
        _pack_paths(list(HISTORY_DIRS), Path(args.out))
    elif args.cmd == "pack-season":
        out = Path(args.out or f"dist_lake/season_{args.season}.tar.gz")
        _pack_paths([f"data_lake/{args.season}"], out)
    elif args.cmd == "unpack":
        _unpack_archive(Path(args.archive))


if __name__ == "__main__":
    main()