import threading

class WALogger:
    def __init__(self, filename="wal.log"):
        self.filename = filename
        self.lock = threading.Lock()

    def log(self, entry):
        with self.lock:
            with open(self.filename, "a") as f:
                f.write(entry + "\n")

    def replay_on_crash(self):
        try:
            with open(self.filename) as f:
                for line in f:
                    print("Replaying:", line.strip())
        except FileNotFoundError:
            print("No WAL file found: starting fresh.")
