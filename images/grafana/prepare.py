"""Prepare a checksum-verified Grafana build context; no build or publication."""
import hashlib
import json
from pathlib import Path, PurePosixPath
import shutil
import stat
import sys
import tempfile
import time
import urllib.request
import zipfile
import warnings

SOURCE_COMMIT = "b8e90ef2a99c8629339e7233a7a813456d87c075"
SOURCE_SHA = "842cad608ff0c33710bb4c8ef7f0c7c47d9cb9c88fa3ce9a4f7dc71eeb5f32a7"
PLUGIN_VERSION = "13.2.6"
PLUGIN_SHA = {
    "arm64": "27f9d3f0cf67177314ec9e9578f0bbdab4a1523fed30ef6ab4bf492d91ec255a",
    "amd64": "16d89034f3635b971ededb78c25e3eeefceccd8421353883dad122e4444f852b",
}
BINARY_SHA = {
    "arm64": "f3299452e757f6cebd5c81817796bb38aee2dae299cc30be18e58500cfff5dcc",
    "amd64": "45c804cb8bcd2ed2573a67d3dac18c724cb16fb8c94b20233beed099df37c5ca",
}


def sha(path):
    result = hashlib.sha256()
    with path.open("rb") as source:
        while chunk := source.read(1024 * 1024):
            result.update(chunk)
    return result.hexdigest()


def download(url, expected, destination):
    if destination.is_file() and sha(destination) == expected:
        return
    part = destination.with_suffix(".part")
    started = time.monotonic()
    try:
        with urllib.request.urlopen(url, timeout=60) as response, part.open("wb") as output:
            if not response.url.startswith("https://"):
                raise RuntimeError("Download redirected outside HTTPS")
            while chunk := response.read(1024 * 1024):
                output.write(chunk)
                if time.monotonic() - started > 180:
                    raise RuntimeError("Download exceeded three minutes")
        if sha(part) != expected:
            raise RuntimeError("Archive checksum mismatch")
        part.replace(destination)
    finally:
        part.unlink(missing_ok=True)

def member_path(info):
    path=PurePosixPath(info.filename)
    mode=info.external_attr>>16
    if path.is_absolute() or ".." in path.parts or "\\" in info.filename or not path.parts:
        raise RuntimeError("Unsafe ZIP member path")
    if stat.S_IFMT(mode) not in (0,stat.S_IFREG,stat.S_IFDIR):
        raise RuntimeError("ZIP contains a symlink or special file")
    return path

def unpack(archive,target,arch):
    with zipfile.ZipFile(archive) as z:
        seen=set()
        for info in z.infolist():
            relative=member_path(info)
            if relative in seen:raise RuntimeError("Duplicate plugin ZIP member")
            seen.add(relative)
            path=target.joinpath(*relative.parts)
            if info.is_dir():
                path.mkdir(parents=True,exist_ok=True)
            else:
                path.parent.mkdir(parents=True,exist_ok=True)
                with z.open(info) as source,path.open("wb") as output:shutil.copyfileobj(source,output)
                path.chmod(0o644)
    definitions=list(target.rglob("plugin.json"))
    if len(definitions)!=1:raise RuntimeError("Expected exactly one plugin definition")
    directory=definitions[0].parent
    plugin=json.loads(definitions[0].read_text())
    if plugin.get("id")!="loki" or plugin.get("info",{}).get("version")!=PLUGIN_VERSION or not plugin.get("backend"):
        raise RuntimeError("Unexpected Loki plugin ID/version/backend")
    manifest_text=(directory/"MANIFEST.txt").read_text()
    if not manifest_text.startswith("-----BEGIN PGP SIGNED MESSAGE-----"):
        raise RuntimeError("Plugin has no signed manifest")
    payload=manifest_text.split("\n\n",1)[1].split("\n-----BEGIN PGP SIGNATURE-----",1)[0]
    # Runtime Grafana verifies the cryptographic signature; here we check its pinned file inventory.
    manifest=json.loads(payload)
    if manifest.get("signatureType")!="grafana" or manifest.get("signedByOrg")!="grafana":
        raise RuntimeError("Expected the official Grafana signer")
    expected=manifest.get("files") or {}
    files={str(p.relative_to(directory)):p for p in directory.rglob("*") if p.is_file() and p.name!="MANIFEST.txt"}
    if set(files)!=set(expected):raise RuntimeError("Plugin file inventory differs from signed manifest")
    for name,path in files.items():
        if sha(path)!=expected[name]:raise RuntimeError("Signed plugin file hash mismatch: "+name)
    executable=directory/(plugin["executable"]+"_linux_"+arch)
    if not executable.is_file():raise RuntimeError("Requested plugin architecture is missing")
    executable.chmod(0o755)
    return directory,executable,manifest


