"""A fake ``wrangler`` for the tests of the publication on Cloudflare: an executable put on the PATH that records its
calls and answers as the real one does (logged in or not, a failure, a file too large). No network, no account.

A file ``lost`` in its folder makes the next uploads fail (see ``r2 object put``).

The behaviour comes from the environment: ``FAKE_WRANGLER_DIR`` (where it keeps its calls and its "cloud"),
``FAKE_WRANGLER_MODE`` (comma separated: ``logged_out``, ``fail_deploy``, ``too_large``, ``old``, ``taken``,
``slow``, ``quiet``: no address in the answers of create and deploy, ``garbled``: no JSON either; ``login_fail``,
``login_hang``: ``wrangler login`` failing or never ending; ``delegating``: ``pages project create`` handed to
Workers and failing unless ``--force`` is given, as wrangler 4.173 does; ``delegating_ok``: handed over and
succeeding there (a Worker made, no Pages project); a ``login`` that succeeds ends ``logged_out``;
``cache_error``: ``pages project ...`` failing as wrangler 4 does in "/" without a cache folder; removing a site:
``fail_object_delete`` (the keys holding ``FAKE_WRANGLER_FAIL_KEY``, all without it), ``slow_delete``,
``fail_dev_url``, ``fail_bucket_delete``, ``fail_project_delete``, ``gone_object``: deleting an object the bucket
does not hold answers that the key does not exist; a bucket that is not empty is not deleted, as the real one). Each call writes
``WRANGLER_CACHE_DIR`` as it got it in ``cache_dir``."""
from __future__ import annotations

import json
import os
import stat
import sys
from pathlib import Path

SECRET = "cfut_" + "Q" * 40  # what a token looks like: must never reach a log of the program
ACCOUNT = "0123456789abcdef0123456789abcdef"
EMAIL = "someone@example.org"
R2_DEV = "https://pub-0f1e2d3c4b5a69788796a5b4c3d2e1f0.r2.dev"

