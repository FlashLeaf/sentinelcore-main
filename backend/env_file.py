"""Location of the one .env file the app reads and key tools write, and the safe
way to change it.

Fixed to the repository root (not the current directory) so the server, key
rotation and generate_key.py always agree. Override with SENTINELCORE_ENV_FILE.
"""
import contextlib
import os

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV_FILE = os.getenv("SENTINELCORE_ENV_FILE", os.path.join(REPO_ROOT, ".env"))


def update_env_file(path: str, changes: dict[str, str | None]) -> None:
    """Set each variable in `changes` in the .env file at `path`, or remove it
    when its value is None, keeping every other line.

    The new contents go to a temporary file that is flushed to disk and then
    renamed over the old file, and the rename is flushed too. So the file is
    never half-written, and once this returns the change survives a crash or a
    power cut.
    """
    replaced = tuple(f"{name}=" for name in changes)
    with open(path) as f:
        lines = [line for line in f if not line.startswith(replaced)]
    if lines and not lines[-1].endswith("\n"):
        lines[-1] += "\n"
    lines += [f"{name}={value}\n" for name, value in changes.items() if value is not None]

    tmp_path = path + ".tmp"
    try:
        with open(tmp_path, "w") as f:
            f.writelines(lines)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.remove(tmp_path)
        raise
    _flush_directory(os.path.dirname(os.path.abspath(path)))


def _flush_directory(path: str) -> None:
    """Make a rename inside `path` durable. Windows cannot open a directory to
    flush it, so there this is skipped."""
    if os.name == "nt":
        return
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
