"""OS-owned process locks: released even if a worker dies, no stale PID lease."""
from contextlib import contextmanager
from hashlib import sha256
import os


class AlreadyRunning(RuntimeError):
    pass


def is_running(kind, identifier):
    try:
        with exclusive_run(kind, identifier):
            return False
    except AlreadyRunning:
        return True


@contextmanager
def exclusive_run(kind, identifier):
    from core import DB
    directory = DB.parent / '.runtime'
    directory.mkdir(exist_ok=True)
    path = directory / (kind + '-' + sha256(str(identifier).encode()).hexdigest() + '.lock')
    with path.open('a+b') as handle:
        handle.seek(0, 2)
        if handle.tell() == 0:
            handle.write(b'0')
            handle.flush()
        handle.seek(0)
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise AlreadyRunning(f'{kind} {identifier}: ya existe un proceso activo') from exc
        try:
            yield
        finally:
            handle.seek(0)
            if os.name == 'nt':
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle, fcntl.LOCK_UN)


@contextmanager
def job_context(job_id):
    keys = ('QWR_ACTIVE_JOB_ID', 'QWR_CURRENT_ATTEMPT', 'QWR_BACKTEST_STAGE', 'QWR_JOB_DEADLINE')
    previous = {key: os.environ.get(key) for key in keys}
    os.environ['QWR_ACTIVE_JOB_ID'] = str(job_id)
    os.environ.pop('QWR_CURRENT_ATTEMPT', None)
    os.environ.pop('QWR_BACKTEST_STAGE', None)
    try:
        yield
    finally:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
