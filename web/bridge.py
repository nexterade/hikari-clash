"""Glue between the web page and the CLI engine (hikari_converter.py)."""
import io
import json
import os
import tempfile
import zipfile

import hikari_converter as h


def _override(node, sni, host):
    if sni:
        node["sni" if node["type"] == "trojan" else "servername"] = sni
    if host and node.get("network") == "ws":
        node.setdefault("ws-opts", {}).setdefault("headers", {})["Host"] = host


def _nodes(links, sni, host):
    nodes, errors, names = [], [], set()
    for number, line in enumerate(links.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        try:
            node = h.convert_line(line)
            if not node:
                raise ValueError("unsupported link")
        except Exception as exc:  # one bad link must not stop the rest
            errors.append(f"Line {number}: {exc}")
            continue
        _override(node, sni, host)
        base, i = node.get("name") or f"node-{number}", 2
        name = base
        while name in names:
            name, i = f"{base} {i}", i + 1
        node["name"] = name
        names.add(name)
        nodes.append(node)
    return nodes, errors


def _options(cfg, o):
    for key in ("mode", "log-level", "allow-lan", "ipv6", "secret"):
        if o.get(key) not in (None, ""):
            cfg[key] = o[key]
    if o.get("mixed-port"):
        port = int(o["mixed-port"])
        if not 0 < port < 65536:
            raise ValueError("mixed-port must be 1-65535")
        cfg["mixed-port"] = port
    if o.get("interval"):
        for p in cfg.get("proxy-providers", {}).values():
            if "health-check" in p:
                p["health-check"]["interval"] = int(o["interval"])


def _providers(cfg, mode, operator, keep_subs, nodes):
    """full: template as is. lean: only the chosen file. merged: nodes in config."""
    providers = cfg.get("proxy-providers", {})
    active = next((n for n, p in providers.items()
                   if str(p.get("path", "")).endswith(f"/{operator}/active.yaml")), None)
    if active is None:
        raise ValueError(f"no provider for operator {operator}")
    path = providers[active]["path"]
    keep = {n for n, p in providers.items()
            if (p.get("type") == "http" and keep_subs)
            or (p.get("type") != "http" and (mode == "full" or (mode == "lean" and n == active)))}
    cfg["proxy-providers"] = {n: p for n, p in providers.items() if n in keep}
    if mode == "merged":
        cfg["proxies"] = list(cfg.get("proxies") or []) + nodes
    for group in cfg.get("proxy-groups", []):
        used = group.get("use")
        if used is not None:
            group["use"] = [n for n in used if n in keep]
            if mode == "merged" and active in used:
                group["proxies"] = list(group.get("proxies") or []) + [x["name"] for x in nodes]
            if not group["use"]:
                del group["use"]
                if not group.get("proxies") and not group.get("include-all"):
                    group["proxies"] = ["DIRECT"]
    if not cfg["proxy-providers"]:
        del cfg["proxy-providers"]
    return None if mode == "merged" else path


def convert(links, template_text, platform, options="{}"):
    """Return {files, rules, count, errors, issues}."""
    o = json.loads(options)
    nodes, errors = _nodes(links, o.get("sni", "").strip(), o.get("host", "").strip())
    mode = o.get("providers", "lean")
    if not nodes and mode != "full":
        raise ValueError("add at least one valid link. " + " ".join(errors))
    cfg, _ = h.build_config(template_text, platform, isp="none")
    _options(cfg, o)
    path = _providers(cfg, mode, o.get("operator", "other"), o.get("subs", True), nodes)
    rules = []
    if o.get("rules") == "none":
        cfg.pop("rule-providers", None)
        cfg["rules"] = [r for r in cfg.get("rules", []) if "RULE-SET" not in r]
    elif o.get("rules") == "bundle":
        rules = [[p["path"], p["url"]] for p in cfg.get("rule-providers", {}).values()
                 if p.get("url") and p.get("path")]
    issues = [f"{level}: {msg}" for level, msg in h.validate_config(cfg, platform)]
    files = {"config.yaml": h.render_config(cfg, platform)}
    if path and nodes:
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "active.yaml")
            h.save_proxy_yaml(nodes, target)
            with open(target, encoding="utf-8") as f:
                files[os.path.normpath(path)] = f.read()
    return {"files": files, "rules": rules, "count": len(nodes), "errors": errors, "issues": issues}


def make_zip(files, rules="[]"):
    """files: JSON {path: text}. rules: JSON [[zip path, local file], ...]."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in json.loads(files).items():
            z.writestr(name, text)
        for name, local in json.loads(rules):
            z.write(local, os.path.normpath(name))
    return out.getvalue()
