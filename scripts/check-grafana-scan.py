"""Verify a fresh image scan covers the actual core and signed-plugin Go binaries."""
import datetime
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tarfile

CORE = "/usr/share/grafana/bin/grafana"
PLUGIN = "/opt/grafana/plugins/loki/gpx_grafana-loki-datasource_linux_"


def expected_modules(text, arch):
    header = re.search(r"^.+: go(\d+\.\d+\.\d+)\s*$", text, re.M)
    if not header or "CGO_ENABLED=0" not in text or "GOARCH=" + arch not in text or "GOOS=linux" not in text:
        raise RuntimeError("Missing Go version or wrong binary platform/CGO setting")
    result, last = set(), None
    for raw in text.splitlines():
        row = raw.split()
        if row[:1] == ["dep"]:
            if len(row) < 3:
                raise RuntimeError("Malformed compiled dependency")
            version = row[2]
            if version == "(devel)" and row[1].startswith("github.com/grafana/grafana/"):
                version = None
            elif not version.startswith("v"):
                raise RuntimeError("Unversioned external dependency needs review")
            last = (row[1], version)
            result.add(last)
        elif row[:1] == ["=>"]:
            if last is None or len(row) < 3 or not row[2].startswith("v"):
                raise RuntimeError("Unexpected compiled module replacement")
            result.remove(last)
            result.add((row[1], row[2]))
            last = None
    if not result:
        raise RuntimeError("Compiled dependency inventory is empty")
    return result | {("stdlib", "v" + header[1])}


def coverage(report, path, expected):
    matches = [r for r in report.get("Results") or [] if r.get("Type") == "gobinary" and r.get("Target", "").lstrip("/") == path.lstrip("/")]
    if len(matches) != 1:
        raise RuntimeError("Expected exactly one Go inventory for " + path)
    actual = {(p["Name"], p.get("Version")) for p in matches[0].get("Packages") or []}
    missing = expected - actual
    if missing:
        raise RuntimeError("Missing/mismatched Go dependencies: " + repr(sorted(missing, key=str)[:12]))
    return len(expected)


def validate(report, image, core, plugin, database, now):
    metadata = report.get("Metadata", {})
    config = metadata.get("ImageConfig", {})
    if report.get("ArtifactType") != "container_image" or report.get("Trivy", {}).get("Version") != "0.77.0":
        raise RuntimeError("Expected a Trivy 0.77.0 container image report")
    if metadata.get("ImageID") != image["Id"] or config.get("architecture") != image["Architecture"] or config.get("os") != "linux":
        raise RuntimeError("Scan image identity/platform differs from inspected image")
    if not metadata.get("OS", {}).get("Family") or metadata["OS"].get("EOSL"):
        raise RuntimeError("OS inventory is missing or unsupported")
    results = report.get("Results") or []
    if not any(r.get("Class") == "os-pkgs" and r.get("Packages") for r in results):
        raise RuntimeError("OS package inventory is empty")
    findings = [v for r in results for v in r.get("Vulnerabilities") or [] if v.get("Severity") in ("HIGH", "CRITICAL")]
    secrets = [v for r in results for v in r.get("Secrets") or []]
    if findings or secrets:
        details = [" ".join(str(v.get(k, "")) for k in ("VulnerabilityID", "PkgName", "InstalledVersion", "FixedVersion")) for v in findings[:15]]
        raise RuntimeError("Scan blocked: " + str(len(findings)) + " HIGH/CRITICAL findings, " + str(len(secrets)) + " secrets; " + "; ".join(details))
    def timestamp(value):
        return datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))
    if timestamp(database["NextUpdate"]) <= now or timestamp(database["UpdatedAt"]) > now:
        raise RuntimeError("Vulnerability database is expired or from the future")
    age = (now - timestamp(report["CreatedAt"])).total_seconds()
    if not 0 <= age < 3600:
        raise RuntimeError("Scan report is not from this verification run")
    if ("github.com/openfga/openfga", "v1.23.0") not in core or ("golang.org/x/net", "v0.63.0") not in plugin:
        raise RuntimeError("Reviewed OpenFGA/Loki dependency versions missing")
    arch = image["Architecture"]
    return coverage(report, CORE, core), coverage(report, PLUGIN + arch, plugin)