SCRIPT = r'''
import hashlib, json, os, sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")  # as the real one (Node): on Windows a pipe would be cp1252, no emoji
home = Path(os.environ["FAKE_WRANGLER_DIR"])
modes = set(filter(None, os.environ.get("FAKE_WRANGLER_MODE", "").split(",")))
args = sys.argv[1:]
if args[:3] == ["--no", "--", "wrangler"]:  # run as npx: npx --no -- wrangler <args>
    args = args[3:]
elif args[:2] == ["--no", "wrangler"]:  # without "--" the real npx takes --version for itself (the version of npm)
    if "--version" in args:
        print("10.9.9")
        sys.exit(0)
    args = args[2:]
with open(home / "calls.jsonl", "a", encoding="utf-8") as fh:
    fh.write(json.dumps(args) + "\n")
(home / "cache_dir").write_text(os.environ.get("WRANGLER_CACHE_DIR", ""), encoding="utf-8")
state_path = home / "cloud.json"
cloud = json.loads(state_path.read_text()) if state_path.exists() else {"projects": {}, "buckets": {}}

def save():
    state_path.write_text(json.dumps(cloud))

def out(text, code=0):
    print(text)
    sys.exit(code)

if args[:1] == ["--version"]:
    out(" ⛅️ wrangler 4.51.0" if "old" not in modes else "3.0.0")
if args[:1] == ["login"]:  # the real one opens the browser and waits for the sign-in there; this one does not
    (home / "login_started").write_text("1")
    print("Attempting to login via OAuth...\nOpening a link in your default browser: "
          "https://dash.cloudflare.com/oauth2/auth?response_type=code&client_id=%(account)s&state=%(secret)s",
          flush=True)
    if "login_hang" in modes:  # the user never finishes in the browser
        import time
        time.sleep(60)
    if "login_fail" in modes:
        out("✘ [ERROR] Timed out waiting for authorization code, please try again.", 1)
    (home / "logged_in").write_text("1")
    out("Successfully logged in as %(email)s (token %(secret)s).")
if args[:1] == ["whoami"]:
    if "old" in modes and "--json" in args:
        out("Unknown argument: json", 1)
    if "logged_out" in modes and not (home / "logged_in").exists():
        out("You are not authenticated. Please run `wrangler login`.", 1)
    out(json.dumps({"loggedIn": True, "email": "%(email)s", "accounts": [{"id": "%(account)s"}]}))
if "cache_error" in modes and args[:2] == ["pages", "project"]:  # wrangler 4 started in "/" without a cache dir
    out(" \u26c5\ufe0f wrangler 4.51.0\n------------------\n"
        "\x1b[31m\u2718 \x1b[41;31m[\x1b[41;97mERROR\x1b[41;31m]\x1b[0m \x1b[1mA file or directory could not be "
        "found.\x1b[0m\n\n  Missing file or directory: /.wrangler/cache\n\n"
        "  The error was: ENOENT: no such file or directory, mkdir '/.wrangler/cache'\n\n"
        "\U0001fab5  Logs were written to \"/tmp/wrangler-logs/wrangler.log\"\n"
        "line 7\nline 8\nline 9\nline 10\nline 11\nline 12\nline 13\nline 14", 1)
if args[:3] == ["pages", "project", "list"]:
    if "garbled" in modes:  # not the JSON expected
        out("Projects:\n" + "\n".join(f" - {n} ({d['domain']})" if "quiet" not in modes else f" - {n}"
                                        for n, d in cloud["projects"].items()) + "\n%(secret)s")
    rows = [{"Project Name": n, "Project Domains": d["domain"], "Git Provider": "No",
             "Last Modified": "1 day ago"} for n, d in cloud["projects"].items()]
    out("\n" + json.dumps(rows))
if args[:3] == ["pages", "project", "create"] and "delegating_ok" in modes:
    out("Delegating to the latest version of Cloudflare Pages, now part of Cloudflare Workers\nDeployed scavo")
if args[:3] == ["pages", "project", "create"] and "delegating" in modes and "--force" not in args:
    out("Delegating to the latest version of Cloudflare Pages, now part of Cloudflare Workers\n"
        "\u25b2 [WARNING] Notice to agents: the deployment to the latest version of Cloudflare Pages (now part of "
        "Cloudflare Workers) failed and nothing was deployed. To deploy to the previous version of Cloudflare Pages "
        "directly instead, re-run it with the --force flag: `wrangler pages project create --force`.\n"
        "\u2718 [ERROR] Could not detect a directory containing static files (e.g. html, css and js) for the project", 1)
if args[:3] == ["pages", "project", "create"]:
    name = args[3]
    domain = name + ("-7xq" if "taken" in modes else "") + ".pages.dev"
    cloud["projects"][name] = {"domain": domain, "branch": args[args.index("--production-branch") + 1],
                               "deployments": []}
    save()
    if "quiet" in modes or "garbled" in modes:
        out(f"Created the project '{name}'.")
    out(f"Successfully created the '{name}' project. It will be available at https://{domain}/ once you create "
        "your first deployment.")
if args[:3] == ["r2", "bucket", "info"]:
    if args[3] not in cloud["buckets"]:
        out("The specified bucket does not exist.", 1)
    out(json.dumps({"name": args[3]}))
if args[:3] == ["r2", "bucket", "create"]:
    cloud["buckets"][args[3]] = {"objects": {}, "cors": None, "dev_url": False}
    save()
    out(f"Created bucket '{args[3]}' with default storage class of Standard.")
if args[:2] == ["r2", "object"]:
    bucket, key = args[3].split("/", 1)
    if bucket not in cloud["buckets"]:
        out("✘ [ERROR] The specified bucket does not exist. [code: 10006]", 1)
    b = cloud["buckets"][bucket]
    if args[2] == "put":
        assert "--remote" in args
        path = Path(args[args.index("--file") + 1])
        lost = home / "lost"  # "N": the next N puts lose the connection; "N text": they fail with that text
        if lost.exists():
            left, _, text = lost.read_text(encoding="utf-8").partition(" ")
            if int(left) > 0:
                lost.write_text(f"{int(left) - 1} {text}".strip(), encoding="utf-8")
                out(f"Creating object \"{key}\" in bucket \"{bucket}\".\n✘ [ERROR] " + (text or "fetch failed"), 1)
        if "too_large" in modes and path.stat().st_size > 1000:
            out("✘ [ERROR] Error: Wrangler only supports uploading files up to 300 MiB in size", 1)
        b["objects"][key] = {"sha": hashlib.sha256(path.read_bytes()).hexdigest(),
                             "type": args[args.index("--content-type") + 1],
                             "cache": args[args.index("--cache-control") + 1]}
        save()
        out(f"Creating object \"{key}\" in bucket \"{bucket}\".\nUsing token %(secret)s for account %(account)s\n"
            "Upload complete.")
    if args[2] == "delete":
        assert "--remote" in args
        if "slow_delete" in modes:  # a long removal, to be cancelled
            import time
            (home / "deleting").write_text("1")
            time.sleep(60)
        if "gone_object" in modes and key not in b["objects"]:
            out("✘ [ERROR] The specified key does not exist.", 1)
        if "fail_object_delete" in modes and os.environ.get("FAKE_WRANGLER_FAIL_KEY", "") in key:
            out("✘ [ERROR] A request to the Cloudflare API (/accounts/%(account)s/r2/buckets) failed.\n"
                "  Internal error [code: 10001] Bearer %(secret)s", 1)
        b["objects"].pop(key, None)
        save()
        out(f"Deleted object \"{key}\".")
if args[:4] == ["r2", "bucket", "dev-url", "enable"]:
    cloud["buckets"][args[4]]["dev_url"] = True
    save()
    out(f"Public access enabled at '%(r2dev)s'.")
if args[:4] == ["r2", "bucket", "dev-url", "get"]:
    if not cloud["buckets"].get(args[4], {}).get("dev_url"):
        out(f"Public access via the r2.dev URL is disabled for bucket '{args[4]}'.")
    out(f"Public access is enabled at '%(r2dev)s'.")
if args[:4] == ["r2", "bucket", "dev-url", "disable"]:
    if "-y" not in args and "--force" not in args:  # stdin closed: the prompt of the real one cannot be answered
        out("? Are you sure you want to disable public access via the r2.dev URL?\n✘ [ERROR] aborted", 1)
    if "fail_dev_url" in modes:
        out("✘ [ERROR] A request to the Cloudflare API failed. Authentication error [code: 10000]", 1)
    if args[4] not in cloud["buckets"]:
        out("✘ [ERROR] The specified bucket does not exist.", 1)
    cloud["buckets"][args[4]]["dev_url"] = False
    save()
    out(f"Public access via the r2.dev URL disabled for bucket '{args[4]}'.")
if args[:3] == ["r2", "bucket", "delete"]:
    if "fail_bucket_delete" in modes:
        out("✘ [ERROR] A request to the Cloudflare API failed. Authentication error [code: 10000]", 1)
    if args[3] not in cloud["buckets"]:
        out("✘ [ERROR] The specified bucket does not exist. [code: 10006]", 1)
    if cloud["buckets"][args[3]]["objects"]:
        out("✘ [ERROR] The bucket you tried to delete is not empty. [code: 10008]", 1)
    del cloud["buckets"][args[3]]
    save()
    out(f"Deleted bucket '{args[3]}'.")
if args[:3] == ["pages", "project", "delete"]:
    if "--yes" not in args and "-y" not in args:
        out("? Are you sure you want to delete \"" + args[3] + "\"? This action cannot be undone.\n"
            "✘ [ERROR] aborted", 1)
    if "fail_project_delete" in modes:
        out("✘ [ERROR] A request to the Cloudflare API (/accounts/%(account)s/pages/projects) failed.\n"
            "  Authentication error [code: 10000] Bearer %(secret)s", 1)
    if args[3] not in cloud["projects"]:
        out("✘ [ERROR] A request to the Cloudflare API failed. Project not found. [code: 8000007]", 1)
    del cloud["projects"][args[3]]
    save()
    out(f"Successfully deleted {args[3]}")
if args[:4] == ["r2", "bucket", "cors", "set"]:
    cloud["buckets"][args[4]]["cors"] = json.loads(Path(args[args.index("--file") + 1]).read_text())
    save()
    out(f"Set CORS configuration for bucket '{args[4]}'.")
if args[:2] == ["pages", "deploy"]:
    folder = Path(args[2])
    name = args[args.index("--project-name") + 1]
    if "slow" in modes:  # a long upload, to be cancelled
        import time
        (home / "deploying").write_text("1")
        time.sleep(60)
    if "fail_deploy" in modes:
        out("✘ [ERROR] A request to the Cloudflare API (/accounts/%(account)s/pages/projects) failed.\n"
            "  Authentication error [code: 10000] Bearer %(secret)s", 1)
    files = sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file())
    manifest = json.loads((folder / "site.json").read_text()) if (folder / "site.json").exists() else None
    page = (folder / "index.html").read_text() if (folder / "index.html").exists() else ""
    cloud["projects"][name]["deployments"].append({"files": files, "manifest": manifest, "page": page,
                                                    "branch": args[args.index("--branch") + 1]})
    save()
    domain = cloud["projects"][name]["domain"]
    if "quiet" in modes or "garbled" in modes:
        out(f"Uploaded {len(files)} files\nDeployment complete. Token used: %(secret)s")
    out(f"Uploaded {len(files)} files\n✨ Deployment complete! Take a peek over at https://a1b2c3d4.{domain}")
out("unknown command: " + " ".join(args), 1)
''' % {"email": EMAIL, "account": ACCOUNT, "secret": SECRET, "r2dev": R2_DEV}


