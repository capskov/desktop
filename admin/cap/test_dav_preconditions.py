"""Exercise actual Nextcloud WebDAV conditional requests on an isolated server."""
import base64
import os
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

BASE = "http://127.0.0.1:8080/remote.php/dav/files/cap-ci/"
AUTH = "Basic " + base64.b64encode(
    ("cap-ci:" + os.environ["CAP_CI_PASSWORD"]).encode()
).decode()


def request(method, path, expected, body=None, **headers):
    req = urllib.request.Request(
        BASE + path, data=body, method=method,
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


if __name__ == "__main__":
    test()
