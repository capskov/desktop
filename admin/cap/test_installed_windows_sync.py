"""Installed Windows CLI end-to-end experiment; disposable loopback Nextcloud only."""
import base64
import os
from pathlib import Path
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

SERVER = "http://127.0.0.1:18843"
USER = "cap-ci"
PASSWORD = os.environ["CAP_CI_PASSWORD"]
BASE = SERVER + "/remote.php/dav/files/" + USER + "/"
AUTH = "Basic " + base64.b64encode((USER + ":" + PASSWORD).encode()).decode()
CLI = Path(os.environ["CAP_INSTALLED_CLI"])
assert CLI.is_file() and CLI.name.lower() == "nextcloudcapcmd.exe"


def req(method, path, expected, body=None, *, base=BASE, **headers):
    r = urllib.request.Request(base + path, data=body, method=method,
                               headers={"Authorization": AUTH, **headers})
    try:
        response = urllib.request.urlopen(r, timeout=30)
    except urllib.error.HTTPError as exc:
        response = exc
    with response:
        data = response.read()
        assert response.code in expected, (method, path, response.code, data[:200])
        return data


def sync(root, remote, mode, conf, *, expect_success=True):
    env = dict(os.environ, NC_USER=USER, NC_PASSWORD=PASSWORD)
    # Keep build dependencies out of the installed binary's search path.
    env["PATH"] = str(CLI.parent) + ";" + os.environ["SystemRoot"] + r"\System32;" + os.environ["SystemRoot"]
    cmd = [str(CLI), "--non-interactive", "--confdir", str(conf), mode,
           "--path", "/" + remote, str(root), SERVER]
    result = subprocess.run(cmd, env=env, timeout=120)
    if expect_success:
        assert result.returncode == 0, (mode, result.returncode)
    else:
        assert result.returncode != 0, "Missing local root unexpectedly succeeded"


def verify(mode, mirror):
    remote = "cap-mirror" if mirror else "cap-backup"
    req("MKCOL", remote, {201})
    req("PUT", remote + "/anchor.txt", {201}, b"anchor")
    req("PUT", remote + "/server-only.txt", {201}, b"server-only")
    req("MKCOL", remote + "/server-folder", {201})
    req("PUT", remote + "/server-folder/file.txt", {201}, b"nested-server-only")
    with tempfile.TemporaryDirectory(prefix=remote) as tmp:
        root = Path(tmp) / "local"
        conf = Path(tmp) / "config"
        root.mkdir()
        conf.mkdir()
        (root / "anchor.txt").write_bytes(b"anchor")
        (root / "local-new.txt").write_bytes(b"new from PC")
        sync(root, remote, mode, conf)
        assert req("GET", remote + "/local-new.txt", {200}) == b"new from PC"
        req("GET", remote + "/server-only.txt", {404} if mirror else {200})
        req("GET", remote + "/server-folder/file.txt", {404} if mirror else {200})
        assert not (root / "server-only.txt").exists()
        assert not (root / "server-folder").exists()
        # Same path: server independently changes; both modes restore local authority.
        time.sleep(2.1)
        path = remote + "/anchor.txt"
        req("PUT", path, {204}, b"independent server edit", **{"X-OC-Mtime": str(int(time.time()) - 3600)})
        xml = req("PROPFIND", path, {207},
                  b'<d:propfind xmlns:d="DAV:" xmlns:oc="http://owncloud.org/ns"><d:prop><oc:fileid/></d:prop></d:propfind>',
                  Depth="0", **{"Content-Type": "application/xml"})
        file_id = ET.fromstring(xml).find(".//{http://owncloud.org/ns}fileid").text
        time.sleep(2.1)
        sync(root, remote, mode, conf)
        assert req("GET", path, {200}) == b"anchor"
        assert (root / "anchor.txt").read_bytes() == b"anchor"
        version_base = "/remote.php/dav/versions/" + USER + "/versions/" + file_id
        versions = req("PROPFIND", version_base, {207}, base=SERVER, Depth="1")
        hrefs = [x.text for x in ET.fromstring(versions).findall(".//{DAV:}href")
                 if x.text and x.text.startswith(version_base + "/") and x.text.rstrip("/") != version_base]
        assert any(req("GET", href, {200}, base=SERVER) == b"independent server edit" for href in hrefs)
        # Local rename and deletion; server-only files differ by mode.
        (root / "local-new.txt").rename(root / "renamed.txt")
        sync(root, remote, mode, conf)
        assert req("GET", remote + "/renamed.txt", {200}) == b"new from PC"
        req("GET", remote + "/local-new.txt", {404} if mirror else {200})
        # Local directory absent must not be interpreted as empty mirror source.
        sync(root / "does-not-exist", remote, mode, conf, expect_success=False)
        assert req("GET", path, {200}) == b"anchor"
        assert req("GET", remote + "/renamed.txt", {200}) == b"new from PC"
        assert (root / "renamed.txt").read_bytes() == b"new from PC"
    print(mode, "installed Windows client scope, authority, versions, rename, missing source: passed")


if __name__ == "__main__":
    req("MKCOL", "outside-control", {201})
    req("PUT", "outside-control/keep.txt", {201}, b"outside")
    verify("--experimental-upload-only", False)
    verify("--experimental-upload-mirror", True)
    assert req("GET", "outside-control/keep.txt", {200}) == b"outside"
    print("Installed CAP Windows actual Nextcloud sync: passed")
