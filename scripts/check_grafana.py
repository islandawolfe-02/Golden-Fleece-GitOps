#!/usr/bin/env python3
"""Grafana provisioning check (plan 7.3, step 9).

Usage: check_grafana.py [folder]      (default: base/grafana)
Asserts: the datasource has uid academy-loki and the cluster Loki URL; every dashboard is valid JSON with a
request_id variable, and every panel query filters on |= "$request_id"; the supplied files still match the
SHA-256 recorded in supplied-dashboard.sha256.
Exit 0 = clean, 1 = a problem (each printed as FAIL: ...), 2 = the folder is missing.
"""
import hashlib
import json
import sys
from pathlib import Path

import yaml

DATASOURCE_FILE = "datasource-loki.conf"
DASHBOARD_FOLDER = "dashboards"
HASH_FILE = "supplied-dashboard.sha256"
DATASOURCE_UID = "academy-loki"
DATASOURCE_NAME = "Academy Loki"
CLUSTER_LOKI_URL = "http://loki.gf-observability.svc.cluster.local:3100"
REQUEST_FILTER = '|= "$request_id"'
REQUEST_VARIABLE = "request_id"


def check_datasource(folder):
    path = folder / DATASOURCE_FILE
    if not path.is_file():
        return ["missing %s" % path]
    try:
        document = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as error:
        return ["%s is not valid YAML: %s" % (path, str(error).splitlines()[0])]
    sources = document.get("datasources") or []
    if len(sources) != 1:
        return ["%s must hold exactly one datasource" % path]
    source = sources[0]
    problems = []
    if source.get("uid") != DATASOURCE_UID:
        problems.append("datasource uid is %r, must be %s" % (source.get("uid"), DATASOURCE_UID))
    if source.get("name") != DATASOURCE_NAME:
        problems.append("datasource name is %r, must be %s" % (source.get("name"), DATASOURCE_NAME))
    if source.get("type") != "loki":
        problems.append("datasource type must be loki")
    if source.get("url") != CLUSTER_LOKI_URL:
        problems.append("datasource url is %r, must be the cluster Loki %s" % (source.get("url"), CLUSTER_LOKI_URL))
    return problems


def all_panels(panels):
    # Rows can nest panels; every one must be checked.
    for panel in panels or []:
        yield panel
        yield from all_panels(panel.get("panels"))


def check_dashboard(path):
    try:
        dashboard = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        return ["%s is not valid JSON: %s" % (path.name, error)]
    problems = []
    names = [v.get("name") for v in (dashboard.get("templating") or {}).get("list") or []]
    if REQUEST_VARIABLE not in names:
        problems.append("%s has no %s variable" % (path.name, REQUEST_VARIABLE))
    panels = list(all_panels(dashboard.get("panels")))
    if not panels:
        problems.append("%s has no panels" % path.name)
    for panel in panels:
        expressions = [t.get("expr", "") for t in panel.get("targets") or []]
        if not expressions:
            problems.append("%s panel %r has no query" % (path.name, panel.get("title")))
        for expression in expressions:
            if REQUEST_FILTER not in expression:
                problems.append("%s panel %r query lacks %s: %s" % (path.name, panel.get("title"), REQUEST_FILTER, expression))
    return problems


def check_dashboards(folder):
    files = sorted((folder / DASHBOARD_FOLDER).glob("*.json"))
    if not files:
        return ["no dashboards in %s" % (folder / DASHBOARD_FOLDER)]
    return [p for path in files for p in check_dashboard(path)]


def check_supplied_hashes(folder):
    path = folder / HASH_FILE
    if not path.is_file():
        return ["missing %s" % path]
    problems = []
    lines = [l for l in path.read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")]
    if not lines:
        problems.append("%s lists no file" % HASH_FILE)
    for line in lines:
        expected, _, relative = line.partition("  ")
        target = folder / relative
        if not target.is_file():
            problems.append("%s is listed in %s but missing" % (relative, HASH_FILE))
        elif hashlib.sha256(target.read_bytes()).hexdigest() != expected:
            problems.append("%s no longer matches its recorded SHA-256 (the supplied file must stay unchanged)" % relative)
    return problems


def main(arguments):
    folder = Path(arguments[0] if arguments else "base/grafana")
    if not folder.is_dir():
        print("check_grafana: no such folder: %s" % folder)
        return 2
    problems = check_datasource(folder) + check_dashboards(folder) + check_supplied_hashes(folder)
    for problem in problems:
        print("FAIL: " + problem)
    print("check_grafana: %d problem(s)" % len(problems))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