def prepare(arch):
    repo = Path(__file__).resolve().parents[2]
    cache = repo / ".git/local-docs/grafana-downloads"
    cache.mkdir(parents=True, exist_ok=True)
    source = cache / "grafana-source.tar.gz"
    plugin = cache / ("loki-" + arch + ".zip")
    download("https://codeload.github.com/grafana/grafana/tar.gz/" + SOURCE_COMMIT, SOURCE_SHA, source)
    download("https://grafana.com/api/plugins/loki/versions/" + PLUGIN_VERSION + "/download?os=linux&arch=" + arch,
             PLUGIN_SHA[arch], plugin)
    context = repo / ".git/local-docs/grafana-build" / arch
    context.parent.mkdir(parents=True, exist_ok=True)
    # Prepare in a fresh directory so no old plugin files can enter the context.
    with tempfile.TemporaryDirectory(dir=context.parent) as name:
        work = Path(name)
        directory, executable, manifest = unpack(plugin, work / "unpacked", arch)
        if sha(executable) != BINARY_SHA[arch]:
            raise RuntimeError("Plugin binary differs from reviewed release")
        shutil.copytree(directory, work / "context/plugin")
        shutil.copyfile(source, work / "context/grafana-source.tar.gz")
        inputs = Path(__file__).resolve().parent
        for filename in ("Containerfile", "bounded-fetch.sh", "logger-level.inc", "patched-files.sha256"):
            shutil.copyfile(inputs / filename, work / "context" / filename)
        shutil.copytree(inputs / "dependencies", work / "context/dependencies")
        if context.exists():
            shutil.rmtree(context)
        (work / "context").rename(context)
    print("PASS pinned Grafana source and Loki archive; " + str(len(manifest["files"])) + " plugin file hashes")
    print("Build context: " + str(context.relative_to(repo)))


def self_test():
    for name in ("../escape", "/absolute", "loki/../escape", "loki\\escape"):
        try:
            member_path(zipfile.ZipInfo(name))
        except RuntimeError:
            pass
        else:
            raise AssertionError("Unsafe ZIP path accepted")
    special = zipfile.ZipInfo("loki/link")
    special.external_attr = (stat.S_IFLNK | 0o777) << 16
    try:
        member_path(special)
    except RuntimeError:
        pass
    else:
        raise AssertionError("ZIP symlink accepted")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        files = {"plugin.json": json.dumps({"id":"loki", "backend":True, "executable":"backend", "info":{"version":PLUGIN_VERSION}}).encode(),
                 "backend_linux_arm64": b"fixture"}
        for label in ("good", "altered", "wrong-signer", "duplicate"):
            manifest = {"signatureType":"grafana", "signedByOrg":"other" if label=="wrong-signer" else "grafana",
                        "files":{name:hashlib.sha256(data).hexdigest() for name,data in files.items()}}
            armor = "-----BEGIN PGP SIGNED MESSAGE-----\nHash: SHA512\n\n" + json.dumps(manifest) + "\n-----BEGIN PGP SIGNATURE-----\nfixture\n"
            archive = root / (label + ".zip")
            with zipfile.ZipFile(archive, "w") as z:
                for name, data in files.items():
                    z.writestr("loki/" + name, data+b"changed" if label=="altered" and name.startswith("backend") else data)
                z.writestr("loki/MANIFEST.txt", armor)
                if label == "duplicate":
                    with warnings.catch_warnings():
                        warnings.simplefilter("ignore", UserWarning)
                        z.writestr("loki/plugin.json", files["plugin.json"])
            try:
                unpack(archive, root / label, "arm64")
            except RuntimeError:
                if label == "good":
                    raise
            else:
                if label != "good":
                    raise AssertionError("Invalid plugin archive accepted")
    print("PASS Grafana context self-checks (unsafe paths, links, duplicates, signer and changed files)")


if __name__ == "__main__":
    try:
        if sys.argv[1:] == ["--self-test"]:
            self_test()
        elif len(sys.argv) == 2 and sys.argv[1] in PLUGIN_SHA:
            prepare(sys.argv[1])
        else:
            raise RuntimeError("Usage: images/grafana/prepare.py arm64|amd64|--self-test")
    except (RuntimeError, OSError, ValueError, KeyError, zipfile.BadZipFile) as error:
        raise SystemExit("STOP: " + str(error))
