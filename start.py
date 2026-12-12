"""Create a local environment, migrate the database and start a loopback-only server."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser(description="Запуск Nutrio для локальной проверки.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    os.chdir(root)
    env = root / ".venv"
    python = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not python.is_file():
        base_python = sys.executable
        if sys.version_info < (3, 12):
            base_python = next((p for name in ("python3.14", "python3.13", "python3.12")
                                if (p := shutil.which(name))), None)
        if not base_python:
            sys.exit("Установите Python 3.12 или новее с python.org и запустите файл повторно.")
        subprocess.run([base_python, "-m", "venv", str(env)], check=True)
    subprocess.run([python, "-m", "pip", "install", "--disable-pip-version-check", "-r", "requirements.txt"], check=True)
    subprocess.run([python, "manage.py", "migrate", "--noinput"], check=True)
    print(f"Откройте http://{args.host}:{args.port}/ в браузере. Для остановки нажмите Ctrl+C.", flush=True)
    return subprocess.call([python, "manage.py", "runserver", f"{args.host}:{args.port}", "--noreload"])


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        pass
    except subprocess.CalledProcessError as error:
        sys.exit(error.returncode)
