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


def briefing(memories=(), project="alpha", **fields):
    """A project brief carries scope-limited statistics, distinct from an access listing."""
    return dict(memories=list(memories), sessions=[], artifacts=[],
                stats=dict(project=project, memories=0, active=0, sessions=0, active_by_type={})) | fields


def trace(number, project="alpha", shared=False, **params):
    return {"project": project, "from": {"artifact": f"pr:{number}"}, "relations": ["REFERENCES"],
            "depth": 1, "shared_only": shared, **params}


def paths(number, *records, project="alpha", scope="personal"):
    return dict(has_more=False, paths=[
        dict(nodes=[{"artifact": f"pr:{project}:{number}"},
                    dict(project=project, scope=scope, status="active") | record],
             relations=["REFERENCES"], directions=["in"]) for record in records])
