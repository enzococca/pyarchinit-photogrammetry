"""Publishing a site folder on Cloudflare (``io/site_publish``, ``ppg web publish cloudflare``): the plan on synthetic
sites that fit the free plans and that exceed each limit, the privacy gate, the commands run on a fake wrangler
(logged in, not logged in, a failure, a file too large), no token kept. No network, no Cloudflare account."""
from __future__ import annotations

import json
import os
import shutil
import time
from pathlib import Path

import pytest
from PIL import Image

from pyarchinit_photogrammetry.io import site_publish as sp

import wrangler_fake as fake

MiB = 1024 * 1024


@pytest.fixture
def wr(tmp_path, monkeypatch):
    """The fake wrangler on the PATH, logged in: its folder."""
    home = tmp_path / "fake"
    home.mkdir()
    fake.environment(monkeypatch, home)
    return home


def _mode(monkeypatch, mode):
    monkeypatch.setenv("FAKE_WRANGLER_MODE", mode)


def _no_secret(text: str) -> None:
    assert fake.SECRET not in text
    assert fake.ACCOUNT not in text
    assert fake.EMAIL not in text


# --------------------------------------------------------------------------------------------------- the plan
def test_a_small_site_goes_to_pages_alone(tmp_path):
    folder = fake.make_site(tmp_path / "sito")
    (folder / ".DS_Store").write_bytes(b"x")
    p = sp.plan(folder, "scavo-prova")
    assert p.ok and p.data == "pages" and not p.r2_files
    names = {e.path for e in p.pages_files}
    assert {"index.html", "site.json", "app/main.js", "data/ortho.tif"} <= names
    assert ".DS_Store" not in names
    assert all(lim.ok for lim in p.limits)
    assert {lim.key for lim in p.limits} == {"pages_files", "pages_file_bytes"}
    text = "\n".join(p.lines())
    assert "scavo-prova" in text and "local frame" in text and "OVER" not in text


def test_a_file_above_25_mib_sends_the_data_to_r2(tmp_path):
    folder = fake.make_site(tmp_path / "sito", data_files={"ortho.tif": 26 * MiB, "dem.tif": 1000})
    p = sp.plan(folder, "scavo")
    assert p.data == "r2" and not p.ok
    assert any("name a bucket" in x for x in p.problems)
    p = sp.plan(folder, "scavo", bucket="scavo-dati")
    assert p.ok, p.problems
    assert {e.path for e in p.r2_files} == {"data/ortho.tif", "data/dem.tif"}
    assert all(not e.path.startswith("data/") for e in p.pages_files)
    assert sorted(p.upload) == ["data/dem.tif", "data/ortho.tif"]
    keys = {lim.key: lim for lim in p.limits}
    assert keys["r2_storage"].ok and keys["r2_class_a"].ok and keys["r2_put_bytes"].ok
    assert any("r2.dev" in w for w in p.warnings) and any("subscription" in w for w in p.warnings)
    assert any("bucket scavo-dati" in x for x in p.public)


def test_attachments_follow_the_data_to_r2(tmp_path):
    """An attachment is never kept on Pages with the text the viewer reads whole, even a small JSON one: the page
    links every attachment at the data store, so it must be there (data/media/ and data/<n>/media/)."""
    entries = [sp.Entry("data/records.json", 10), sp.Entry("data/media/1.json", 10),
               sp.Entry("data/2/media/3.geojson", 10), sp.Entry("data/2/paradata.json", 10)]
    assert [e.path for e in sp.stays_on_pages(entries, 100)] == ["data/records.json", "data/2/paradata.json"]
    folder = fake.make_site(tmp_path / "sito", data_files={"ortho.tif": 26 * MiB, "media/1.json": 100})
    p = sp.plan(folder, "scavo", bucket="scavo-dati")
    assert "data/media/1.json" in {e.path for e in p.r2_files}
    assert "data/media/1.json" not in {e.path for e in p.pages_files}


def test_forcing_pages_with_a_large_file_is_refused(tmp_path):
    folder = fake.make_site(tmp_path / "sito", data_files={"ortho.tif": 26 * MiB})
    p = sp.plan(folder, "scavo", data="pages")
    assert not p.ok and any("25 MiB" in x and "data/ortho.tif" in x for x in p.problems)
    assert not {lim.key: lim for lim in p.limits}["pages_file_bytes"].ok


def test_too_many_files_for_pages(tmp_path, monkeypatch):
    monkeypatch.setattr(sp, "PAGES_FREE_FILES", 6)
    folder = fake.make_site(tmp_path / "sito", data_files={f"tiles/{i}.glb": 10 for i in range(8)})
    p = sp.plan(folder, "scavo", data="pages")
    assert not p.ok and any("Free plan" in x for x in p.problems)
    p = sp.plan(folder, "scavo", bucket="scavo-dati")  # auto: data to R2, the page fits
    assert p.data == "r2" and p.ok and len(p.pages_files) <= 6


def test_videos_go_to_the_bucket(tmp_path):
    """A video needs a host that answers a range of bytes (Safari): with a bucket the data go there, however small;
    without one the plan says it. The policy of the page lets it play from the bucket: nothing but ``default-src``
    speaks of it, so no ``media-src`` may be there that leaves the bucket out."""
    from pyarchinit_photogrammetry.io.site import _TYPES

    folder = fake.make_site(tmp_path / "sito", data_files={"ortho.tif": 2000, "media/1.mp4": 4000})
    p = sp.plan(folder, "scavo")
    assert p.data == "pages" and p.ok and [c for c in p.codes if c[1] == "pages_video"], p.codes
    assert any("Safari" in w for w in p.warnings)
    p = sp.plan(folder, "scavo", bucket="scavo-dati")
    assert p.data == "r2" and "data/media/1.mp4" in {e.path for e in p.r2_files}
    assert not any("Safari" in w for w in p.warnings)
    p = sp.plan(fake.make_site(tmp_path / "altro"), "scavo", bucket="scavo-dati")
    assert p.data == "pages" and not any("Safari" in w for w in p.warnings)
    page = (Path(sp.__file__).parents[1] / "web" / "index.html").read_text(encoding="utf-8")
    out = sp._page_with_origin(page, "https://dati.example.org")
    policy = out.split('http-equiv="Content-Security-Policy" content="')[1].split('"')[0]
    parts = {d.split()[0]: d.split()[1:] for d in policy.split(";") if d.strip()}
    assert "https://dati.example.org" in parts["default-src"] and "media-src" not in parts
    for ext in sp.VIDEO_TYPES + (".pdf",):
        assert sp.content_type("data/media/1" + ext) == _TYPES[ext] != "application/octet-stream"


def test_the_bucket_is_not_forgotten(tmp_path, wr):
    """The one video taken out, the data stay on R2 while files are recorded there: what is no longer in the site is
    removed from the bucket. Sent elsewhere by choice, the plan says how many files stay public in which bucket."""
    folder = fake.make_site(tmp_path / "sito", data_files={"ortho.tif": 2000, "media/1.mp4": 4000})
    sp.publish(sp.plan(folder, "scavo", bucket="scavo-dati"), public=True)
    (folder / "data" / "media" / "1.mp4").unlink()

    def left(p):
        return [c for c in p.codes if c[1] == "bucket_left"]

    p = sp.plan(folder, "scavo", bucket="scavo-dati")
    assert p.data == "r2" and p.remove == ["data/media/1.mp4"] and not left(p)
    count = len(sp.read_state(folder)["cloudflare"]["objects"])
    for options in ({"bucket": "scavo-dati", "data": "pages"}, {}, {"bucket": "altro", "data": "r2"},
                    {"bucket": "altro"}):
        p = sp.plan(folder, "scavo", **options)
        assert p.ok and len(left(p)) == 1, options
        said = next(w for w in p.warnings if "scavo-dati" in w and "public" in w)
        assert str(count) in said
        assert p.data == options.get("data", "pages")
    sp.publish(sp.plan(folder, "scavo", bucket="scavo-dati"), public=True)
    assert "data/media/1.mp4" not in sp.read_state(folder)["cloudflare"]["objects"]
    assert not left(sp.plan(fake.make_site(tmp_path / "altro"), "scavo", bucket="scavo-dati"))


def test_a_file_above_what_wrangler_sends_to_r2(tmp_path, monkeypatch):
    monkeypatch.setattr(sp, "R2_PUT_BYTES", 5000)
    folder = fake.make_site(tmp_path / "sito", data_files={"cloud.copc.laz": 6000})
    p = sp.plan(folder, "scavo", bucket="scavo-dati", data="r2")
    assert not p.ok and any("rclone" in x for x in p.problems)
    assert not {lim.key: lim for lim in p.limits}["r2_put_bytes"].ok


def test_beyond_the_free_storage_of_r2_is_said(tmp_path, monkeypatch):
    monkeypatch.setattr(sp, "R2_FREE_STORAGE", 1000)
    folder = fake.make_site(tmp_path / "sito", data_files={"ortho.tif": 3000})
    p = sp.plan(folder, "scavo", bucket="scavo-dati", data="r2")
    assert p.ok  # billed, not refused: said
    assert not {lim.key: lim for lim in p.limits}["r2_storage"].ok
    assert any("billed" in w for w in p.warnings)


