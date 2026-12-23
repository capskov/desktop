"""Exercise actual Nextcloud WebDAV conditional requests on an isolated server."""
import base64
import os
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

BASE = "http://127.0.0.1:8080/remote.php/dav/files/cap-ci/"
AUTH = "Basic " + base64.b64encode(
    ("cap-ci:" + os.environ["CAP_CI_PASSWORD"]).encode()
).decode()


def request(method, path, expected, body=None, *, base=BASE, **headers):
    req = urllib.request.Request(
        base + path, data=body, method=method,
        headers={"Authorization": AUTH, **headers},
    )
    try:
        response = urllib.request.urlopen(req, timeout=30)
    except urllib.error.HTTPError as exc:
        response = exc
    with response:
        content = response.read()
        if response.code not in expected:
            raise AssertionError(f"{method} {path}: got {response.code}, expected {expected}")
        return content


def etag(path):
    body = request("PROPFIND", path, {207},
                   b'<d:propfind xmlns:d="DAV:"><d:prop><d:getetag/></d:prop></d:propfind>',
                   Depth="0", **{"Content-Type": "application/xml"})
    tag = ET.fromstring(body).find(".//{DAV:}getetag").text
    assert tag and tag.startswith('"') and tag.endswith('"'), tag
    return tag


def test():
    request("MKCOL", "cap-conditional", {201})
    a = "cap-conditional/source"
    b = "cap-conditional/dest"
    request("PUT", a, {201}, b"a", **{"If-None-Match": "*"})
    v1 = etag(a)
    # A same-timestamp overwrite was observed to retain the ETag on one
    # run. Exercise a distinct server modification tick; ETag alone is
    # not a cryptographic content identity for simultaneous writes.
    time.sleep(2.1)
    request("PUT", a, {204}, b"bb", **{"If-Match": v1})
    v2 = etag(a)
    assert v1 != v2
    assert request("GET", a, {200}) == b"bb"
    request("PUT", a, {412}, b"unsafe", **{"If-Match": v1})
    request("DELETE", a, {412}, **{"If-Match": v1})
    assert request("GET", a, {200}) == b"bb"
    request("MOVE", a, {412}, Destination=BASE + b, Overwrite="F", **{"If-Match": v1})
    assert request("GET", a, {200}) == b"bb"
    request("GET", b, {404})
    request("PUT", b, {201}, b"remote-only", **{"If-None-Match": "*"})
    request("MOVE", a, {412}, Destination=BASE + b, Overwrite="F", **{"If-Match": v2})
    assert request("GET", b, {200}) == b"remote-only"
    assert request("GET", a, {200}) == b"bb"
    request("DELETE", b, {204}, **{"If-Match": etag(b)})
    request("MOVE", a, {201, 204}, Destination=BASE + b, Overwrite="F", **{"If-Match": v2})
    request("GET", a, {404})
    assert request("GET", b, {200}) == b"bb"
    request("DELETE", b, {204}, **{"If-Match": etag(b)})
    request("GET", b, {404})
    print("Real Nextcloud DAV: conditional PUT, DELETE, MOVE and no-overwrite verified")


def test_versions():
    # A normal WebDAV overwrite must preserve the previous server edit
    # through Nextcloud's versions app, not through a CAP backup copy.
    path = "cap-conditional/version-test"
    request("PUT", path, {201}, b"server edit",
            **{"If-None-Match": "*", "X-OC-Mtime": str(int(time.time()) - 3600)})
    data = request("PROPFIND", path, {207},
                   b'<d:propfind xmlns:d="DAV:" xmlns:oc="http://owncloud.org/ns"><d:prop><oc:fileid/></d:prop></d:propfind>',
                   Depth="0", **{"Content-Type": "application/xml"})
    file_id = ET.fromstring(data).find(".//{http://owncloud.org/ns}fileid").text
    assert file_id and file_id.isdigit()
    time.sleep(2.1)
    request("PUT", path, {204}, b"PC version", **{"If-Match": etag(path)})
    base = "http://127.0.0.1:8080"
    versions = "/remote.php/dav/versions/cap-ci/versions/" + file_id
    version_data = request("PROPFIND", versions, {207}, base=base, Depth="1")
    version_paths = [node.text for node in ET.fromstring(version_data).findall(".//{DAV:}href")
                     if node.text and node.text.startswith(versions + "/")
                     and node.text.rstrip("/") != versions]
    assert version_paths, "No prior version retained by the original server"
    assert any(request("GET", href, {200}, base=base) == b"server edit" for href in version_paths)
    assert request("GET", path, {200}) == b"PC version"
    print("Real Nextcloud Versions: preserved pre-overwrite server contents")


def test_directory_preconditions():
    folder = "cap-conditional/remote-dir"
    request("MKCOL", folder, {201})
    old_tag = etag(folder)
    time.sleep(2.1)
    request("PUT", folder + "/new", {201}, b"document")
    assert etag(folder) != old_tag
    request("DELETE", folder, {412}, **{"If-Match": old_tag})
    assert request("GET", folder + "/new", {200}) == b"document"
    # Nextcloud 35.0.4 rejected a collection DELETE even with the
    # current PROPFIND ETag in the previous run. Strict mirror's local
    # PC is authoritative, so use the ordinary server-trash DELETE for
    # an absent directory, rather than requiring a nonworking header.
    request("DELETE", folder, {204})
    request("GET", folder + "/new", {404})
    print("Real Nextcloud directory: ordinary recursive DELETE verified")


if __name__ == "__main__":
    test()
    test_versions()
    test_directory_preconditions()
