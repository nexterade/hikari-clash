"""Glue between the web page and the CLI engine (hikari_converter.py)."""
import os
import tempfile

import hikari_converter as h


def _override(node, sni, host):
    if sni:
        node["sni" if node["type"] == "trojan" else "servername"] = sni
    if host and node.get("network") == "ws":
        node.setdefault("ws-opts", {}).setdefault("headers", {})["Host"] = host


def convert(links, template_text, platform, sni="", host=""):
    """Return {config, provider, count, errors, issues}."""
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
        _override(node, sni.strip(), host.strip())
        base, i = node.get("name") or f"node-{number}", 2
        name = base
        while name in names:
            name, i = f"{base} {i}", i + 1
        node["name"] = name
        names.add(name)
        nodes.append(node)

    cfg, _ = h.build_config(template_text, platform, isp="none")
    issues = [f"{level}: {msg}" for level, msg in h.validate_config(cfg, platform)]
    provider = ""
    if nodes:
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "active.yaml")
            h.save_proxy_yaml(nodes, path)
            with open(path, encoding="utf-8") as f:
                provider = f.read()
    return {"config": h.render_config(cfg, platform), "provider": provider,
            "count": len(nodes), "errors": errors, "issues": issues}