@pytest.mark.parametrize("project,bucket,url,word", [
    ("Scavo Prova", "ok-bucket", None, "Pages project"),
    ("-scavo", "ok-bucket", None, "Pages project"),
    ("scavo", "B", None, "bucket"),
    ("scavo", "ok-bucket", "http://dati.example.org", "https://"),
])
def test_names_and_addresses_are_checked(tmp_path, project, bucket, url, word):
    folder = fake.make_site(tmp_path / "sito")
    p = sp.plan(folder, project, bucket=bucket, data="r2", data_url=url)
    assert not p.ok and any(word in x for x in p.problems)


def test_a_folder_that_is_not_a_site(tmp_path):
    (tmp_path / "x").mkdir()
    p = sp.plan(tmp_path / "x", "scavo")
    assert not p.ok and "not a site" in p.problems[0]


def test_true_coordinates_are_said(tmp_path):
    p = sp.plan(fake.make_site(tmp_path / "sito", frame="crs"), "scavo")
    assert p.frame == "crs"
    assert any("TRUE coordinates" in w for w in p.warnings)
    assert any("true coordinates" in x for x in p.public)


def test_a_frame_not_written_counts_as_true_coordinates(tmp_path):
    folder = fake.make_site(tmp_path / "sito")
    data = json.loads((folder / "site.json").read_text())
    data.pop("frame")
    (folder / "site.json").write_text(json.dumps(data))
    assert sp.site_frame(folder) == "crs"


def _with_records(folder: Path, counts=(2,), people=True) -> Path:
    """The manifest of a site built with unit records: ``records`` per chunk, ``people`` at the top."""
    data = json.loads((folder / "site.json").read_text())
    chunks = data["chunks"]
    while len(chunks) < len(counts):
        chunks.append({"key": str(len(chunks)), "layers": []})
    for i, (chunk, n) in enumerate(zip(chunks, counts)):
        if n is not None:
            (folder / "data" / f"records{i}.json").write_text("{}")
            chunk["records"] = {"url": f"data/records{i}.json", "count": n}
    data["people"] = people
    (folder / "site.json").write_text(json.dumps(data))
    return folder


def test_plan_says_records_and_people(tmp_path):
    folder = _with_records(fake.make_site(tmp_path / "sito"), counts=(2,), people=True)
    p = sp.plan(folder, "scavo")
    assert p.ok and p.records == 2 and p.people
    assert any("the records of 2 stratigraphic units, their texts included; names typed in a text are not looked "
               "for" in x for x in p.public)
    assert any("the names of people of the records and drawings (who recorded, directed, drew)" in x
               for x in p.public)


def test_plan_counts_records_of_every_chunk_and_people_only_when_true(tmp_path):
    folder = _with_records(fake.make_site(tmp_path / "sito"), counts=(2, None, 3), people="yes")
    p = sp.plan(folder, "scavo")
    assert p.records == 5 and not p.people
    assert not any("names of people" in x for x in p.public)
    bare = sp.plan(fake.make_site(tmp_path / "nudo"), "scavo")
    assert bare.records == 0 and not bare.people
    assert not any("records" in x or "names of people" in x for x in bare.public)


def test_default_project_name():
    assert sp.default_project("Scavo è Tell 2024_sito_web") == "scavo-e-tell-2024-sito-web"
    assert sp.default_project("___") == "rilievo"


# --------------------------------------------------------------------------------------------------- the gate
def test_no_publication_without_consent(tmp_path, wr):
    p = sp.plan(fake.make_site(tmp_path / "sito"), "scavo")
    with pytest.raises(sp.ConsentError):
        sp.publish(p)
    assert fake.calls(wr) == []  # wrangler never run
    sp.check_consent("local", True, False)


def test_true_coordinates_need_their_own_consent(tmp_path, wr):
    p = sp.plan(fake.make_site(tmp_path / "sito", frame="crs"), "scavo")
    with pytest.raises(sp.ConsentError, match="TRUE coordinates"):
        sp.publish(p, public=True)
    assert fake.calls(wr) == []
    sp.publish(p, public=True, coordinates=True)
    assert fake.cloud(wr)["projects"]["scavo"]["deployments"]


def test_a_plan_with_problems_is_not_carried_out(tmp_path, wr):
    p = sp.plan(fake.make_site(tmp_path / "sito", data_files={"ortho.tif": 26 * MiB}), "scavo", data="pages")
    with pytest.raises(ValueError):
        sp.publish(p, public=True)
    assert fake.calls(wr) == []


# --------------------------------------------------------------------------------------------------- wrangler
def test_wrangler_missing(tmp_path, monkeypatch):
    fake.no_wrangler(monkeypatch, tmp_path)
    assert sp.find_wrangler() is None
    w = sp.Wrangler()
    assert w.status().state == "missing"
    p = sp.plan(fake.make_site(tmp_path / "sito"), "scavo")
    with pytest.raises(sp.WranglerMissing, match="npm install -g wrangler"):
        sp.publish(p, public=True, wrangler=w)


def test_npx_is_used_without_installing(tmp_path, monkeypatch):
    fake.no_wrangler(monkeypatch, tmp_path)
    if os.name == "nt":
        npx = tmp_path / "empty_bin" / "npx.cmd"
        npx.write_text("@exit /b 1\r\n")
    else:
        npx = tmp_path / "empty_bin" / "npx"
        npx.write_text("#!/bin/sh\nexit 1\n")
        npx.chmod(0o755)
    got = sp.find_wrangler()
    assert [Path(got[0]), *got[1:]] == [npx, "--no", "--", "wrangler"]  # as paths: Windows gives the extension in capitals


def test_not_logged_in(tmp_path, wr, monkeypatch):
    _mode(monkeypatch, "logged_out")
    st = sp.Wrangler().status()
    assert st.state == "logged_out" and "wrangler login" in st.text
    p = sp.plan(fake.make_site(tmp_path / "sito"), "scavo")
    with pytest.raises(sp.NotLoggedIn):
        sp.publish(p, public=True)
    assert [c for c in fake.calls(wr) if c[:1] == ["pages"]] == []  # nothing sent


# --------------------------------------------------------------------------------------------- the cache of wrangler
def test_wrangler_gets_a_writable_cache_folder(wr):
    w = sp.Wrangler()
    w.run(["--version"], keep=False)
    given = (wr / "cache_dir").read_text(encoding="utf-8")
    assert given == w.env["WRANGLER_CACHE_DIR"] == str(wr / "wrangler-cache")
    assert Path(given).is_dir() and os.access(given, os.W_OK)


def test_a_cache_folder_set_by_the_user_is_kept(tmp_path, wr, monkeypatch):
    mine = tmp_path / "mine"
    monkeypatch.setenv("WRANGLER_CACHE_DIR", str(mine))
    sp.Wrangler().run(["--version"], keep=False)
    assert (wr / "cache_dir").read_text(encoding="utf-8") == str(mine)
    assert not (wr / "wrangler-cache").exists()


def test_a_cache_folder_that_cannot_be_made_is_left_unset(tmp_path, wr, monkeypatch):
    blocker = tmp_path / "a_file"
    blocker.write_text("x")
    monkeypatch.setattr(sp, "wrangler_cache_dir", lambda: blocker / "cache")
    assert "WRANGLER_CACHE_DIR" not in sp.Wrangler().env


def test_the_head_of_an_error_of_wrangler_is_kept(tmp_path, wr, monkeypatch):
    _mode(monkeypatch, "cache_error")
    with pytest.raises(sp.WranglerFailed) as err:
        sp.Wrangler().run(["pages", "project", "list", "--json"], check=True)
    text = str(err.value)
    assert "[ERROR] A file or directory could not be found." in text
    assert "Missing file or directory: /.wrangler/cache" in text
    assert "\x1b" not in text and "wrangler 4.51.0" not in text and "line 14" not in text
    with pytest.raises(sp.WranglerFailed, match="Missing file or directory: /.wrangler/cache"):
        sp.publish(sp.plan(fake.make_site(tmp_path / "sito"), "scavo"), public=True)
    assert sp._last_lines("a\nb\nc", 2) == "b | c"


