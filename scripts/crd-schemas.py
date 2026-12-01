#!/usr/bin/env python3
"""Extract strict JSON schemas from the CRDs carried by a rendered overlay."""
import json
import re
import sys
from pathlib import Path

import yaml


def close_objects(node):
    # Preserve explicit maps and free-form fields; close ordinary property objects just like native strict schemas.
    if isinstance(node, dict):
        if node.get("type") == "object" and "properties" in node and not node.get("x-kubernetes-preserve-unknown-fields"):
            node.setdefault("additionalProperties", False)
        for value in node.values():
            close_objects(value)
    elif isinstance(node, list):
        for value in node:
            close_objects(value)


for document in yaml.safe_load_all(Path(sys.argv[1]).read_text(encoding="utf-8")):
    if not isinstance(document, dict) or document.get("kind") != "CustomResourceDefinition":
        continue
    spec = document["spec"]
    for version in spec["versions"]:
        if not version.get("served"):
            continue
        schema = (version.get("schema") or {}).get("openAPIV3Schema")
        if not isinstance(schema, dict):
            raise SystemExit("FAIL: served CRD version has no OpenAPI schema")
        for part in (spec["group"], spec["names"]["kind"], version["name"]):
            if not isinstance(part, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]*", part):
                raise SystemExit("FAIL: invalid CRD schema identity")
        close_objects(schema)
        path = Path(sys.argv[2]) / spec["group"] / (spec["names"]["kind"].lower() + "_" + version["name"] + ".json")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(schema), encoding="utf-8")
