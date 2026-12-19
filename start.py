"""Откройте проект в PyCharm, затем Run 'start' (macOS/Linux).
Без параметров — локальный production-тест; --dev — сервер разработки.
"""
import os
from pathlib import Path
import secrets
import json
import subprocess
import sys
import threading
import time
import urllib.request
import venv
import webbrowser

ROOT = Path(__file__).resolve().parent
HOST = "http://127.0.0.1:8000"

def main():
    if not (3, 11) <= sys.version_info[:2] <= (3, 14):
        raise SystemExit("Нужен Python 3.11–3.14; рекомендуем 3.12.")
    if os.name == "nt" and "--dev" not in sys.argv:
        raise SystemExit("Gunicorn требует macOS/Linux; в Windows используй --dev либо WSL.")
    os.chdir(ROOT)
    env_path = ROOT / ".venv"
    py = env_path / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not py.exists():
        print("Создаём виртуальное окружение…", flush=True)
        venv.EnvBuilder(with_pip=True).create(env_path)
    secret_file = ROOT / ".local_secret"
    if not secret_file.exists():
        secret_file.write_text(secrets.token_urlsafe(64), encoding="utf-8")
        secret_file.chmod(0o600)
    credentials_file = ROOT / ".local_credentials"
    if not credentials_file.exists():
        credentials_file.write_text(json.dumps({
            "student": secrets.token_urlsafe(18),
            "reviewer": secrets.token_urlsafe(18),
        }), encoding="utf-8")
        credentials_file.chmod(0o600)
    credentials = json.loads(credentials_file.read_text(encoding="utf-8"))
    env = os.environ.copy()
    # Local launcher never migrates an externally configured database.
    for key in ("DATABASE_URL", "RENDER", "RENDER_EXTERNAL_HOSTNAME",
                "RENDER_EXTERNAL_URL", "DJANGO_SECRET_KEY"):
        env.pop(key, None)
    env.update(
        DJANGO_SECRET_KEY=secret_file.read_text(encoding="utf-8").strip(),
        DJANGO_DEBUG="True" if "--dev" in sys.argv else "False",
        DJANGO_ALLOWED_HOSTS="localhost,127.0.0.1",
        DJANGO_CSRF_TRUSTED_ORIGINS=HOST,
        PZ8_STUDENT_PASSWORD=credentials["student"],
        PZ8_REVIEWER_PASSWORD=credentials["reviewer"],
    )
    def run(*args):
        subprocess.check_call([str(py), *args], env=env, cwd=ROOT)
    # pip is idempotent; on first launch an internet connection is required.
    run("-m", "pip", "install", "-r", "requirements.txt")
    run("manage.py", "check")
    run("manage.py", "migrate", "--noinput")
    run("manage.py", "seed_demo")
    run("manage.py", "collectstatic", "--noinput")
    def open_when_ready():
        for _ in range(100):
            try:
                with urllib.request.urlopen(HOST + "/healthz/", timeout=1):
                    webbrowser.open(HOST)
                    return
            except Exception:
                time.sleep(0.4)
    print(f"Открываем {HOST} | локальный логин: student / {credentials['student']}", flush=True)
    threading.Thread(target=open_when_ready, daemon=True).start()
    try:
        if "--dev" in sys.argv:
            run("manage.py", "runserver", "127.0.0.1:8000", "--noreload")
        else:
            run("-m", "gunicorn", "config.wsgi:application", "--bind", "127.0.0.1:8000",
                "--workers", "1", "--no-control-socket", "--access-logfile", "-", "--error-logfile", "-")
    except KeyboardInterrupt:
        pass

if __name__ == "__main__":
    main()
