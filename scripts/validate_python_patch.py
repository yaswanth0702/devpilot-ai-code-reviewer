"""Run explicit local tests in a restricted, disposable container.

Only two user-selected Python files are copied into the sandbox. This script
does not read provider keys, mount the Docker socket, or run inside the API.
Requires a trusted pre-pulled python:3.12-slim image and Docker. Not a
security boundary for arbitrary hostile code in multi-tenant production.
"""
import argparse
import pathlib
import shutil
import subprocess
import tempfile
import uuid


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=pathlib.Path)
    parser.add_argument("test", type=pathlib.Path)
    args = parser.parse_args()
    files = [args.source, args.test]
    for path in files:
        if path.is_symlink() or not path.is_file() or path.suffix != ".py" or path.stat().st_size > 200_000:
            parser.error("select regular Python files smaller than 200 KB")
    if args.source.name == args.test.name or not args.test.name.startswith("test"):
        parser.error("use distinct filenames and a test*.py unittest file")
    name = "devpilot-test-" + uuid.uuid4().hex
    with tempfile.TemporaryDirectory() as folder:
        root = pathlib.Path(folder)
        root.chmod(0o755)
        for path in files:
            target = root/path.name
            shutil.copyfile(path,target)
            target.chmod(0o644)
        command = ["docker","run","--rm","--name",name,"--pull","never","--network","none",
                   "--read-only","--cap-drop","ALL","--security-opt","no-new-privileges",
                   "--pids-limit","64","--memory","256m","--cpus","1","--user","65534:65534",
                   "--tmpfs","/tmp:rw,noexec,nosuid,size=64m",
                   "--mount",f"type=bind,source={folder},target=/src,readonly",
                   "python:3.12-slim","python","-I","-B","-m","unittest","discover","-s","/src","-p",args.test.name]
        try:
            return subprocess.run(command, timeout=30).returncode
        except subprocess.TimeoutExpired:
            subprocess.run(["docker","rm","-f",name],capture_output=True,timeout=10)
            print("Validation timed out.")
            return 124


if __name__ == "__main__":
    raise SystemExit(main())
