import hashlib, io, json, os, plistlib, re, urllib.request, zipfile

FILE = "nightjar-source.json"
API = "https://api.github.com/repos/RamazanKara/nightjar/releases?per_page=30"
KEEP = 5  # how many versions to list

def get(url, token=None):
    headers = {"User-Agent": "nightjar-source"}
    if token:
        headers["Authorization"] = "Bearer " + token
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=120) as r:
        return r.read()

def read_plist(data):
    z = zipfile.ZipFile(io.BytesIO(data))
    name = next(n for n in z.namelist() if re.fullmatch(r"Payload/[^/]+\.app/Info\.plist", n))
    return plistlib.loads(z.read(name))

def main():
    with open(FILE) as f:
        source = json.load(f)
    app = source["apps"][0]
    known = {v["downloadURL"]: v for v in app["versions"]}
    versions, newest_plist = [], None

    for rel in json.loads(get(API, os.environ.get("GITHUB_TOKEN"))):
        if rel["draft"] or rel["prerelease"]:
            continue
        ipa = next((a for a in rel["assets"]
                    if re.fullmatch(r"nightjar-ios-.*\.ipa", a["name"])), None)
        if not ipa:
            continue
        url = ipa["browser_download_url"]
        old = known.get(url)
        digest = (ipa.get("digest") or "").removeprefix("sha256:")
        if old and ipa["size"] == old["size"] and digest in ("", old["sha256"]):
            versions.append(old)
        else:
            data = get(url)
            sha = hashlib.sha256(data).hexdigest()
            if digest and sha != digest:
                raise SystemExit("Hash mismatch for " + url)
            p = read_plist(data)
            if p["CFBundleIdentifier"] != app["bundleIdentifier"]:
                raise SystemExit("Bundle ID changed in " + url)
            if not versions:
                newest_plist = p
            notes = (rel.get("body") or "").strip()
            versions.append({
                "version": p["CFBundleShortVersionString"],
                "buildVersion": p["CFBundleVersion"],
                "date": rel["published_at"],
                "localizedDescription": notes[:1500] or rel["name"],
                "downloadURL": url,
                "size": len(data),
                "sha256": sha,
                "minOSVersion": p.get("MinimumOSVersion", "16.0"),
            })
        if len(versions) == KEEP:
            break

    if not versions:
        raise SystemExit("No IPA found; leaving the source unchanged")
    app["versions"] = versions
    if newest_plist:
        app["appPermissions"]["privacy"] = {
            k: v for k, v in newest_plist.items() if k.endswith("UsageDescription")}
    with open(FILE, "w") as f:
        json.dump(source, f, indent=2)
        f.write("\n")
    print("Latest:", versions[0]["version"], "| listed:", len(versions))

if __name__ == "__main__":
    main()