def install(folder: Path, name: str = "wrangler") -> Path:
    """The fake ``wrangler`` in ``folder/bin`` (run by this Python), its records in ``folder``: the bin folder.
    ``name="npx"``: the same fake as an ``npx`` that answers ``npx --no wrangler <args>`` (put in ``folder/npx_bin``,
    with no ``wrangler`` beside it)."""
    bin_dir = folder / ("bin" if name == "wrangler" else name + "_bin")
    bin_dir.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":  # no shebang there: a .cmd, as the one npm installs, that runs the script with this Python
        (bin_dir / "wrangler_fake_script.py").write_text(SCRIPT, encoding="utf-8")
        (bin_dir / f"{name}.cmd").write_text(f'@"{sys.executable}" "%~dp0wrangler_fake_script.py" %*\r\n',
                                             encoding="utf-8")
        return bin_dir
    script = bin_dir / name
    script.write_text(f"#!{sys.executable}\n" + SCRIPT, encoding="utf-8")
    script.chmod(script.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return bin_dir


def calls(folder: Path) -> list[list[str]]:
    path = folder / "calls.jsonl"
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def cloud(folder: Path) -> dict:
    path = folder / "cloud.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"projects": {}, "buckets": {}}


def environment(monkeypatch, folder: Path, mode: str = "") -> Path:
    """The fake on the PATH alone (no real wrangler, no npx), its folder and mode in the environment."""
    from pyarchinit_photogrammetry.io import site_publish

    bin_dir = install(folder)
    monkeypatch.setenv("PATH", str(bin_dir))
    monkeypatch.setenv("FAKE_WRANGLER_DIR", str(folder))
    monkeypatch.setenv("FAKE_WRANGLER_MODE", mode)
    monkeypatch.delenv("PPG_WRANGLER", raising=False)
    monkeypatch.delenv("WRANGLER_CACHE_DIR", raising=False)
    monkeypatch.setattr(site_publish, "extra_dirs", lambda: [])
    monkeypatch.setattr(site_publish, "wrangler_cache_dir", lambda: folder / "wrangler-cache")
    monkeypatch.setattr(site_publish, "_home", lambda: folder / "home")  # never the user's home
    return bin_dir


def npx_environment(monkeypatch, folder: Path, mode: str = "") -> Path:
    """The fake reachable only as ``npx --no wrangler`` (wrangler itself on no PATH), as when it sits in the npx
    cache alone."""
    bin_dir = environment(monkeypatch, folder, mode)
    npx_dir = install(folder, "npx")
    monkeypatch.setenv("PATH", str(npx_dir))
    return npx_dir


def no_wrangler(monkeypatch, folder: Path) -> None:
    from pyarchinit_photogrammetry.io import site_publish

    empty = folder / "empty_bin"
    empty.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("PATH", str(empty))
    monkeypatch.delenv("PPG_WRANGLER", raising=False)
    monkeypatch.setattr(site_publish, "extra_dirs", lambda: [])


def make_site(folder: Path, frame: str = "local", data_files: dict | None = None, title: str = "Prova") -> Path:
    """A synthetic site folder as ``ppg web build`` writes it: page, manifest, viewer, data (``{name: size}``,
    sparse files; default a small orthophoto and units)."""
    folder.mkdir(parents=True, exist_ok=True)
    data_files = {"ortho.tif": 2000, "units.geojson": 300} if data_files is None else data_files
    layers = [{"id": Path(n).stem, "url": f"data/{n}"} for n in data_files]
    manifest = {"format": "ppg-site", "version": 1, "frame": frame, "title": title,
                "chunks": [{"key": "0", "layers": layers, "report": "data/report.html"}]}
    (folder / "site.json").write_text(json.dumps(manifest), encoding="utf-8")
    (folder / "index.html").write_text(
        "<!doctype html><meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'self'; script-src 'self'; "
        "img-src 'self' blob: data:; object-src 'none'\"><title>Prova</title>", encoding="utf-8")
    (folder / "app").mkdir(exist_ok=True)
    (folder / "app" / "main.js").write_text("export const a = 1;\n", encoding="utf-8")
    data = folder / "data"
    data.mkdir(exist_ok=True)
    for i, (name, size) in enumerate(data_files.items()):
        path = data / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "wb") as fh:
            fh.write(bytes([i + 1]) * min(size, 64))
            fh.truncate(size)  # sparse: no disk used for the large ones
    return folder


__all__ = ["install", "calls", "cloud", "environment", "npx_environment", "no_wrangler", "make_site", "SECRET", "ACCOUNT", "EMAIL",
           "R2_DEV"]

if os.environ.get("_FAKE_WRANGLER_SELFTEST"):  # pragma: no cover
    print(SCRIPT)
