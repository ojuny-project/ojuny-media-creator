import codecs
import errno
import fcntl
import os
import pty
import select
import signal
import struct
import subprocess
import termios


class BuildCancelled(RuntimeError):
    pass


class ProcessResult:
    def __init__(self, returncode, output):
        self.returncode = returncode
        self.output = output


class StreamRunner:
    def __init__(self, env=None, pty_size=None):
        self.env = env
        self.pty_size = pty_size

    def _terminal_size(self):
        value = self.pty_size
        if callable(value):
            value = value()
        if value and len(value) == 2:
            cols, rows = int(value[0]), int(value[1])
            if cols > 0 and rows > 0:
                return cols, rows
        try:
            cols = int(os.environ.get("COLUMNS", "100"))
            rows = int(os.environ.get("LINES", "30"))
        except ValueError:
            cols, rows = 100, 30
        return max(cols, 20), max(rows, 5)

    def _environment(self, extra=None):
        env = os.environ.copy()
        if self.env:
            env.update(self.env)
        if extra:
            env.update(extra)
        return env

    def run(self, argv, on_output=None, cwd=None, env=None, cancel_event=None, use_pty=True):
        if not use_pty:
            return self._run_pipes(argv, on_output, cwd, env, cancel_event)
        master, slave = pty.openpty()
        cols, rows = self._terminal_size()
        try:
            fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
            process = subprocess.Popen(
                [str(item) for item in argv],
                stdin=subprocess.DEVNULL,
                stdout=slave,
                stderr=slave,
                cwd=cwd,
                env=self._environment(env),
                start_new_session=True,
                close_fds=True,
            )
        finally:
            os.close(slave)
        chunks = []
        decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
        try:
            while True:
                if cancel_event is not None and cancel_event.is_set():
                    self._terminate(process)
                    raise BuildCancelled("build cancelled")
                ready, _, _ = select.select([master], [], [], 0.1)
                if ready:
                    try:
                        data = os.read(master, 65536)
                    except OSError as error:
                        if error.errno == errno.EIO:
                            data = b""
                        else:
                            raise
                    if data:
                        chunks.append(data)
                        text = decoder.decode(data)
                        if text and on_output:
                            on_output(text)
                if process.poll() is not None:
                    while True:
                        ready, _, _ = select.select([master], [], [], 0)
                        if not ready:
                            break
                        try:
                            data = os.read(master, 65536)
                        except OSError:
                            break
                        if not data:
                            break
                        chunks.append(data)
                        text = decoder.decode(data)
                        if text and on_output:
                            on_output(text)
                    tail = decoder.decode(b"", final=True)
                    if tail and on_output:
                        on_output(tail)
                    break
        finally:
            os.close(master)
        result = ProcessResult(process.returncode, b"".join(chunks).decode("utf-8", "replace"))
        if result.returncode != 0 and not (cancel_event and cancel_event.is_set()):
            raise subprocess.CalledProcessError(result.returncode, argv, output=result.output)
        if cancel_event and cancel_event.is_set():
            raise BuildCancelled("build cancelled")
        return result

    def _run_pipes(self, argv, on_output, cwd, env, cancel_event):
        process = subprocess.Popen(
            [str(item) for item in argv],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            cwd=cwd,
            env=self._environment(env),
            start_new_session=True,
            text=True,
        )
        chunks = []
        try:
            assert process.stdout is not None
            for line in process.stdout:
                if cancel_event is not None and cancel_event.is_set():
                    self._terminate(process)
                    raise BuildCancelled("build cancelled")
                chunks.append(line)
                if on_output:
                    on_output(line)
            process.wait()
        finally:
            if process.poll() is None:
                self._terminate(process)
        result = ProcessResult(process.returncode, "".join(chunks))
        if result.returncode != 0:
            raise subprocess.CalledProcessError(result.returncode, argv, output=result.output)
        return result

    def run_capture(self, argv, cwd=None, env=None):
        return subprocess.run(
            [str(item) for item in argv],
            cwd=cwd,
            env=self._environment(env),
            text=True,
            capture_output=True,
            check=True,
        ).stdout

    @staticmethod
    def _terminate(process):
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except OSError:
            try:
                process.terminate()
            except OSError:
                pass
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except OSError:
                pass
            process.wait()
