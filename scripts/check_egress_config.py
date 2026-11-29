#!/usr/bin/env python3
"""Egress gateway config check (plan 5 and 7.2, step 12). Static only: it reads text and never starts nginx.

Usage: check_egress_config.py [folder]      (default: base/egress-gateway)
Asserts on nginx.conf: exactly one proxied route, "= /api/hint"; a read timeout below the model's 400 ms deadline;
no retries; a "location /" that answers 403; a rate limit on the route and a request size limit; a JSON log line
that carries the request id. On deployment.yaml: the log-shipper mounts the log volume read-only. On
fluent-bit.conf: a memory buffer cap, a bounded retry, and only the labels session and source.
Exit 0 = clean, 1 = a problem (each printed as FAIL: ...), 2 = the folder is missing.
The real nginx syntax check (nginx -t) and the stub-model request test run in CI, not here.
"""
import re
import sys
from pathlib import Path

import yaml

NGINX_FILE = "nginx.conf"
DEPLOYMENT_FILE = "deployment.yaml"
FLUENT_BIT_FILE = "fluent-bit.conf"
ALLOWED_ROUTE = "= /api/hint"
DEADLINE_MS = 400  # the model's own deadline (HINT_DEADLINE_MS); the gateway must give up first (Q44)
LOG_SHIPPER = "log-shipper"
LOG_VOLUME = "logs"
ALLOWED_LABELS = {"session", "source"}
UNIT_MS = {"ms": 1, "s": 1000, "m": 60000, "h": 3600000}


def strip_comments(text):
    return re.sub(r"#.*", "", text)


def blocks(text, header):
    """Yield (header match, body) for every `header {` block, matching braces. nginx blocks here do not nest `}` in strings."""
    for match in re.finditer(header + r"\s*\{", text):
        depth, position = 1, match.end()
        while depth and position < len(text):
            depth += {"{": 1, "}": -1}.get(text[position], 0)
            position += 1
        yield match, text[match.end():position - 1]


def to_milliseconds(value):
    """'300ms' -> 300, '1s' -> 1000; a bare number is seconds (nginx's rule). None if it is not a time."""
    found = re.fullmatch(r"(\d+)(ms|s|m|h)?", value)
    return int(found.group(1)) * UNIT_MS[found.group(2) or "s"] if found else None


def directive(body, name):
    found = re.search(r"^\s*%s\s+([^;]+);" % name, body, re.M)
    return found.group(1).strip() if found else None


def check_nginx(folder):
    path = folder / NGINX_FILE
    if not path.is_file():
        return ["missing %s" % path]
    text = strip_comments(path.read_text(encoding="utf-8"))
    problems = []
    locations = {m.group(1).strip(): body for m, body in blocks(text, r"location\s+([^{]+?)")}
    proxied = [name for name, body in locations.items() if "proxy_pass" in body]
    if proxied != [ALLOWED_ROUTE] or text.count("proxy_pass") != 1:
        problems.append("the only proxied route must be '%s' (found proxy_pass in: %s)" % (ALLOWED_ROUTE, proxied or "none"))
    route = locations.get(ALLOWED_ROUTE, "")
    timeout = directive(route, "proxy_read_timeout")
    milliseconds = to_milliseconds(timeout) if timeout else None
    if milliseconds is None or milliseconds >= DEADLINE_MS:
        problems.append("proxy_read_timeout on the route must be set and below %d ms (found %s)" % (DEADLINE_MS, timeout))
    if directive(route, "proxy_next_upstream") != "off":
        problems.append("proxy_next_upstream must be 'off' on the route (no retries here, ADR 0003)")
    if not re.search(r"\breturn\s+403\b", locations.get("/", "")):
        problems.append("'location /' must answer 'return 403' (every other path is refused)")
    if not re.search(r"^\s*limit_req_zone\s", text, re.M) or not re.search(r"^\s*limit_req\s+zone=", route, re.M):
        problems.append("no rate limit: need limit_req_zone and limit_req zone= on the route")
    size = directive(text, "client_max_body_size")
    if size is None or re.fullmatch(r"0[kKmMgG]?", size):
        problems.append("client_max_body_size must be set and not 0 (a request size limit)")
    # log_format is a statement with quoted pieces, not a { } block: collect the quoted text up to the semicolon.
    formats = re.findall(r"log_format\s+\w+\s+escape=json\s+((?:'[^']*'\s*)+);", text)
    if not any('"requestId"' in line for line in formats):
        problems.append("a log_format with escape=json and a \"requestId\" key is required (ADR 0009 key parity)")
    return problems


def check_deployment(folder):
    path = folder / DEPLOYMENT_FILE
    if not path.is_file():
        return ["missing %s" % path]
    documents = [d for d in yaml.safe_load_all(path.read_text(encoding="utf-8")) if d]
    deployments = [d for d in documents if d.get("kind") == "Deployment"]
    if len(deployments) != 1:
        return ["%s must hold exactly one Deployment" % path]
    containers = deployments[0]["spec"]["template"]["spec"]["containers"]
    shippers = [c for c in containers if c.get("name") == LOG_SHIPPER]
    if len(shippers) != 1:
        return ["the pod must have one container named %s" % LOG_SHIPPER]
    mounts = [m for m in shippers[0].get("volumeMounts") or [] if m.get("name") == LOG_VOLUME]
    if not mounts or any(m.get("readOnly") is not True for m in mounts):
        return ["the %s must mount volume %s, read-only" % (LOG_SHIPPER, LOG_VOLUME)]
    return []


def check_fluent_bit(folder):
    path = folder / FLUENT_BIT_FILE
    if not path.is_file():
        return ["missing %s" % path]
    text = strip_comments(path.read_text(encoding="utf-8"))
    problems = []
    if not re.search(r"^\s*Mem_Buf_Limit\s+\d+", text, re.M | re.I):
        problems.append("fluent-bit.conf needs Mem_Buf_Limit (a Loki outage must not grow memory)")
    if not re.search(r"^\s*Retry_Limit\s+\d+\s*$", text, re.M | re.I):
        problems.append("fluent-bit.conf needs a numeric Retry_Limit (bounded retries)")
    labels = re.search(r"^\s*Labels\s+(.+)$", text, re.M | re.I)
    names = {pair.split("=")[0].strip() for pair in labels.group(1).split(",")} if labels else set()
    if names != ALLOWED_LABELS:
        problems.append("Loki labels must be exactly session and source (found %s)" % sorted(names))
    return problems


def main(arguments):
    folder = Path(arguments[0] if arguments else "base/egress-gateway")
    if not folder.is_dir():
        print("folder not found: %s" % folder)
        return 2
    problems = check_nginx(folder) + check_deployment(folder) + check_fluent_bit(folder)
    for problem in problems:
        print("FAIL: " + problem)
    if not problems:
        print("PASS check_egress_config %s" % folder)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