def test_a_wrangler_folder_in_the_home_that_hides_the_login(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    assert sp.legacy_folder(home) is None and sp.legacy_folder_hint(home) == ""
    (home / ".wrangler" / "cache").mkdir(parents=True)
    (home / ".wrangler" / "logs").mkdir()
    assert sp.legacy_folder(home) == home / ".wrangler"
    assert str(home / ".wrangler") in sp.legacy_folder_hint(home) and "delete it" in sp.legacy_folder_hint(home)
    (home / ".wrangler" / "config").mkdir()  # a real configuration folder: not the case
    assert sp.legacy_folder(home) is None


def test_not_logged_in_names_the_wrangler_folder_of_the_home(tmp_path, wr, monkeypatch):
    _mode(monkeypatch, "logged_out")
    st = sp.Wrangler().status()
    assert st.legacy_folder == "" and "delete it" not in st.text
    legacy = tmp_path / "fake" / "home" / ".wrangler"
    (legacy / "cache").mkdir(parents=True)
    st = sp.Wrangler().status()
    assert st.state == "logged_out" and st.legacy_folder == str(legacy) and str(legacy) in st.text
    with pytest.raises(sp.NotLoggedIn, match="delete it"):
        sp.publish(sp.plan(fake.make_site(tmp_path / "sito"), "scavo"), public=True)
    assert "delete it" in sp._failure_text("X [ERROR] Not logged in.")
    assert "delete it" not in sp._failure_text("X [ERROR] something else")


def test_a_wrangler_that_hands_pages_to_workers(tmp_path, wr, monkeypatch):
    """wrangler 4.173 hands ``pages project create`` to Workers, which fails on a folder without a page: the project is
    made on Pages again with ``--force``, as wrangler itself says; a wrangler that does not hand it over never gets
    the flag (older ones refuse an unknown one)."""
    _mode(monkeypatch, "delegating")
    result = sp.publish(sp.plan(fake.make_site(tmp_path / "sito"), "scavo"), public=True)
    assert result.address == "https://scavo.pages.dev"
    creates = [c for c in fake.calls(wr) if c[:3] == ["pages", "project", "create"]]
    assert creates == [["pages", "project", "create", "scavo", "--production-branch", "main"],
                       ["pages", "project", "create", "scavo", "--production-branch", "main", "--force"]]


def test_wrangler_handing_the_project_to_workers_with_success_stops(tmp_path, wr, monkeypatch):
    """A hand-over that succeeds made a Worker, not a Pages project: the publication stops and says what to do."""
    _mode(monkeypatch, "delegating_ok")
    with pytest.raises(sp.WranglerFailed, match="--force"):
        sp.publish(sp.plan(fake.make_site(tmp_path / "sito"), "scavo"), public=True)
    assert not [c for c in fake.calls(wr) if c[:2] == ["pages", "deploy"]]


def test_wrangler_is_not_told_that_an_agent_runs_it(monkeypatch):
    """wrangler 4.173 hands Pages to Workers when it reads that an AI agent runs it: the program is what runs it."""
    env = {"PATH": "/usr/bin", "CLAUDECODE": "1", "CURSOR_TRACE_ID": "x", "OPENCODE_SERVER": "y", "HOME": "/h"}
    w = sp.Wrangler(command=["/usr/bin/true"], env=env)
    assert not {"CLAUDECODE", "CURSOR_TRACE_ID", "OPENCODE_SERVER"} & set(w.env) and w.env["HOME"] == "/h"


def test_an_old_wrangler_without_json(tmp_path, wr, monkeypatch):
    _mode(monkeypatch, "old")
    assert sp.Wrangler().status().state == "ready"
    _mode(monkeypatch, "old,logged_out")
    assert sp.Wrangler().status().state == "logged_out"


def test_publish_on_pages_alone(tmp_path, wr):
    folder = fake.make_site(tmp_path / "sito")
    before = {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}
    w = sp.Wrangler()
    result = sp.publish(sp.plan(folder, "scavo"), public=True, wrangler=w)
    assert result.address == "https://scavo.pages.dev" and result.data == "pages" and result.data_address is None
    calls = fake.calls(wr)
    assert calls[0] == ["--version"] and calls[1] == ["whoami", "--json"]
    assert ["pages", "project", "list", "--json"] in calls
    assert ["pages", "project", "create", "scavo", "--production-branch", "main"] in calls
    deploy = calls[-1]
    assert deploy[:2] == ["pages", "deploy"] and deploy[3:] == ["--project-name", "scavo", "--branch", "main",
                                                                  "--commit-dirty=true"]
    assert not any(c[0] == "r2" for c in calls)
    sent = fake.cloud(wr)["projects"]["scavo"]["deployments"][-1]
    assert "data/ortho.tif" in sent["files"] and "_headers" in sent["files"]
    assert not any(f.startswith(".") for f in sent["files"])
    assert sent["manifest"]["chunks"][0]["layers"][0]["url"] == "data/ortho.tif"  # Pages alone: as built
    # the folder as it was built (one state file added) and no staging left beside it
    after = {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}
    assert {k: v for k, v in after.items() if k != sp.STATE} == before
    assert not [p for p in folder.parent.iterdir() if p.name.startswith(".sito.publish")]
    _no_secret("\n".join(w.transcript))
    _no_secret(json.dumps(result.record()))


def test_a_name_taken_gives_another_address(tmp_path, wr, monkeypatch):
    _mode(monkeypatch, "taken")
    result = sp.publish(sp.plan(fake.make_site(tmp_path / "sito"), "scavo"), public=True)
    assert result.address == "https://scavo-7xq.pages.dev"


def test_publish_with_the_data_in_r2_and_again(tmp_path, wr):
    folder = fake.make_site(tmp_path / "sito", data_files={"ortho.tif": 26 * MiB, "dem.tif": 300,
                                                           "model/tileset.json": 200})
    manifest_before = (folder / "site.json").read_text()
    w = sp.Wrangler()
    p = sp.plan(folder, "scavo", bucket="scavo-dati")
    result = sp.publish(p, public=True, wrangler=w)
    assert result.data == "r2" and result.data_address == fake.R2_DEV and result.sent == 3
    cloud = fake.cloud(wr)
    bucket = cloud["buckets"]["scavo-dati"]
    assert bucket["dev_url"] is True
    assert bucket["objects"]["data/ortho.tif"]["type"] == "image/tiff"
    assert bucket["objects"]["data/dem.tif"]["type"] == "image/tiff"
    assert bucket["objects"]["data/ortho.tif"]["cache"] == sp.CACHE_DATA
    rule = bucket["cors"]["rules"][0]
    assert rule["allowed"]["origins"] == ["https://scavo.pages.dev"]
    assert "Range" in rule["allowed"]["headers"] and set(rule["allowed"]["methods"]) == {"GET", "HEAD"}
    assert "Content-Range" in rule["exposeHeaders"]
    deployed = cloud["projects"]["scavo"]["deployments"][-1]
    assert not any(f.startswith("data/") for f in deployed["files"])
    layers = deployed["manifest"]["chunks"][0]["layers"]
    assert layers[0]["url"] == f"{fake.R2_DEV}/data/ortho.tif"
    assert deployed["manifest"]["chunks"][0]["report"] == f"{fake.R2_DEV}/data/report.html"
    assert deployed["manifest"]["data_base"] == fake.R2_DEV
    assert f"default-src 'self' {fake.R2_DEV}" in deployed["page"]
    assert f"img-src 'self' {fake.R2_DEV}" in deployed["page"] and "script-src 'self';" in deployed["page"]
    assert (folder / "site.json").read_text() == manifest_before  # the local folder as built
    calls = fake.calls(wr)
    assert ["r2", "bucket", "info", "scavo-dati"] in calls and ["r2", "bucket", "create", "scavo-dati"] in calls
    put = next(c for c in calls if c[:3] == ["r2", "object", "put"])
    assert put[3].startswith("scavo-dati/data/") and "--remote" in put and "--content-type" in put
    assert ["r2", "bucket", "dev-url", "enable", "scavo-dati", "-y"] in calls
    cors = next(c for c in calls if c[:4] == ["r2", "bucket", "cors", "set"])
    assert cors[5] == "--file" and cors[-1] == "-y"
    text = "\n".join(w.transcript)
    _no_secret(text)
    assert "[hidden]" in text and fake.R2_DEV in text

    # again: only what changed is sent, what is gone is deleted
    (folder / "data" / "dem.tif").write_bytes(b"II*\0 changed")
    (folder / "data" / "model" / "tileset.json").unlink()
    p2 = sp.plan(folder, "scavo", bucket="scavo-dati")
    assert p2.upload == ["data/dem.tif"] and p2.remove == ["data/model/tileset.json"]
    assert "data/ortho.tif" in p2.unchanged
    n = len(fake.calls(wr))
    again = sp.publish(p2, public=True)
    new_calls = fake.calls(wr)[n:]
    assert again.sent == 1 and again.removed == 1
    assert [c[3] for c in new_calls if c[:3] == ["r2", "object", "put"]] == ["scavo-dati/data/dem.tif"]
    assert ["r2", "object", "delete", "scavo-dati/data/model/tileset.json", "--remote"] in new_calls
    assert ["r2", "bucket", "create", "scavo-dati"] not in new_calls
    assert ["pages", "project", "create", "scavo", "--production-branch", "main"] not in new_calls
    assert "data/model/tileset.json" not in fake.cloud(wr)["buckets"]["scavo-dati"]["objects"]


def test_the_text_data_stay_on_pages_when_the_data_go_to_r2(tmp_path, wr):
    """The data the viewer reads whole (GeoJSON, JSON of records and tables) stay on Pages, which compresses them and
    does not limit the rate of their requests; the rasters read by ranges, the 3D tiles (the tileset with its tiles)
    and a text file above the limit of Pages go to R2. ``site.json`` points to each where it is."""
    folder = fake.make_site(tmp_path / "sito", data_files={
        "ortho.tif": 26 * MiB, "units.geojson": 300, "records.json": 200, "plugins/x/catalogo.json": 150,
        "model/tileset.json": 200, "model/0.glb": 100, "huge.geojson": 26 * MiB})
    p = sp.plan(folder, "scavo", bucket="scavo-dati")
    assert p.ok and p.data == "r2", p.problems
    assert {e.path for e in p.r2_files} == {"data/ortho.tif", "data/model/tileset.json", "data/model/0.glb",
                                            "data/huge.geojson"}
    pages = {e.path for e in p.pages_files}
    assert {"data/units.geojson", "data/records.json", "data/plugins/x/catalogo.json", "site.json"} <= pages
    result = sp.publish(p, public=True)
    assert result.sent == 4
    cloud = fake.cloud(wr)
    assert set(cloud["buckets"]["scavo-dati"]["objects"]) == {e.path for e in p.r2_files}
    deployed = cloud["projects"]["scavo"]["deployments"][-1]
    assert {"data/units.geojson", "data/records.json", "data/plugins/x/catalogo.json"} <= set(deployed["files"])
    assert not {"data/ortho.tif", "data/model/tileset.json", "data/huge.geojson"} & set(deployed["files"])
    urls = {Path(x["url"]).name: x["url"] for x in deployed["manifest"]["chunks"][0]["layers"]}
    assert urls["units.geojson"] == "data/units.geojson" and urls["records.json"] == "data/records.json"
    assert urls["ortho.tif"] == f"{fake.R2_DEV}/data/ortho.tif"
    assert urls["tileset.json"] == f"{fake.R2_DEV}/data/model/tileset.json"
    assert urls["huge.geojson"] == f"{fake.R2_DEV}/data/huge.geojson"
    assert set(sp.read_state(folder)["cloudflare"]["objects"]) == {e.path for e in p.r2_files}


def test_a_file_that_moves_from_r2_to_pages_leaves_the_bucket(tmp_path, wr):
    """A site published before the text data stayed on Pages: its GeoJSON is in the bucket and in the record of
    what was sent. Published again, it goes to Pages and is deleted from the bucket and from the record."""
    folder = fake.make_site(tmp_path / "sito", data_files={"ortho.tif": 26 * MiB, "units.geojson": 300})
    sp.publish(sp.plan(folder, "scavo", bucket="scavo-dati"), public=True)
    state = sp.read_state(folder)
    state["cloudflare"]["objects"]["data/units.geojson"] = "f" * 64  # as an earlier version sent it
    (folder / sp.STATE).write_text(json.dumps(state), encoding="utf-8")
    cloud = fake.cloud(wr)
    cloud["buckets"]["scavo-dati"]["objects"]["data/units.geojson"] = {"type": "application/geo+json",
                                                                      "cache": sp.CACHE_DATA}
    (wr / "cloud.json").write_text(json.dumps(cloud))
    p = sp.plan(folder, "scavo", bucket="scavo-dati")
    assert p.remove == ["data/units.geojson"] and p.unchanged == ["data/ortho.tif"] and not p.upload
    n = len(fake.calls(wr))
    again = sp.publish(p, public=True)
    assert again.removed == 1 and again.sent == 0 and again.unchanged == 1
    assert ["r2", "object", "delete", "scavo-dati/data/units.geojson", "--remote"] in fake.calls(wr)[n:]
    cloud = fake.cloud(wr)
    assert set(cloud["buckets"]["scavo-dati"]["objects"]) == {"data/ortho.tif"}
    assert "data/units.geojson" in cloud["projects"]["scavo"]["deployments"][-1]["files"]
    assert set(sp.read_state(folder)["cloudflare"]["objects"]) == {"data/ortho.tif"}
    rule = cloud["buckets"]["scavo-dati"]["cors"]["rules"][0]
    assert rule["allowed"]["origins"] == ["https://scavo.pages.dev"]


def _moved_to_pages(tmp_path, wr):
    """A site published with its GeoJSON in the bucket (as before the text data stayed on Pages): its folder."""
    folder = fake.make_site(tmp_path / "sito", data_files={"ortho.tif": 26 * MiB, "units.geojson": 300})
    sp.publish(sp.plan(folder, "scavo", bucket="scavo-dati"), public=True)
    state = sp.read_state(folder)
    state["cloudflare"]["objects"]["data/units.geojson"] = "f" * 64
    (folder / sp.STATE).write_text(json.dumps(state), encoding="utf-8")
    cloud = fake.cloud(wr)
    cloud["buckets"]["scavo-dati"]["objects"]["data/units.geojson"] = {"type": "application/geo+json",
                                                                      "cache": sp.CACHE_DATA}
    (wr / "cloud.json").write_text(json.dumps(cloud))
    return folder


def test_files_leave_the_bucket_only_after_the_page_is_deployed(tmp_path, wr, monkeypatch):
    """The live site.json points to the bucket until the new one is deployed: a file that moves to Pages is deleted
    from the bucket only after a deploy that succeeded; a failed deploy leaves it there and in the record."""
    folder = _moved_to_pages(tmp_path, wr)
    _mode(monkeypatch, "fail_deploy")
    with pytest.raises(sp.WranglerFailed):
        sp.publish(sp.plan(folder, "scavo", bucket="scavo-dati"), public=True)
    assert "data/units.geojson" in fake.cloud(wr)["buckets"]["scavo-dati"]["objects"]
    assert "data/units.geojson" in sp.read_state(folder)["cloudflare"]["objects"]
    _mode(monkeypatch, "")
    n = len(fake.calls(wr))
    again = sp.publish(sp.plan(folder, "scavo", bucket="scavo-dati"), public=True)
    calls = fake.calls(wr)[n:]
    deploy = next(i for i, c in enumerate(calls) if c[:2] == ["pages", "deploy"])
    delete = calls.index(["r2", "object", "delete", "scavo-dati/data/units.geojson", "--remote"])
    assert deploy < delete and again.removed == 1
    assert "data/units.geojson" not in fake.cloud(wr)["buckets"]["scavo-dati"]["objects"]
    assert "data/units.geojson" not in sp.read_state(folder)["cloudflare"]["objects"]


def test_an_object_that_will_not_delete_stays_in_the_record(tmp_path, wr, monkeypatch):
    """A deletion that fails leaves the key in the record (the next publication, or removing the site, tries it
    again) and is said; one already gone from the bucket is dropped."""
    folder = _moved_to_pages(tmp_path, wr)
    _mode(monkeypatch, "fail_object_delete")
    monkeypatch.setenv("FAKE_WRANGLER_FAIL_KEY", "units")
    result = sp.publish(sp.plan(folder, "scavo", bucket="scavo-dati"), public=True)
    assert result.removed == 0
    assert "data/units.geojson" in sp.read_state(folder)["cloudflare"]["objects"]
    assert any("data/units.geojson" in x for x in result.unread)
    _no_secret("\n".join(result.unread + result.unread_output))
    _mode(monkeypatch, "")
    cloud = fake.cloud(wr)
    del cloud["buckets"]["scavo-dati"]["objects"]["data/units.geojson"]  # gone meanwhile, in the dashboard
    (wr / "cloud.json").write_text(json.dumps(cloud))
    monkeypatch.setenv("FAKE_WRANGLER_MODE", "gone_object")
    result = sp.publish(sp.plan(folder, "scavo", bucket="scavo-dati"), public=True)
    assert "data/units.geojson" not in sp.read_state(folder)["cloudflare"]["objects"] and not result.unread


def test_the_text_kept_on_pages_leaves_room_for_the_headers(tmp_path, monkeypatch):
    """The files of Pages count the ``_headers`` the publication adds: the text data kept there stop one file
    short of the limit."""
    monkeypatch.setattr(sp, "PAGES_FREE_FILES", 6)  # site.json, index.html, app/main.js, _headers and two more
    folder = fake.make_site(tmp_path / "sito", data_files={"ortho.tif": 26 * MiB, "a.geojson": 10, "b.geojson": 10,
                                                           "c.geojson": 10})
    p = sp.plan(folder, "scavo", bucket="scavo-dati")
    kept = [e.path for e in p.pages_files if e.path.startswith("data/")]
    assert p.ok and len(kept) == 2 and len(p.pages_files) + 1 <= 6, (kept, p.problems)


@pytest.mark.parametrize("url,ok", [
    ("https://dati.example.org", True), ("https://dati.example.org:8443/rilievo/2026", True),
    ("http://dati.example.org", False), ("https://user@dati.example.org", False),
    ("https://dati.example.org/a'b", False), ("https://dati.example.org/a\"b", False),
    ("https://dati.example.org/a?b=1", False), ("javascript:alert(1)", False), ("https://dati.example.org/a<b", False),
])
def test_the_address_of_the_data_is_a_plain_https_address(tmp_path, url, ok):
    folder = fake.make_site(tmp_path / "sito")
    p = sp.plan(folder, "scavo", bucket="scavo-dati", data="r2", data_url=url)
    assert p.ok is ok and (ok or any("https://" in x for x in p.problems)), p.problems
    assert bool(sp.DATA_URL.match(url)) is ok


def test_a_bucket_deleted_meanwhile_gets_every_file_again(tmp_path, wr):
    folder = fake.make_site(tmp_path / "sito", data_files={"ortho.tif": 26 * MiB, "dem.tif": 300})
    first = sp.publish(sp.plan(folder, "scavo", bucket="scavo-dati"), public=True)
    assert first.sent == 2
    cloud = fake.cloud(wr)
    del cloud["buckets"]["scavo-dati"]  # deleted in the dashboard
    (wr / "cloud.json").write_text(json.dumps(cloud))
    p = sp.plan(folder, "scavo", bucket="scavo-dati")
    assert not p.upload and len(p.unchanged) == 2  # as the state file remembers it
    again = sp.publish(p, public=True)
    assert again.sent == 2 and again.unchanged == 0 and again.removed == 0
    assert set(fake.cloud(wr)["buckets"]["scavo-dati"]["objects"]) == {"data/ortho.tif", "data/dem.tif"}
    cf = sp.read_state(folder)["cloudflare"]
    assert set(cf["objects"]) == {"data/ortho.tif", "data/dem.tif"} and cf["bucket_created"] is True


def test_a_custom_domain_for_the_data(tmp_path, wr):
    folder = fake.make_site(tmp_path / "sito")
    p = sp.plan(folder, "scavo", bucket="scavo-dati", data="r2", data_url="https://dati.example.org/")
    result = sp.publish(p, public=True, origins=["https://scavo.example.org/x"])
    assert result.data_address == "https://dati.example.org"
    calls = fake.calls(wr)
    assert not any(c[:3] == ["r2", "bucket", "dev-url"] for c in calls)  # r2.dev left as it is
    rule = fake.cloud(wr)["buckets"]["scavo-dati"]["cors"]["rules"][0]
    assert rule["allowed"]["origins"] == ["https://scavo.example.org", "https://scavo.pages.dev"]


def test_a_file_too_large_for_wrangler(tmp_path, wr, monkeypatch):
    _mode(monkeypatch, "too_large")
    folder = fake.make_site(tmp_path / "sito", data_files={"a.tif": 100, "b.tif": 5000})
    w = sp.Wrangler()
    with pytest.raises(sp.WranglerFailed, match="300 MiB"):
        sp.publish(sp.plan(folder, "scavo", bucket="scavo-dati", data="r2"), public=True, wrangler=w)
    assert not any(c[:2] == ["pages", "deploy"] for c in fake.calls(wr))  # the page waits for its data
    state = sp.read_state(folder)
    assert list(state["cloudflare"]["objects"]) == ["data/a.tif"]  # what went is remembered
    assert "published" not in state
    _no_secret("\n".join(w.transcript))


def test_a_failed_deploy_says_the_message_without_secrets(tmp_path, wr, monkeypatch):
    _mode(monkeypatch, "fail_deploy")
    w = sp.Wrangler()
    with pytest.raises(sp.WranglerFailed) as err:
        sp.publish(sp.plan(fake.make_site(tmp_path / "sito"), "scavo"), public=True, wrangler=w)
    assert "Authentication error" in str(err.value)
    _no_secret(str(err.value))
    _no_secret(err.value.output)
    _no_secret("\n".join(w.transcript))
    assert not [p for p in (tmp_path).iterdir() if p.name.startswith(".sito.publish")]


def test_cancel_stops_wrangler(tmp_path, wr):
    from pyarchinit_photogrammetry.core.progress import Cancelled, Progress

    prog = Progress()
    prog.cancel()
    with pytest.raises(Cancelled):
        sp.publish(sp.plan(fake.make_site(tmp_path / "sito"), "scavo"), public=True, progress=prog)


def test_scrub():
    text = (f"token={fake.SECRET} Authorization: Bearer abc.def account {fake.ACCOUNT} {fake.EMAIL} "
            f"api_key: 1234 {fake.R2_DEV}/data/x.tif https://a1b2.scavo.pages.dev")
    out = sp.scrub(text)
    _no_secret(out)
    assert "abc.def" not in out and "1234" not in out
    assert f"{fake.R2_DEV}/data/x.tif" in out and "https://a1b2.scavo.pages.dev" in out


# --------------------------------------------------------------------------------------------------- the project
def test_the_address_is_kept_with_the_project_and_survives_a_build(tmp_path, wr):
    from pyarchinit_photogrammetry.core.document import Document
    from pyarchinit_photogrammetry.io import site

    doc = Document()
    doc.meta[site.META_KEY] = {"folder": str(tmp_path / "sito"), "when": "2026-11-14T10:00:00"}
    result = sp.publish(sp.plan(fake.make_site(tmp_path / "sito"), "scavo"), public=True)
    rec = sp.record_published(doc, result)
    assert rec["address"] == "https://scavo.pages.dev" and rec["project"] == "scavo"
    assert set(rec) == {"host", "address", "project", "data", "data_address", "bucket", "when", "frame"}
    _no_secret(json.dumps(doc.meta))
    assert sp.published_record(doc)["address"] == rec["address"] and not sp.stale_publication(doc)
    site.record_site(doc, tmp_path / "sito" / "site.json", {"frame": "local"}, {})  # built again later
    assert doc.meta[site.META_KEY]["published"] == rec
    doc.meta[site.META_KEY]["when"] = "2999-01-01T00:00:00"
    assert sp.stale_publication(doc)


# --------------------------------------------------------------------------------------------------- the command
def test_cli_dry_run_and_gate(tmp_path, wr, monkeypatch):
    from typer.testing import CliRunner

    from pyarchinit_photogrammetry.cli import app

    folder = fake.make_site(tmp_path / "sito", frame="crs")
    runner = CliRunner()
    r = runner.invoke(app, ["web", "publish", "cloudflare", str(folder), "--project", "scavo", "--dry-run"])
    assert r.exit_code == 0, r.output
    assert "dry run" in r.output and "Cloudflare Pages, project scavo" in r.output
    assert fake.calls(wr) == []  # nothing run
    r = runner.invoke(app, ["web", "publish", "cloudflare", str(folder), "--project", "scavo"])
    assert r.exit_code == 2 and "--yes-public" in r.output
    r = runner.invoke(app, ["web", "publish", "cloudflare", str(folder), "--project", "scavo", "--yes-public"])
    assert r.exit_code == 2 and "--yes-true-coordinates" in r.output
    assert fake.calls(wr) == []
    r = runner.invoke(app, ["web", "publish", "cloudflare", str(folder), "--project", "scavo", "--yes-public",
                            "--yes-true-coordinates"])
    assert r.exit_code == 0, r.output
    assert "published: https://scavo.pages.dev" in r.output
    _no_secret(r.output)


def test_cli_records_in_the_project(tmp_path, wr):
    from typer.testing import CliRunner

    from pyarchinit_photogrammetry.cli import app
    from pyarchinit_photogrammetry.core.document import Document

    project = tmp_path / "p.ppg"
    Document().save(project)
    folder = fake.make_site(tmp_path / "sito")
    r = CliRunner().invoke(app, ["web", "publish", "cloudflare", str(folder), "--yes-public", "--record",
                                 str(project)])
    assert r.exit_code == 0, r.output
    assert Document.open(project).meta["web_site"]["published"]["address"] == "https://sito.pages.dev"


def test_cli_without_wrangler(tmp_path, monkeypatch):
    from typer.testing import CliRunner

    from pyarchinit_photogrammetry.cli import app

    fake.no_wrangler(monkeypatch, tmp_path)
    folder = fake.make_site(tmp_path / "sito")
    r = CliRunner().invoke(app, ["web", "publish", "cloudflare", str(folder), "--yes-public"])
    assert r.exit_code == 1 and "npm install -g wrangler" in r.output


# --------------------------------------------------------------------------------------------------- addresses
def test_a_suffixed_subdomain_read_from_the_list_when_the_answers_say_none(tmp_path, wr, monkeypatch):
    _mode(monkeypatch, "taken,quiet")
    w = sp.Wrangler()
    result = sp.publish(sp.plan(fake.make_site(tmp_path / "sito"), "scavo"), public=True, wrangler=w)
    assert result.address == "https://scavo-7xq.pages.dev"  # read, not the plain name
    lists = [c for c in fake.calls(wr) if c[:3] == ["pages", "project", "list"]]
    assert len(lists) == 2  # before creating, and after it to read the address
    assert result.unread == [] and result.unread_output == []


def test_a_suffixed_subdomain_with_r2_corrects_nothing_silently(tmp_path, wr, monkeypatch):
    _mode(monkeypatch, "taken,quiet")
    folder = fake.make_site(tmp_path / "sito")
    result = sp.publish(sp.plan(folder, "scavo", bucket="scavo-dati", data="r2"), public=True)
    rule = fake.cloud(wr)["buckets"]["scavo-dati"]["cors"]["rules"][0]
    assert rule["allowed"]["origins"] == ["https://scavo-7xq.pages.dev"]  # the list read before the bucket
    assert result.address == "https://scavo-7xq.pages.dev"


def test_unparseable_answers_record_no_address_and_keep_the_output(tmp_path, wr, monkeypatch):
    from pyarchinit_photogrammetry.core.document import Document

    _mode(monkeypatch, "taken,garbled,quiet")
    w = sp.Wrangler()
    folder = fake.make_site(tmp_path / "sito")
    result = sp.publish(sp.plan(folder, "scavo"), public=True, wrangler=w)
    assert result.address is None  # never the guessed scavo.pages.dev
    assert fake.cloud(wr)["projects"]["scavo"]["deployments"]  # published all the same
    assert any("pages project list" in u for u in result.unread)
    assert any("address of the site" in u for u in result.unread)
    whole = "\n".join(result.unread_output)
    assert "Projects:" in whole and "Deployment complete" in whole  # the answers whole
    _no_secret(whole)
    doc = Document()
    doc.meta["web_site"] = {"folder": str(folder), "when": "2026-11-14T10:00:00"}
    rec = sp.record_published(doc, result)
    assert rec["address"] is None and sp.published_record(doc) is rec
    with pytest.raises(ValueError):
        sp.set_address(doc, "scavo-7xq.pages.dev")
    sp.set_address(doc, "https://scavo-7xq.pages.dev/")
    assert sp.published_record(doc)["address"] == "https://scavo-7xq.pages.dev"


def test_cli_says_when_the_address_is_unknown(tmp_path, wr, monkeypatch):
    from typer.testing import CliRunner

    from pyarchinit_photogrammetry.cli import app

    _mode(monkeypatch, "garbled,quiet")
    folder = fake.make_site(tmp_path / "sito")
    r = CliRunner().invoke(app, ["web", "publish", "cloudflare", str(folder), "--project", "scavo", "--yes-public"])
    assert r.exit_code == 0, r.output
    assert "published; the address is shown in the Cloudflare dashboard" in r.output
    assert "https://scavo.pages.dev" not in r.output and "Projects:" in r.output
    _no_secret(r.output)


def test_version_through_npx_is_the_one_of_wrangler(tmp_path, monkeypatch):
    """``npx --no wrangler --version`` answers the version of npm (npx takes the option): the command has ``--``."""
    home = tmp_path / "w"
    fake.npx_environment(monkeypatch, home, "")
    status = sp.Wrangler().status()
    assert status.version == "4.51.0", status


# ------------------------------------------------------------------------------- paradata and attachments
def _write_report(folder: Path, **over) -> dict:
    """The hidden report of a build with paradata (``site.REPORT``), as ``export_site`` writes it."""
    from pyarchinit_photogrammetry.io.site import REPORT

    report = {"paradata": {"kept": 5, "records": 3, "generic": 0},
              "left_out": [{"what": "paradata", "reason": "not connected to a published unit", "count": 2},
                           {"what": "paradata", "reason": "held back by an embargo", "count": 4}],
              "attachments": {"image": 2, "pdf": 1, "file": 1, "bytes": 1000,
                              "uncleaned": [{"type": "docx", "caption": "Relazione", "file": "data/media/3.docx",
                                             "chunk": "0"}],
                              "refused": [{"type": "svg", "caption": "Pianta vettoriale", "reason": "active content",
                                           "chunk": "0"},
                                          {"type": "jpg", "caption": None, "reason": "image not readable",
                                           "chunk": "0"}],
                              "over_pages": [],
                              "left_out": [{"label": "Pianta vettoriale", "type": "active",
                                            "reason": "active content", "chunk": "0"},
                                           {"label": "Attachment 4", "type": "image",
                                            "reason": "image not readable", "chunk": "0"},
                                           {"label": "Foto perduta", "type": "image", "reason": "missing",
                                            "chunk": "0"}],
                              "from_copies": [{"label": "Foto 1", "source": "resize", "chunk": "0"},
                                              {"label": "Foto 1", "source": "resize", "chunk": "1"},
                                              {"label": "Foto 2", "source": "thumb", "chunk": "0"}]},
              "held": {"sites": ["Sito B", "Sito C"], "until": ["2099-01-01"], "not_placed": ["Sito C"],
                       "date_not_readable": []},
              "licence_problem": "",
              "problems": ["paradata store not found for Sito D (looked in the folder of the database)",
                           "attachments not readable: x"]}
    report.update(over)
    (folder / REPORT).write_text(json.dumps(report), encoding="utf-8")
    return report


def test_plan_says_paradata_and_attachments(tmp_path):
    folder = _with_records(fake.make_site(tmp_path / "sito"), counts=(2,), people=False)
    _write_report(folder)
    p = sp.plan(folder, "scavo")
    assert p.ok and p.records == 2 and p.paradata == 3
    assert p.attachments == {"image": 2, "pdf": 1, "video": 0, "file": 1}
    assert p.uncleaned == [{"type": "docx", "caption": "Relazione", "chunk": "0", "n": 3}]
    assert p.refused == [{"type": "svg", "caption": "Pianta vettoriale", "reason": "active content", "chunk": "0",
                          "n": None},
                         {"type": "jpg", "caption": None, "reason": "image not readable", "chunk": "0", "n": 4}]
    assert p.excluded == [{"type": "image", "caption": "Foto perduta", "reason": "missing", "chunk": "0",
                           "n": None}]
    assert p.held == ["2099-01-01", "store not found"]
    assert p.held_sites == [{"site": "Sito B", "reason": "embargo", "until": ["2099-01-01"]},
                            {"site": "Sito C", "reason": "store not found", "until": []}]
    assert p.paradata_left_out == [{"reason": "not connected to a published unit", "count": 2},
                                   {"reason": "held back by an embargo", "count": 4}]
    pub = p.public
    assert "3 paradata records and 4 attachments (2 images, 1 PDF, 1 other file)" in pub
    assert "docx 'Relazione': metadata not removed" in pub
    assert "svg 'Pianta vettoriale': left out (active content)" in pub
    assert "jpg without caption (attachment 4 of chunk 0): left out (image not readable)" in pub
    assert "image 'Foto perduta': left out (missing)" in pub
    assert sum("Pianta vettoriale" in x for x in pub) == 1  # refused and left out: listed once
    assert "site 'Sito B': paradata held back by an embargo until 2099-01-01" in pub
    assert "site 'Sito C': paradata held back (store not found)" in pub
    assert sum("Sito B" in x for x in pub) == 1 and sum("Sito C" in x for x in pub) == 1  # a held site once
    assert "the codes of the paradata stay in the relations of the unit records" in pub
    # the problems of the build are warnings (local), not what becomes public
    assert "paradata store not found for Sito D (looked in the folder of the database)" in p.build_problems
    assert not any("attachments not readable" in x or "looked in" in x for x in pub)
    assert "problem of the build: attachments not readable: x" in p.warnings
    assert ("warning", "build_problem", ("attachments not readable: x",)) in p.codes
    text = "\n".join(p.lines())
    assert "warning: problem of the build: attachments not readable: x" in text
    assert p.from_copies == 3 and "3 images published from PyArchInit's reduced copy" in pub  # per entry
    assert not any("counted" in x for x in pub)  # one chunk
    assert any("records of 2 stratigraphic units" in x for x in pub)  # the unit records alone
    d = p.as_dict()
    assert d["paradata"] == 3 and d["attachments"] == {"image": 2, "pdf": 1, "video": 0, "file": 1}
    assert d["held_sites"] == p.held_sites and d["from_copies"] == 3 and d["build_problems"] == p.build_problems
    assert d["licence"] is None and d["paradata_digest"] == p.paradata_digest and d["excluded"] == p.excluded
    json.dumps(d)
    assert ".ppg-site-report.json" not in {e.path for e in p.pages_files}  # the report is never published
    # no report: zeros, today's lines only
    (folder / ".ppg-site-report.json").unlink()
    bare = sp.plan(folder, "scavo")
    assert bare.paradata == 0 and bare.attachments == {} and not bare.uncleaned and not bare.refused
    assert not bare.held and not bare.excluded
    assert bare.public == [x for x in p.public if x in bare.public] and len(bare.public) == 3
    assert not bare.warnings


def test_two_uncleaned_files_without_caption_are_two_lines(tmp_path):
    folder = _with_records(fake.make_site(tmp_path / "sito"), counts=(1,), people=False)
    att = {"image": 0, "pdf": 0, "file": 2, "bytes": 2,
           "uncleaned": [{"type": "docx", "caption": None, "file": "data/media/1.docx", "chunk": "0"},
                         {"type": "docx", "caption": None, "file": "data/media/2.docx", "chunk": "0"},
                         {"type": "docx", "caption": "Uguale", "file": "data/media/3.docx", "chunk": "0"},
                         {"type": "docx", "caption": "Uguale", "file": "data/media/4.docx", "chunk": "0"}],
           "refused": [], "left_out": [], "from_copies": []}
    _write_report(folder, attachments=att)
    pub = sp.plan(folder, "scavo").public
    assert "docx without caption (attachment 1 of chunk 0): metadata not removed" in pub
    assert "docx without caption (attachment 2 of chunk 0): metadata not removed" in pub
    assert sum(x == "docx 'Uguale': metadata not removed" for x in pub) == 2  # never merged


def test_the_digest_changes_with_what_the_consent_names(tmp_path):
    folder = _with_records(fake.make_site(tmp_path / "sito"), counts=(1,), people=False)
    base = _write_report(folder)
    first = sp.plan(folder, "scavo")
    assert first.paradata_digest == sp.plan(folder, "scavo").paradata_digest  # the same site: the same digest
    # an attachment swapped for another, the same counts
    swapped = json.loads(json.dumps(base["attachments"]))
    swapped["uncleaned"] = [{"type": "docx", "caption": "Altra", "file": "data/media/3.docx", "chunk": "0"}]
    _write_report(folder, attachments=swapped)
    p = sp.plan(folder, "scavo")
    assert p.attachments == first.attachments and p.paradata_digest != first.paradata_digest
    # an embargo lifted with an equal total
    _write_report(folder, held={"sites": ["Sito C"], "until": [], "not_placed": ["Sito C"],
                                "date_not_readable": []})
    p = sp.plan(folder, "scavo")
    assert p.paradata == first.paradata and p.paradata_digest != first.paradata_digest
    # the licence changed on the page
    _write_report(folder)
    assert sp.plan(folder, "scavo").paradata_digest == first.paradata_digest
    data = json.loads((folder / "site.json").read_text())
    data["licence"] = {"spdx": "CC0-1.0", "url": ""}
    (folder / "site.json").write_text(json.dumps(data))
    assert sp.plan(folder, "scavo").paradata_digest != first.paradata_digest


def test_plan_report_malformed_or_partial(tmp_path):
    folder = _with_records(fake.make_site(tmp_path / "sito"), counts=(1,), people=False)
    from pyarchinit_photogrammetry.io.site import REPORT

    (folder / REPORT).write_text("not json")
    assert sp.plan(folder, "scavo").paradata == 0
    (folder / REPORT).write_text(json.dumps({"paradata": {"records": "3"}, "attachments": {"image": True,
                                                                                          "uncleaned": "x"},
                                             "held": {"until": [1, "2099-01-01"], "sites": "x"}}))
    p = sp.plan(folder, "scavo")
    assert p.paradata == 0 and p.attachments == {"image": 0, "pdf": 0, "video": 0, "file": 0} and p.uncleaned == []
    assert p.held == ["2099-01-01"]
    # held without anything published: the embargo is said, no count line
    (folder / REPORT).write_text(json.dumps({"paradata": {"records": 0}, "held": {"sites": ["S"], "until": [],
                                                                                   "not_placed": [],
                                                                                   "date_not_readable": ["S"]}}))
    p = sp.plan(folder, "scavo")
    assert p.held == ["date not readable"]
    assert "site 'S': paradata held back (embargo date not readable)" in p.public
    assert not any("paradata records and" in x for x in p.public)
    assert "the codes of the paradata stay in the relations of the unit records" in p.public
    # a store that is there but cannot be read: said as such, never as "not found"
    (folder / REPORT).write_text(json.dumps({"paradata": {"records": 0}, "held": {"sites": ["S"], "until": [],
                                                                                   "not_placed": [],
                                                                                   "unreadable": ["S"],
                                                                                   "date_not_readable": []}}))
    p = sp.plan(folder, "scavo")
    assert p.held == ["store not readable"]
    assert p.held_sites == [{"site": "S", "reason": "store not readable", "until": []}]
    assert "site 'S': paradata held back (store not readable)" in p.public
    assert not any("not found" in x for x in p.public)


def test_plan_counts_per_chunk_are_said_so(tmp_path):
    folder = _with_records(fake.make_site(tmp_path / "sito"), counts=(1, 1), people=False)
    data = json.loads((folder / "site.json").read_text())
    for c in data["chunks"]:
        c["paradata"] = {"url": "data/paradata.json", "count": 1}
    data["licence"] = {"spdx": "CC-BY-4.0", "url": "https://creativecommons.org/licenses/by/4.0/"}
    (folder / "site.json").write_text(json.dumps(data))
    _write_report(folder, held={"sites": [], "until": [], "not_placed": [], "date_not_readable": []})
    p = sp.plan(folder, "scavo")
    assert any(x.startswith("3 paradata records and 4 attachments") and "counted in every chunk" in x
               for x in p.public)
    assert not any("codes of the paradata" in x for x in p.public)
    assert "docx 'Relazione': metadata not removed (chunk 0)" in p.public
    assert "the licence CC-BY-4.0 (https://creativecommons.org/licenses/by/4.0/), written on the page" in p.public
    _write_report(folder, licence_problem="several licences")
    assert "no licence written on the page: several licences" in sp.plan(folder, "scavo").public


def test_plan_imports_with_defaults(tmp_path):
    a = sp.Plan(tmp_path, "p", None, "pages", None, "local")
    b = sp.Plan(tmp_path, "p", None, "pages", None, "local")
    assert a.paradata == 0 and a.attachments == {} and a.uncleaned == [] and a.refused == [] and a.held == []
    a.uncleaned.append(1), a.refused.append(1), a.held.append(1)
    a.attachments["image"] = 1
    assert b.uncleaned == [] and b.refused == [] and b.held == [] and b.attachments == {}


# --------------------------------------------------------------------------------- the page that presents the site
def _with_page(folder: Path, **page) -> Path:
    """The synthetic site ``folder`` as a build with a page leaves it: the viewer moved to map.html, the page."""
    from pyarchinit_photogrammetry.io import site_page

    manifest = json.loads((folder / "site.json").read_text(encoding="utf-8"))
    page = {"enabled": True, "title": {"it": "Torre"}, **page}
    (folder / "index.html").rename(folder / "map.html")
    images = folder.parent / "immagini"  # the photos named by the page, made here
    images.mkdir(exist_ok=True)
    for person in page.get("people") or []:
        if person.get("photo"):
            Image.new("RGB", (30, 30), person.pop("colour", "red")).save(images / person["photo"])
    manifest["languages"] = ["it", "en"]
    site_page.write_page(folder, page, manifest, images)
    names = site_page.names_public(page)
    manifest["page"] = {"enabled": True, "people": len(names["people"]), "photos": names["photos"],
                        "contacts": names["contacts"]}
    (folder / "site.json").write_text(json.dumps(manifest), encoding="utf-8")
    return folder


def test_the_plan_names_the_people_of_the_page(tmp_path):
    folder = fake.make_site(tmp_path / "sito")
    plain = sp.plan(folder, "scavo")
    assert plain.page is False and plain.page_people == [] and not any("first page" in x for x in plain.public)
    _with_page(folder, people=[
        {"name": 'Nome "N." <Cognome> & C.', "photo": "x.jpg", "link": "https://ente.example/a", "role": {"it": "Dir."}},
        {"name": "Altra Persona", "institution": "<b>Ente</b>"}], contacts={"it": "info@ente.example"})
    p = sp.plan(folder, "scavo")
    assert p.page is True and p.page_people == ['Nome "N." <Cognome> & C.', "Altra Persona"]
    assert p.page_photos == 1 and p.page_contacts is True
    said = "\n".join(p.public)
    assert "Altra Persona" in said and "1 photo" in said and "contacts" in said and "as they were written" in said
    d = p.as_dict()
    assert d["page_people"] == p.page_people and d["page_photos"] == 1 and d["page_contacts"] is True
    assert "Altra" not in (folder / "site.json").read_text(encoding="utf-8")
    assert "Altra Persona" in "\n".join(p.lines())


def test_the_plan_says_how_many_dates_the_page_shows(tmp_path):
    folder = fake.make_site(tmp_path / "sito")
    manifest = json.loads((folder / "site.json").read_text(encoding="utf-8"))
    manifest["chunks"] = [{**manifest["chunks"][0], "label": f"Saggio {n}", "key": str(n)} for n in range(3)]
    for c in manifest["chunks"]:
        c.pop("date", None)
    (folder / "site.json").write_text(json.dumps(manifest), encoding="utf-8")
    _with_page(folder, description={"it": "Dal 2019, <time datetime='2019'>"}, surveys={
        "0": {"date": "2024-05-12"}, "1": {"date": "2024-05-12"}, "2": {"date": "", "it": "Senza data"}})
    p = sp.plan(folder, "scavo")
    assert p.page_dates == 2 and p.as_dict()["page_dates"] == 2
    assert "the dates of 2 surveys on the first page" in p.public and "2 surveys" in "\n".join(p.lines())
    none = sp.plan(_with_page(fake.make_site(tmp_path / "altro"), surveys={"0": {"date": "", "it": "x"}}), "scavo")
    one = sp.Plan(tmp_path, "p", None, "pages", None, "local", page=True, page_dates=1)
    assert none.page and none.page_dates == 0 and not any("dates" in x or "date of" in x for x in none.public)
    assert "the date of 1 survey on the first page" in one.public


def test_a_page_without_people_still_says_its_texts_go_out(tmp_path):
    p = sp.plan(_with_page(fake.make_site(tmp_path / "sito")), "scavo")
    said = [x for x in p.public if "first page" in x]
    assert p.page and p.page_people == [] and p.page_photos == 0 and p.page_contacts is False
    assert len(said) == 1 and "as they were written" in said[0]


@pytest.mark.parametrize("value", [True, "x", {"enabled": "yes"}, {"enabled": True, "people": "x", "photos": -1,
                                                                  "contacts": "no"}])
def test_a_broken_entry_of_the_page(tmp_path, value):
    folder = fake.make_site(tmp_path / "sito")
    manifest = json.loads((folder / "site.json").read_text(encoding="utf-8"))
    (folder / "site.json").write_text(json.dumps({**manifest, "page": value}), encoding="utf-8")
    p = sp.plan(folder, "scavo")
    assert p.ok and p.page_people == [] and p.page_photos == 0 and p.page_contacts is False


def test_with_r2_the_policy_of_the_viewer_is_opened_and_not_that_of_the_page(tmp_path):
    folder = _with_page(fake.make_site(tmp_path / "sito", data_files={"ortho.tif": 26 * MiB}))
    p = sp.plan(folder, "scavo", bucket="scavo-dati")
    root = sp.stage(p, "https://dati.example.org/a", where=tmp_path)
    try:
        for name in ("index.html", "en.html"):
            assert (root / name).read_bytes() == (folder / name).read_bytes()
        viewer = (root / "map.html").read_text(encoding="utf-8")
        assert "default-src 'self' https://dati.example.org;" in viewer
        assert "img-src 'self' https://dati.example.org " in viewer
        assert json.loads((root / "site.json").read_text(encoding="utf-8"))["data_base"] == "https://dati.example.org/a"
    finally:
        shutil.rmtree(root)


def test_a_site_published_before_with_the_viewer_alone_shows_the_page(wr, tmp_path):
    """The address already shared, ``/``: its file is sent again as the page, under headers that keep only the data
    in the caches."""
    folder = fake.make_site(tmp_path / "sito")
    sp.publish(sp.plan(folder, "scavo"), public=True)
    _with_page(folder)
    p = sp.plan(folder, "scavo")
    assert {"index.html", "map.html", "en.html", "app/page.css", "page/colours.css"} <= {e.path for e in p.pages_files}
    root = sp.stage(p, None, where=tmp_path)
    try:
        assert "map.html" in (root / "index.html").read_text(encoding="utf-8")
        rules = (root / "_headers").read_text(encoding="utf-8").split("\n/*\n")
        assert "Cache-Control" in rules[0] and rules[0].startswith("/data/*") and "Cache-Control" not in rules[1]
    finally:
        shutil.rmtree(root)
    assert sp.publish(p, public=True).address


def test_the_digest_of_the_page_changes_with_its_texts_and_its_images(tmp_path):
    def digest(name, **page):
        return sp.plan(_with_page(fake.make_site(tmp_path / name), **page), "scavo").page_digest

    assert sp.plan(fake.make_site(tmp_path / "no"), "scavo").page_digest == ""
    person = {"name": "Nome Cognome", "photo": "x.jpg"}
    first = digest("a", people=[dict(person)])
    assert first and digest("b", people=[dict(person)]) == first
    assert digest("c", people=[dict(person, colour="blue")]) != first
    assert digest("d", people=[dict(person)], description={"it": "Altro"}) != first


@pytest.mark.parametrize("more, contacts", [
    ({"contacts": {"it": "tel. 000"}}, True), ({"description": {"it": "Scrivere a a@ente.example"}}, True),
    ({"logos": [{"name": "Ente", "link": "mailto:a@ente.example"}]}, True),
    ({"description": {"it": "Contatti"}}, False)])
def test_contacts_are_read_from_the_page(tmp_path, more, contacts):
    folder = _with_page(fake.make_site(tmp_path / "sito"), **more)
    manifest = json.loads((folder / "site.json").read_text(encoding="utf-8"))
    manifest["page"].update(contacts=not contacts, photos=7)  # whatever the manifest says
    (folder / "site.json").write_text(json.dumps(manifest), encoding="utf-8")
    p = sp.plan(folder, "scavo")
    assert p.page_contacts is contacts and p.page_photos == 0 and p.ok


@pytest.mark.parametrize("text,again", [
    ("fetch failed", True), ("read ECONNRESET", True), ("Received a malformed response: 502 Bad Gateway", True),
    ("The request failed with status code: 503", True), ("Too many requests. [code: 429]", True),
    ("Authentication error [code: 10000]", False), ("fetch failed: not logged in", False),
    ("You have exceeded your storage quota (status 503)", False), ("The specified bucket does not exist.", False),
    ("Wrangler only supports uploading files up to 300 MiB in size", False), ("Something else", False),
    ("An internal error occurred. Please try again [code: 10001]", True),
    ("internal error. Please try again [code: 10001]", True), ("terminated", True),
    ("503 Service Temporarily Unavailable", True), ("PUT /accounts/x/objects - 520: <none>", True),
    ("Client network socket disconnected before secure TLS connection was established", True),
    ("The operation was aborted due to timeout", True), ("net/http: TLS handshake timeout", True),
    ("You do not have permission to do this - 520:", False),
])
def test_what_is_tried_again(text, again):
    assert sp.connection_lost(f"✘ [ERROR] {text}") is again
    # the name of the file says nothing of the failure
    assert not sp.connection_lost("Creating object data/fetch failed/502 Bad Gateway.glb\n[ERROR] refused",
                                  "data/fetch failed/502 Bad Gateway.glb")
    # nor does the folder of the site, whichever way its path is written
    assert sp.connection_lost("reading C:\\permission\\sito\\a.tif\n[ERROR] fetch failed", "a.tif",
                              "C:\\permission\\sito")
    assert sp.connection_lost("reading C:/permission/sito/a.tif\n[ERROR] fetch failed", "a.tif",
                              "C:\\permission\\sito")


def test_a_folder_named_permission_is_tried_again(tmp_path, wr, monkeypatch):
    monkeypatch.setattr(sp, "RETRY_WAITS", (0.01,))
    folder = fake.make_site(tmp_path / "quota permission" / "sito", data_files={"a.tif": 100})
    (wr / "lost").write_text(f"1 reading {folder.resolve() / 'data' / 'a.tif'}: fetch failed")
    assert sp.publish(sp.plan(folder, "scavo", bucket="scavo-dati", data="r2"), public=True).sent == 1


def test_what_may_be_repeated_is_tried_again(tmp_path, wr, monkeypatch):
    """The commands that change nothing when given twice: the list of the projects, the r2.dev address, the CORS
    rule; a bucket looked for with the connection lost is not taken for a missing one."""
    _folder, plan = _three(tmp_path, monkeypatch, (0.01,))
    real, failed = sp.Wrangler.run, []

    def run(self, args, progress=None, check=False, **kw):
        name = " ".join(args[:4] if args[1:3] == ["bucket", "dev-url"] or args[2:3] == ["cors"] else args[:3])
        wanted = ("pages project list", "r2 bucket info", "r2 bucket dev-url get", "r2 bucket dev-url enable",
                  "r2 bucket cors set")
        if name in wanted and name not in failed:
            failed.append(name)
            if check:
                raise sp.WranglerFailed("no", "[ERROR] fetch failed")
            return 1, "[ERROR] fetch failed"
        return real(self, args, progress, check=check, **kw)

    monkeypatch.setattr(sp.Wrangler, "run", run)
    assert sp.publish(plan(), public=True).sent == 3
    assert len(failed) == 5, failed


def _three(tmp_path, monkeypatch, waits):
    monkeypatch.setattr(sp, "RETRY_WAITS", waits)
    folder = fake.make_site(tmp_path / "sito", data_files={"a.tif": 100, "b.tif": 200, "c.tif": 300})
    return folder, lambda: sp.plan(folder, "scavo", bucket="scavo-dati", data="r2")


def test_a_lost_connection_is_tried_again(tmp_path, wr, monkeypatch):
    folder, plan = _three(tmp_path, monkeypatch, (0.01, 0.01, 0.01))
    (wr / "lost").write_text("3")
    said = []
    result = sp.publish(plan(), public=True, progress=lambda f, m: said.append(m))
    assert result.sent == 3 and len([c for c in fake.calls(wr) if c[:3] == ["r2", "object", "put"]]) == 6
    assert sum("connection lost, trying again" in m for m in said) == 3


def test_a_connection_that_does_not_come_back(tmp_path, wr, monkeypatch):
    """After the last try the message says what is there already; publishing again sends the rest alone."""
    folder, plan = _three(tmp_path, monkeypatch, (0.01,))
    real = sp.Wrangler.run

    def run(self, args, *a, **kw):  # the connection goes after the first file
        if args[:3] == ["r2", "object", "put"] and args[3].endswith("b.tif") and not (wr / "lost").exists():
            (wr / "lost").write_text("2")
        return real(self, args, *a, **kw)

    monkeypatch.setattr(sp.Wrangler, "run", run)
    with pytest.raises(sp.WranglerFailed, match="1 of 3 files are in the bucket already: publishing again goes on"):
        sp.publish(plan(), public=True)
    result = sp.publish(plan(), public=True)
    assert (result.sent, result.unchanged) == (2, 1)


def test_what_is_refused_is_not_tried_again(tmp_path, wr, monkeypatch):
    _folder, plan = _three(tmp_path, monkeypatch, (60.0,))
    (wr / "lost").write_text("1 Authentication error [code: 10000]")
    with pytest.raises(sp.WranglerFailed, match="0 of 3 files"):
        sp.publish(plan(), public=True)
    assert len([c for c in fake.calls(wr) if c[:3] == ["r2", "object", "put"]]) == 1


def test_the_wait_is_cancelled(tmp_path, wr, monkeypatch):
    from pyarchinit_photogrammetry.core.progress import Cancelled, Progress

    _folder, plan = _three(tmp_path, monkeypatch, (60.0,))
    (wr / "lost").write_text("9")
    progress = Progress(lambda f, m: progress.cancel() if "trying again" in m else None)
    began = time.monotonic()
    with pytest.raises(Cancelled):
        sp.publish(plan(), public=True, progress=progress)
    assert time.monotonic() - began < 30
