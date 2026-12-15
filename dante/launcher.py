import os
import signal
import subprocess
import time
import psutil

class Launcher:
    """
    Launcher class to manage process lifecycle and port cleanup.
    Клас Launcher для керування життєвим циклом процесу та очищення порту.
    """
    def __init__(self, port, cmd):
        self.port = port
        self.cmd = cmd
        self.process = None

    def _kill_port(self):
        # Find and terminate processes using the specified port
        # Знайти та завершити процеси, що використовують вказаний порт
        for proc in psutil.process_iter(['pid']):
            try:
                # Access connections separately to avoid invalid attr name error
                # Отримуємо з'єднання окремо, щоб уникнути помилки invalid attr name
                for conn in proc.connections(kind='inet'):
                    if conn.laddr.port == self.port:
                        proc.terminate()
                        proc.wait(timeout=2)
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue

    def start(self):
        # Kill existing process on port before starting
        # Завершити існуючий процес на порту перед запуском
        self._kill_port()
        self.process = subprocess.Popen(self.cmd)
        return self.process.pid

    def stop(self):
        # Terminate the managed process
        # Завершити керований процес
        if self.process and self.process.poll() is None:
            self.process.terminate()
            self.process.wait()

    def restart(self):
        # Restart the process and ensure port is clean
        # Перезапустити процес та забезпечити очищення порту
        self.stop()
        return self.start()
