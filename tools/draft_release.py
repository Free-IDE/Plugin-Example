#!/usr/bin/env python3
"""Create a NEW draft only; never update an existing release or replace assets."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import urllib.error
import urllib.parse
import urllib.request


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tag")
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    repository = os.environ["GITHUB_REPOSITORY"]
    token = os.environ["GH_TOKEN"]
    api = f"https://api.github.com/repos/{repository}"

    class SafeRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            redirected = super().redirect_request(req, fp, code, msg, headers, newurl)
            if redirected and urllib.parse.urlsplit(req.full_url).netloc != urllib.parse.urlsplit(newurl).netloc:
                redirected.remove_header("Authorization")
            return redirected

    opener = urllib.request.build_opener(SafeRedirect())

    def request(url, method="GET", body=None, content_type="application/json", binary=False):
        headers = {"Authorization": f"Bearer {token}", "Accept": "application/octet-stream" if binary else "application/vnd.github+json",
                   "X-GitHub-Api-Version": "2022-11-28", "Content-Type": content_type}
        with opener.open(urllib.request.Request(url, data=body, method=method, headers=headers), timeout=120) as response:
            data = response.read()
        return data if binary else json.loads(data) if data else None

    # List includes drafts visible to the workflow token. Any API error aborts.
    page = 1
    while True:
        releases = request(f"{api}/releases?per_page=100&page={page}")
        if any(release["tag_name"] == args.tag for release in releases):
            raise SystemExit(f"Release {args.tag} already exists; refusing to change it")
        if len(releases) < 100:
            break
        page += 1
    # Also require the tag to exist remotely. The build/release-check already checked its version and commit.
    request(f"{api}/git/ref/tags/{urllib.parse.quote(args.tag, safe='')}")
    files = sorted(args.directory.iterdir())
    sums = args.directory / "SHA256SUMS"
    if not sums.is_file() or len(files) != 5 or any(not file.is_file() for file in files):
        raise SystemExit("Run release-check first; expected two FPKs, two provenance files, and SHA256SUMS")
    for line in sums.read_text(encoding="utf-8").splitlines():
        digest, name = line.split("  ", 1)
        if Path(name).name != name or hashlib.sha256((args.directory / name).read_bytes()).hexdigest() != digest:
            raise SystemExit("Release checksum verification failed")
    body = (f"Independent native plugin example {args.tag}.\n\n"
            "Built against the checksum-pinned FreeIDE v0.1.0 released SDKs and HuxerUI 0.5.5. "
            "Choose windows-x86_64 (Release/MSVC dynamic CRT) or android-arm64 "
            "(RelWithDebInfo/NDK 29.0.14206865/android-23/c++_shared) to match your host.\n\n"
            "SHA256SUMS covers both packages and their build provenance. "
            "Review the draft and perform host install/activate/disable/remove/update checks before publishing.\n")
    release = request(f"{api}/releases", "POST", json.dumps({"tag_name": args.tag, "name": args.tag,
                      "draft": True, "body": body}).encode())
    if not release["draft"] or release["assets"]:
        raise SystemExit("Expected an empty new draft")
    upload = release["upload_url"].split("{", 1)[0]
    for file in files:
        data = file.read_bytes()
        asset = request(upload + "?" + urllib.parse.urlencode({"name": file.name}), "POST", data, "application/octet-stream")
        if asset["state"] != "uploaded" or asset["size"] != len(data):
            raise SystemExit(f"Upload verification failed: {file.name}; draft retained for inspection")
        # Read the uploaded bytes back rather than trusting the upload response alone.
        readback = request(f"{api}/releases/assets/{asset['id']}", binary=True)
        if hashlib.sha256(readback).digest() != hashlib.sha256(data).digest():
            raise SystemExit(f"Uploaded bytes differ: {file.name}; draft retained for inspection")
    final = request(f"{api}/releases/{release['id']}")
    if not final["draft"] or {asset["name"] for asset in final["assets"]} != {file.name for file in files}:
        raise SystemExit("Final draft asset verification failed")
    print(f"Created and verified new draft: {final['html_url']}")


if __name__ == "__main__":
    main()
