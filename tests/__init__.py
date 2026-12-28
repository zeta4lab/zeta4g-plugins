"""Shared test utilities."""
from pathlib import Path
import shutil


def copy_tree(src, dst):
    """Copy a package tree into a disposable fixture without group/other write bits."""
    dest = Path(shutil.copytree(src, dst))
    dest.chmod((dest.stat().st_mode & 0o777) & ~0o022)
    for item in dest.rglob("*"):
        if not item.is_symlink():
            item.chmod((item.stat().st_mode & 0o777) & ~0o022)
    return dest
