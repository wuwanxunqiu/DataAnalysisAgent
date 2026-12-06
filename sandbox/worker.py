import resource
import sys
import traceback


class BoundedStream:
    def __init__(self, stream, limit=65536):
        self.stream = stream
        self.remaining = limit

    def write(self, value):
        if self.remaining:
            self.stream.write(value[:self.remaining])
            self.remaining -= min(len(value), self.remaining)
            if not self.remaining:
                self.stream.write("\n[已达沙箱输出上限]\n")
        return len(value)

    def flush(self):
        self.stream.flush()


if __name__ == "__main__":
    resource.setrlimit(resource.RLIMIT_FSIZE, (32 * 1024 * 1024, 32 * 1024 * 1024))
    sys.stdout = BoundedStream(sys.stdout)
    sys.stderr = BoundedStream(sys.stderr)
    try:
        code = compile(sys.stdin.read(), "<analysis>", "exec")
        exec(code, {"__name__": "__main__"})
    except Exception as error:
        traceback.print_exception(error, limit=-6)
        sys.exit(1)