def binary_hash(container, path):
    # Stream the archive: avoid a second 500 MB binary copy or loading it into memory.
    with subprocess.Popen(["docker", "cp", container + ":" + path, "-"], stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
        value = hashlib.sha256()
        with tarfile.open(fileobj=proc.stdout, mode="r|") as archive:
            entries = 0
            for entry in archive:
                if not entry.isfile():
                    raise RuntimeError("Expected a regular image binary")
                entries += 1
                source = archive.extractfile(entry)
                while chunk := source.read(1024 * 1024):
                    value.update(chunk)
        error = proc.stderr.read().decode()
        if proc.wait() or entries != 1:
            raise RuntimeError("Could not read exact image binary: " + error)
    return value.hexdigest()


def main(image_ref, report_path, evidence_path, db_path):
    image = json.loads(subprocess.check_output(["docker", "image", "inspect", image_ref], text=True))[0]
    if image.get("Os") != "linux" or image["Architecture"] not in ("amd64", "arm64") or image["Config"].get("User") != "472":
        raise RuntimeError("Wrong Grafana platform or default user")
    arch = image["Architecture"]
    evidence = Path(evidence_path)
    core = expected_modules((evidence / "core-build-info.txt").read_text(), arch)
    plugin = expected_modules((evidence / "plugin-build-info.txt").read_text(), arch)
    report = json.loads(Path(report_path).read_text())
    counts = validate(report, image, core, plugin, json.loads(Path(db_path).read_text()), datetime.datetime.now(datetime.timezone.utc))
    hashes = [line.split() for line in (evidence / "binary-hashes.txt").read_text().splitlines()]
    if len(hashes) != 2 or [row[1] for row in hashes] != ["/out/grafana", "/plugin/gpx_grafana-loki-datasource_linux_" + arch] or any(not re.fullmatch(r"[0-9a-f]{64}", row[0]) for row in hashes):
        raise RuntimeError("Malformed build binary hashes")
    container = subprocess.check_output(["docker", "create", "--platform", "linux/" + arch, image["Id"]], text=True).strip()
    try:
        for path, row in zip((CORE, PLUGIN + arch), hashes):
            if binary_hash(container, path) != row[0]:
                raise RuntimeError("Scanned image binary differs from the exported build inventory")
    finally:
        subprocess.run(["docker", "rm", "-f", container], check=True, stdout=subprocess.DEVNULL)
    print("PASS fresh Trivy image scan: " + image["Id"] + "; HIGH=0; CRITICAL=0; secrets=0")
    print("PASS exact binary hashes and complete Go dependency coverage: core=" + str(counts[0]) + ", Loki=" + str(counts[1]))
    print("Workspace modules are source-bound; bundled frontend JavaScript is not comprehensively inventoried.")
    print("Report SHA-256: " + hashlib.sha256(Path(report_path).read_bytes()).hexdigest())


def self_test():
    text = "binary: go1.27.4\n dep module/a v1.0 h1:x\n => module/fork v1.1 h1:y\n dep github.com/grafana/grafana/pkg/sqlite (devel)\n build CGO_ENABLED=0\n build GOARCH=amd64\n build GOOS=linux\n"
    expected = expected_modules(text, "amd64")
    assert ("module/fork", "v1.1") in expected and ("module/a", "v1.0") not in expected
    for bad in ("", text.replace("go1.27.4", "unknown"), text.replace("CGO_ENABLED=0", "CGO_ENABLED=1"), text.replace("GOARCH=amd64", "GOARCH=arm64"), text.replace("github.com/grafana/grafana/pkg/sqlite", "external")):
        try: expected_modules(bad, "amd64")
        except RuntimeError: pass
        else: raise AssertionError("Invalid build inventory accepted")
    core = expected | {("github.com/openfga/openfga", "v1.23.0")}
    plugin = expected | {("golang.org/x/net", "v0.63.0")}
    image = {"Id":"sha256:fixture", "Architecture":"amd64"}
    now = datetime.datetime.now(datetime.timezone.utc)
    database = {"UpdatedAt":(now-datetime.timedelta(hours=1)).isoformat(), "NextUpdate":(now+datetime.timedelta(hours=1)).isoformat()}
    report = {"ArtifactType":"container_image", "Trivy":{"Version":"0.77.0"}, "CreatedAt":now.isoformat(),
              "Metadata":{"ImageID":image["Id"], "ImageConfig":{"os":"linux", "architecture":"amd64"}, "OS":{"Family":"debian"}},
              "Results": []}
    report["Results"] = [{"Class":"os-pkgs", "Packages":[{"Name":"libc6"}]}] + [{"Type":"gobinary", "Target":path, "Packages":[{"Name":name,"Version":version} for name,version in modules]} for path,modules in ((CORE,core),(PLUGIN+"amd64",plugin))]
    assert validate(report,image,core,plugin,database,now)==(len(core),len(plugin))
    for mutation in ("identity", "architecture", "empty-os", "empty-core", "missing-plugin", "critical", "secret", "stale-report", "old-engine"):
        bad = json.loads(json.dumps(report))
        if mutation == "identity": bad["Metadata"]["ImageID"] = "other"
        elif mutation == "architecture": bad["Metadata"]["ImageConfig"]["architecture"] = "arm64"
        elif mutation == "empty-os": bad["Results"][0]["Packages"] = []
        elif mutation == "empty-core": bad["Results"][1]["Packages"] = []
        elif mutation == "missing-plugin": bad["Results"].pop()
        elif mutation == "critical": bad["Results"][0]["Vulnerabilities"] = [{"Severity":"CRITICAL"}]
        elif mutation == "secret": bad["Results"][0]["Secrets"] = [{"RuleID":"fixture"}]
        elif mutation == "stale-report": bad["CreatedAt"] = (now-datetime.timedelta(hours=2)).isoformat()
        elif mutation == "old-engine": bad["Trivy"]["Version"] = "0.1.0"
        try: validate(bad,image,core,plugin,database,now)
        except RuntimeError: pass
        else: raise AssertionError("Invalid scan accepted: " + mutation)
    try: validate(report,image,core,plugin,dict(database,NextUpdate=(now-datetime.timedelta(seconds=1)).isoformat()),now)
    except RuntimeError: pass
    else: raise AssertionError("Expired database accepted")
    print("PASS Grafana scan self-checks (identity, Go inventory, findings, secrets and database freshness)")


if __name__ == "__main__":
    try:
        if sys.argv[1:] == ["--self-test"]:
            self_test()
        elif len(sys.argv) == 5:
            main(*sys.argv[1:])
        else:
            raise RuntimeError("Usage: check-grafana-scan.py IMAGE REPORT EVIDENCE_DIRECTORY DB_METADATA|--self-test")
    except (RuntimeError, OSError, ValueError, KeyError, IndexError, subprocess.SubprocessError, tarfile.TarError) as error:
        raise SystemExit("STOP: " + str(error))
