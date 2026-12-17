# ❓ FAQ

> [← Back to README](../../README.en.md) · [Bahasa Indonesia](../faq.md)

**What is the difference between `template/template.yaml` and `template/config_v2.1.yaml`?**
The second one is the master. `template.yaml` is a working copy created automatically when you edit through the menu. If `template.yaml` exists, it is the one used, so after a new master is released, switch with `2 → 2` (Check Status tells you when your working copy is behind).

**What differs between template versions (v0.3 to v2.1)?**
See [template-changelog.md](../template-changelog.md) (Indonesian).

**Why did the project name change?**
Rebranding from *Hikari Subclash* / Hikari-SC to **Hikari /.CLASH**. The script file name (`hikari_converter.py`) was not changed. The source repo (icons/rulesets) moved to `nexterade/hikari-clash` starting with template v0.8; old configs generated from v0.3–v0.7 keep working as long as the old repo still exists.

**Why are the comments gone from the generated config?**
The generated config is a YAML dump. Comments stay in the source template.

**Can it be used for other protocols (SS, Hysteria2, TUIC)?**
Not yet; see the [Roadmap](../../README.en.md#-roadmap). Manual edits in the provider file stay valid.

**Must the Box ports match `settings.ini`?**
Yes. Defaults are 9797 (redir), 9898 (tproxy), DNS 1053, following the Box variant used in v0.1. Adjust them if your Box differs.

**Why is `skip-cert-verify` always `true`?**
Most nodes use a custom bug host/SNI, so the certificate does not match. The rules:
- Link without `allowInsecure`/`insecure` → `true`.
- Link with `allowInsecure=1` → `true`.
- Link with `allowInsecure=0` / `insecure=0` → `false`, **unless** the node uses a **custom SNI** (SNI differs from `server` *and* from the `Host`/`host` header of ws/h2). Such nodes are still forced to `true`: the server certificate cannot match a bug SNI, and with `false` the TLS handshake fails so the node only times out. Link panels/generators often write `allowInsecure=0` by default regardless of the SNI.
- Nodes whose SNI = server or = Host (no bug SNI) still honor `allowInsecure=0` (normal certificate verification).

The same rule applies in `hikari_converter.py` and `sub2yaml.py`, and also when reloading an old `active.yaml`/`trial.yaml` (regenerate): old nodes with `skip-cert-verify: false` + custom SNI are fixed automatically.

Note: this heuristic also forces `true` on CDN-fronting nodes whose certificate is actually valid for their SNI (server = IP, SNI = own domain, different Host). If you want strict verification for a specific node, edit the generated YAML by hand (do not regenerate from the old file, or it will be fixed again).

**Want to know what changed since v0.1/v0.2?**
See [`AUDIT.md`](../../AUDIT.md) (Indonesian): comparison, findings, and corrections.
