"""Remove only unused files inside inactive LinkFlow task directories."""
import re
import stat
import time
from pathlib import Path

from . import config, store


def cleanup_downloads(*, delete=False, running_ids=(), include_videos=False):
    root = config.DOWNLOADS.resolve()
    result = {"files": 0, "bytes": 0, "folders": 0, "errors": 0}
    if include_videos:
        result['videos'] = 0
    with store.connection() as db:
        # Prevent retries/state changes during deletion; the caller also holds
        # the scheduler lock so no worker starts in a directory being cleaned.
        if delete:
            db.execute('BEGIN IMMEDIATE')
        jobs = list(db.execute('SELECT id,state,file_path FROM jobs'))
        protected = {Path(j['file_path']).resolve() for j in jobs if j['file_path']}

        def safe(path):
            attributes = getattr(path.lstat(), 'st_file_attributes', 0)
            return (not path.is_symlink() and not attributes & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0x400)
                    and path.resolve().is_relative_to(root) and path.resolve() != root)

        counted_videos = set()
        if include_videos:
            selected = [j for j in jobs if j['state'] == 'completed' and j['id'] not in running_ids and j['file_path']]
            other_paths = {Path(j['file_path']).resolve() for j in jobs
                           if j['file_path'] and (j['state'] != 'completed' or j['id'] in running_ids)}
            for job in selected:
                path = Path(job['file_path']).absolute()
                try:
                    resolved = path.resolve()
                    if resolved in other_paths or not resolved.is_relative_to(root) or resolved == root:
                        continue
                    if any(not safe(parent) for parent in path.parents if parent != root and parent.is_relative_to(root)):
                        continue
                    if resolved not in counted_videos and path.exists():
                        if not safe(path) or not path.is_file():
                            continue
                        length = path.stat().st_size
                        if delete:
                            path.unlink()
                        result['files'] += 1
                        result['bytes'] += length
                        result['videos'] += 1
                        counted_videos.add(resolved)
                    if delete:
                        db.execute("UPDATE jobs SET file_path='',file_size=0,message=?,updated=? WHERE id=?",
                                   ('Đã xóa file trên máy để giải phóng dung lượng', time.time(), job['id']))
                except OSError:
                    result['errors'] += 1

        def visit(directory):
            if not safe(directory):
                return False
            removable = True
            try:
                children = list(directory.iterdir())
            except OSError:
                result['errors'] += 1
                return False
            for path in children:
                try:
                    if not safe(path):
                        removable = False
                    elif path.is_dir():
                        removable = visit(path) and removable
                    elif path.resolve() in counted_videos:
                        continue
                    elif path.is_file() and path.resolve() not in protected:
                        length = path.stat().st_size
                        if delete:
                            path.unlink()
                        result['files'] += 1
                        result['bytes'] += length
                    else:
                        removable = False
                except OSError:
                    result['errors'] += 1
                    removable = False
            if removable:
                try:
                    if delete:
                        directory.rmdir()
                    result['folders'] += 1
                except OSError:
                    result['errors'] += 1
                    return False
            return removable

        for job in jobs:
            if job['id'] in running_ids:
                continue
            if job['state'] not in {'completed', 'failed', 'canceled'}:
                continue
            if not re.fullmatch(r'[0-9a-f]{32}', job['id']):
                continue
            directory = root / job['id']
            if directory.is_dir():
                visit(directory)
    return result
