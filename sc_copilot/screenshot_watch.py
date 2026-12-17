"""Session-only discovery of new local screenshots, without capturing the screen."""
import os
from pathlib import Path
import stat
import threading


def signature(info):
    if (not stat.S_ISREG(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400
            or not 0 < info.st_size <= 32 * 1024**2):
        return None
    # Windows directory entries can report inode 0 while lstat returns a file ID.
    return info.st_mtime_ns, info.st_size, (0 if os.name == "nt" else info.st_ino)


class ScreenshotWatch:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.stop = threading.Event()
        self.lock = threading.Lock()
        self.error = False
        self.ready = False
        self.pending = None
        self.previous = None
        self.delivered = {}

    def start(self):
        threading.Thread(target=self.run, daemon=True, name='HUD folder').start()

    def run(self):
        try:
            while not self.stop.is_set():
                self.poll()
                self.stop.wait(1.5)
        except OSError:
            self.error = True

    def poll(self):
        current = {}
        with os.scandir(self.folder) as entries:
            for entry in entries:
                if self.stop.is_set():
                    return
                if not entry.name.lower().endswith(('.png', '.jpg', '.jpeg')):
                    continue
                try:
                    stamp = signature(entry.stat(follow_symlinks=False))
                except OSError:
                    continue
                if stamp:
                    current[entry.name] = stamp
        if self.previous is None:
            self.delivered = current.copy()
        else:
            stable = [(stamp, name) for name, stamp in current.items()
                      if self.previous.get(name) == stamp and self.delivered.get(name) != stamp]
            self.delivered = {name: stamp for name, stamp in self.delivered.items() if name in current}
            with self.lock:
                if self.pending and current.get(self.pending[1]) != self.pending[0]:
                    self.pending = None
                for stamp, name in stable:
                    self.delivered[name] = stamp
                    if self.pending is None or (stamp, name) > self.pending:
                        self.pending = stamp, name
        self.previous = current
        self.ready = True

    def take(self):
        with self.lock:
            item, self.pending = self.pending, None
        if item and not self.stop.is_set():
            stamp, name = item
            path = self.folder / name
            try:
                if signature(path.lstat()) == stamp:
                    return path
            except OSError:
                pass
        return None
