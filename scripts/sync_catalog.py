"""Synchronize catalog entries from actual published release assets; never execute IPA contents."""
import json, os, pathlib, plistlib, re, struct, subprocess, tempfile, zipfile, zlib
from io import BytesIO
from PIL import Image
import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[1]
REPO = os.environ.get("GITHUB_REPOSITORY", "ufuq-official/ipa")
RAW = f"https://raw.githubusercontent.com/{REPO}/main/"
TAG = "initial"

def gh(*args):
    return subprocess.check_output(["gh", *args], text=True)

def decode_icon(raw):
    if raw[12:16] != b"CgBI":
        return Image.open(BytesIO(raw)).convert("RGBA")
    pos, chunks, idats = 8, [], []
    while pos+12 <= len(raw):
        n = struct.unpack(">I",raw[pos:pos+4])[0]
        k,d = raw[pos+4:pos+8],raw[pos+8:pos+8+n]
        pos += 12+n
        if k == b"IDAT": idats.append(d)
        elif k not in (b"CgBI",b"IEND"): chunks.append((k,d))
    def chunk(k,d):
        return struct.pack(">I",len(d))+k+d+struct.pack(">I",zlib.crc32(k+d)&0xffffffff)
    fixed = b"\x89PNG\r\n\x1a\n"+b"".join(chunk(k,d) for k,d in chunks)+chunk(b"IDAT",zlib.compress(zlib.decompress(b"".join(idats),-15)))+chunk(b"IEND",b"")
    a = np.asarray(Image.open(BytesIO(fixed)).convert("RGBA")).astype("uint32")[:,:,[2,1,0,3]].copy()
    alpha = a[:,:,3:4]
    a[:,:,:3] = np.minimum(255,(a[:,:,:3]*255+alpha//2)//np.maximum(alpha,1))
    return Image.fromarray(a.astype("uint8"),"RGBA")

def main():
    release = json.loads(gh("api",f"repos/{REPO}/releases/tags/{TAG}"))
    if release["draft"]: raise RuntimeError("Release is a draft")
    assets = {a["name"]:a for a in release["assets"] if a["state"]=="uploaded"}
    catalog = json.loads((ROOT/"catalog.json").read_text())
    manifest_path = ROOT/"repo.json"
    manifest = json.loads(manifest_path.read_text())
    entries = {a["bundleIdentifier"]:a for a in manifest["apps"]}
    (ROOT/"icons").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        for row in catalog:
            slug = row["slug"]
            asset = assets.get(slug+".ipa") or assets.get(row["file"])
            if not asset:
                print("Pending:",slug); continue
            path = pathlib.Path(tmp)/(slug+".ipa")
            subprocess.run(["gh","release","download",TAG,"--repo",REPO,"--pattern",asset["name"],"--output",str(path)],check=True)
            if path.stat().st_size != asset["size"]: raise RuntimeError("Download size mismatch: "+slug)
            with zipfile.ZipFile(path) as z:
                pl = next(n for n in z.namelist() if re.fullmatch(r"Payload/[^/]+\.app/Info\.plist",n))
                d = plistlib.loads(z.read(pl))
                if d["CFBundleIdentifier"] != row["bundleIdentifier"]: raise RuntimeError("Bundle mismatch: "+slug)
                image = decode_icon(z.read(pl[:-10]+row["iconFile"]))
                image.save(ROOT/"icons"/(slug+".png"),optimize=True)
            path.unlink()
            version, build = str(d["CFBundleShortVersionString"]),str(d["CFBundleVersion"])
            date = asset["created_at"][:10]
            name = row["name"]
            url = asset["browser_download_url"]
            osmin = str(d.get("MinimumOSVersion","10.0"))
            desc = name+" — "+version
            app = entries.get(row["bundleIdentifier"],{})
            app.update(dict(name=name,bundleIdentifier=row["bundleIdentifier"],developerName=app.get("developerName","Unknown"),localizedDescription=desc,iconURL=RAW+"icons/"+slug+".png",version=version,versionDate=date,versionDescription=desc,downloadURL=url,size=asset["size"],minOSVersion=osmin,versions=[dict(version=version,buildVersion=build,date=date,localizedDescription=desc,downloadURL=url,size=asset["size"],minOSVersion=osmin)]))
            entries[row["bundleIdentifier"]]=app
            print("Ready:",slug,image.size)
    manifest["apps"]=list(entries.values())
    manifest_path.write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n")
if __name__=="__main__": main()
