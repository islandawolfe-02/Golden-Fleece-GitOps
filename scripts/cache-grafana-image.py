"""Cache only the completed Grafana image and build inventories; scans and runtimes stay fresh."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request

CACHE = Path(".git/local-docs/grafana-ci-cache")
EVIDENCE = Path(".git/local-docs/grafana-evidence")
INVENTORIES = ("core-build-info.txt", "plugin-build-info.txt", "binary-hashes.txt")
FILES = ("grafana.tar.gz", "image-id.txt") + INVENTORIES
ENTRY_LIMIT = 1024 ** 3
BUDGET = 8 * 1024 ** 3  # Leave headroom below the default 10 GiB repository allowance.


def sha(path):
    value = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            value.update(chunk)
    return value.hexdigest()


def within_budget(size, usage):
    return type(size) is int and type(usage) is int and 0 < size <= ENTRY_LIMIT and 0 <= usage and usage + size <= BUDGET


def verify(directory):
    expected = json.loads((directory / "checksums.json").read_text())
    if set(expected) != set(FILES) or (directory / "grafana.tar.gz").stat().st_size > ENTRY_LIMIT:
        raise RuntimeError("Unexpected cache inventory or oversized archive")
    for name, value in expected.items():
        path = directory / name
        if path.is_symlink() or not re.fullmatch(r"[0-9a-f]{64}", value) or sha(path) != value:
            raise RuntimeError("Cache checksum mismatch: " + name)
    image_id = (directory / "image-id.txt").read_text().strip()
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", image_id):
        raise RuntimeError("Invalid cached image ID")
    return image_id


def pack(image):
    CACHE.mkdir(parents=True, exist_ok=True)
    image_id = subprocess.check_output(["docker", "image", "inspect", image, "--format", "{{.Id}}"], text=True).strip()
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", image_id):
        raise RuntimeError("Invalid build image ID")
    (CACHE / "image-id.txt").write_text(image_id + "\n")
    for name in INVENTORIES:
        shutil.copyfile(EVIDENCE / name, CACHE / name)
    # Stream the archive to avoid another uncompressed image copy on the runner.
    with subprocess.Popen(["docker", "image", "save", image_id], stdout=subprocess.PIPE) as process:
        with gzip.open(CACHE / "grafana.tar.gz", "wb", compresslevel=1) as output:
            shutil.copyfileobj(process.stdout, output, length=1024 * 1024)
        if process.wait():
            raise RuntimeError("Could not archive the built image")
    values = {name:sha(CACHE / name) for name in FILES}
    (CACHE / "checksums.json").write_text(json.dumps(values, indent=2) + "\n")
    size = sum((CACHE / name).stat().st_size for name in FILES + ("checksums.json",))
    cacheable = False
    if size <= ENTRY_LIMIT:
        try:
            repository = os.environ["GITHUB_REPOSITORY"]
            request = urllib.request.Request("https://api.github.com/repos/" + repository + "/actions/cache/usage",
                headers={"Accept":"application/vnd.github+json"})
            with urllib.request.urlopen(request, timeout=20) as response:
                usage = json.load(response)["active_caches_size_in_bytes"]
            cacheable = within_budget(size, usage)
        except (OSError, ValueError, KeyError, urllib.error.URLError) as error:
            print("Cache usage unavailable; skip saving: " + str(error))
    with Path(os.environ["GITHUB_OUTPUT"]).open("a") as output:
        output.write("cacheable=" + str(cacheable).lower() + "\n")
    print("Grafana cache bytes: " + str(size) + "; save=" + str(cacheable).lower())


def load(image):
    image_id = verify(CACHE)
    subprocess.run(["docker", "image", "load", "--input", str(CACHE / "grafana.tar.gz")], check=True)
    inspected = json.loads(subprocess.check_output(["docker", "image", "inspect", image_id], text=True))[0]
    if inspected["Id"] != image_id or inspected["Os"] != "linux" or inspected["Architecture"] != "amd64":
        raise RuntimeError("Cached image is not the expected native AMD64 build")
    subprocess.run(["docker", "image", "tag", image_id, image], check=True)
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    for name in INVENTORIES:
        shutil.copyfile(CACHE / name, EVIDENCE / name)
    print("PASS cached image/inventory checksums and AMD64 identity: " + image_id)


def self_test():
    assert within_budget(ENTRY_LIMIT, BUDGET - ENTRY_LIMIT)
    assert not within_budget(ENTRY_LIMIT + 1, 0)
    assert not within_budget(ENTRY_LIMIT, BUDGET - ENTRY_LIMIT + 1)
    assert not within_budget(0, 0)
    assert not within_budget(1, -1)
    import tempfile
    with tempfile.TemporaryDirectory() as temporary:
        directory = Path(temporary)
        for name in FILES:
            (directory / name).write_bytes(b"fixture")
        (directory / "image-id.txt").write_text("sha256:" + "a" * 64 + "\n")
        values = {name:sha(directory / name) for name in FILES}
        (directory / "checksums.json").write_text(json.dumps(values))
        assert verify(directory) == "sha256:" + "a" * 64
        (directory / "binary-hashes.txt").write_text("changed")
        try: verify(directory)
        except RuntimeError: pass
        else: raise AssertionError("Changed cache inventory accepted")
    print("PASS Grafana cache budget and integrity self-checks")


if __name__ == "__main__":
    try:
        if sys.argv[1:] == ["--self-test"]:
            self_test()
        elif sys.argv[1:] == ["pack"]:
            pack(os.environ["GFQ_GRAFANA_IMAGE"])
        elif sys.argv[1:] == ["load"]:
            load(os.environ["GFQ_GRAFANA_IMAGE"])
        else:
            raise RuntimeError("Usage: cache-grafana-image.py --self-test|pack|load")
    except (RuntimeError, OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        raise SystemExit("STOP: " + str(error))
