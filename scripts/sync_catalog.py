"""Synchronize catalog entries from actual published release assets; never execute IPA contents."""
import hashlib, json, os, pathlib, plistlib, re, struct, subprocess, tempfile, zipfile, zlib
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


def icon_names(plist):
    names = set()
    def walk(obj):
        if isinstance(obj, dict):
            for k,v in obj.items():
                if k in ("CFBundleIconFiles","CFBundleIconFile","CFBundleIconName"):
                    for item in v if isinstance(v,list) else [v]:
                        if isinstance(item,str): names.add(pathlib.PurePosixPath(item).stem.lower())
                elif isinstance(v,(list,dict)): walk(v)
        elif isinstance(obj,list):
            for v in obj: walk(v)
    walk(plist)
    return names

def best_icon(z, root, plist, hint=None):
    names = icon_names(plist)
    best, score = None, (0,0)
    for info in z.infolist():
        p = info.filename
        base = pathlib.PurePosixPath(p).name
        stem = pathlib.PurePosixPath(base).stem.lower()
        direct = p.startswith(root) and "/" not in p[len(root):]
        match = (direct and (base == hint or any(stem == n or stem.startswith(n+"@") or stem.startswith(n+"~") or (n=="appicon" and stem.startswith(n)) for n in names) or re.match(r"^(appicon|icon)(?:[0-9@_~.-]|$)",stem))) or p in ("iTunesArtwork","iTunesArtwork@2x")
        if not match or info.file_size > 25*1024*1024 or info.is_dir(): continue
        try:
            im = decode_icon(z.read(info))
            w,h = im.size
            if min(w,h)<32 or max(w,h)>4096 or max(w,h)/min(w,h)>1.2: continue
            rank = (min(w,h), int(base==hint))
            if rank>score: best,score=im,rank
        except Exception as e:
            print("Icon skipped:",base,type(e).__name__)
    return best

def version_key(value):
    # Apple marketing versions and build numbers are normally dot-separated integers.
    value=str(value).strip()
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)*",value):
        return None
    parts=[int(p) for p in value.split(".")]
    while len(parts)>1 and parts[-1]==0: parts.pop()
    return tuple(parts)

def compare_versions(a,b):
    for key in ("version","buildVersion"):
        x,y=version_key(a.get(key,"")),version_key(b.get(key,""))
        if x is None or y is None:
            if str(a.get(key,""))==str(b.get(key,"")): continue
            return None
        if x!=y: return 1 if x>y else -1
    return 0

def variant_tags(name):
    return set(re.findall(r"\b(?:pro|plus|premium|lite|noads|no[ _-]+ads|mod|modified|gold|beta)\b",str(name).casefold().replace("+"," plus ")))

def sort_history(versions):
    # Unrecognized version syntax is retained but not used to promote an app.
    return sorted(versions,key=lambda v:(version_key(v.get("version")) or (),version_key(v.get("buildVersion")) or ()),reverse=True)

def main():
    release=json.loads(gh("api",f"repos/{REPO}/releases/tags/{TAG}"))
    if release["draft"]: raise RuntimeError("Release is a draft")
    assets=json.loads(gh("api","--paginate","--slurp",f"repos/{REPO}/releases/{release['id']}/assets?per_page=100"))
    assets=sorted((a for page in assets for a in page if a["state"]=="uploaded" and a["name"].lower().endswith(".ipa")),key=lambda a:(a["created_at"],a["id"]))
    artwork_assets={a["name"]:a for page in json.loads(gh("api","--paginate","--slurp",f"repos/{REPO}/releases/{release['id']}/assets?per_page=100")) for a in page if a["state"]=="uploaded" and a["name"].endswith(".artwork.png") and a["size"]<=25*1024*1024}
    catalog=json.loads((ROOT/"catalog.json").read_text())
    manifest_path=ROOT/"repo.json"
    state_path=ROOT/"published-assets.json"
    manifest=json.loads(manifest_path.read_text())
    state=json.loads(state_path.read_text()) if state_path.exists() else {}
    entries={a["bundleIdentifier"]:a for a in manifest["apps"]}
    review_path=ROOT/"review-queue.json"
    review=json.loads(review_path.read_text()) if review_path.exists() else {}
    known_urls={v.get("downloadURL") for a in entries.values() for v in [a,*a.get("versions",[])]}
    (ROOT/"icons").mkdir(exist_ok=True)
    errors=[]
    with tempfile.TemporaryDirectory() as tmp:
        for asset in assets:
            aid=str(asset["id"])
            url=asset["browser_download_url"]
            digest=asset.get("digest") or str(asset["size"])
            if state.get(aid)==digest: continue
            if aid not in state and url in known_urls:
                state[aid]=digest
                continue
            path=pathlib.Path(tmp)/"package.ipa"
            try:
                subprocess.run(["gh","release","download",TAG,"--repo",REPO,"--pattern",asset["name"],"--output",str(path)],check=True)
                if path.stat().st_size!=asset["size"]: raise ValueError("size mismatch")
                if asset.get("digest","").startswith("sha256:"):
                    with path.open("rb") as f: sha=hashlib.file_digest(f,"sha256").hexdigest()
                    if "sha256:"+sha!=asset["digest"]: raise ValueError("SHA256 mismatch")
                with zipfile.ZipFile(path) as z:
                    pl=next(n for n in z.namelist() if re.fullmatch(r"Payload/[^/]+\.app/Info\.plist",n))
                    if z.getinfo(pl).file_size>4*1024*1024: raise ValueError("Info.plist too large")
                    d=plistlib.loads(z.read(pl))
                    bundle=str(d["CFBundleIdentifier"])
                    version=str(d["CFBundleShortVersionString"])
                    build=str(d.get("CFBundleVersion",version))
                    row=next((r for r in catalog if r["bundleIdentifier"]==bundle and r["size"]==asset["size"]),{})
                    current=entries.get(bundle,{})
                    name=row.get("name") or d.get("CFBundleDisplayName") or d.get("CFBundleName") or bundle
                    name=str(name)
                    icon=best_icon(z,pl[:-10],d,row.get("iconFile"))
                slug=row.get("slug") or re.sub(r"[^a-z0-9]+","-",bundle.lower()).strip("-")[:64]+"-"+hashlib.sha256(bundle.encode()).hexdigest()[:8]
                iconurl=current.get("iconURL") or manifest["iconURL"]
                date=asset["created_at"][:10]
                osmin=str(d.get("MinimumOSVersion","10.0"))
                desc=name+" — "+version
                latest=dict(version=version,buildVersion=build,date=date,localizedDescription=desc,downloadURL=url,size=asset["size"],minOSVersion=osmin)
                if current:
                    previous=current.get("versions",[])
                    active=next((v for v in previous if v.get("downloadURL")==current.get("downloadURL")),dict(version=current.get("version"),buildVersion=""))
                    comparison=compare_versions(latest,active)
                    labels=variant_tags(name)
                    old_labels=variant_tags(current.get("name",""))
                    if labels!=old_labels or comparison is None or comparison==0:
                        reason="different variant labels for same bundle ID" if labels!=old_labels else ("unrecognized version/build syntax" if comparison is None else "different asset with same version/build")
                        review[aid]=dict(reason=reason,bundleIdentifier=bundle,name=name,version=version,buildVersion=build,downloadURL=url,assetName=asset["name"],currentName=current.get("name"),currentVersion=current.get("version"))
                        state[aid]=digest
                        print("Review required:",name,reason)
                        continue
                    if comparison<0:
                        if not any(compare_versions(latest,v)==0 for v in previous):
                            latest["localizedDescription"]=current.get("name",name)+" — "+version
                            current["versions"]=sort_history(previous+[latest])
                        state[aid]=digest
                        print("Older version retained:",name,version)
                        continue
                    name=current.get("name") or name
                    desc=name+" — "+version
                    latest["localizedDescription"]=desc
                if icon is not None:
                    filename=slug+".png"
                    icon.save(ROOT/"icons"/filename,optimize=True)
                    iconurl=RAW+"icons/"+filename
                    print("Icon:",name,icon.size)
                else:
                    print("No original icon found; using existing/source icon:",name)
                versions=[latest]+sort_history([v for v in current.get("versions",[]) if v.get("downloadURL")!=url and compare_versions(latest,v)!=0])
                current.update(dict(name=name,bundleIdentifier=bundle,developerName=current.get("developerName","Unknown"),localizedDescription=desc,iconURL=iconurl,version=version,versionDate=date,versionDescription=desc,downloadURL=url,size=asset["size"],minOSVersion=osmin,versions=versions))
                entries[bundle]=current
                state[aid]=digest
                print("Ready:",name,version)
            except Exception as e:
                errors.append(asset["name"]+": "+str(e))
                print("Failed:",errors[-1])
            finally:
                path.unlink(missing_ok=True)
    # Artwork is keyed to the exact active release asset, never just its display name.
    from urllib.parse import unquote
    import io
    for app in entries.values():
        name=unquote(app.get("downloadURL","").rsplit("/",1)[-1])
        side=name[:-4]+".artwork.png" if name.endswith(".ipa") else ""
        art=artwork_assets.get(side)
        if not art: continue
        key="artwork:"+str(art["id"])
        digest=art.get("digest") or str(art["size"])
        if state.get(key)==digest: continue
        try:
            raw=subprocess.check_output(["gh","api",f"repos/{REPO}/releases/assets/{art['id']}","-H","Accept: application/octet-stream"])
            im=Image.open(io.BytesIO(raw)).convert("RGBA")
            w,h=im.size
            if min(w,h)<128 or max(w,h)>4096 or max(w,h)/min(w,h)>1.2: raise ValueError("invalid artwork dimensions")
            filename="art-"+hashlib.sha256(app["bundleIdentifier"].encode()).hexdigest()[:20]+".png"
            im.save(ROOT/"icons"/filename,optimize=True)
            app["iconURL"]=RAW+"icons/"+filename
            state[key]=digest
        except Exception as e:
            errors.append(side+": "+str(e))
    # Editorial overrides survive re-indexing and apply to already published apps.
    override_path=ROOT/"app-overrides.json"
    overrides=json.loads(override_path.read_text()) if override_path.exists() else {}
    for bundle, override in overrides.items():
        app=entries.get(bundle)
        if not app: continue
        if override.get("name"):
            previous=app.get("name","")
            app["name"]=override["name"]
            if previous:
                for key in ("localizedDescription","versionDescription","subtitle"):
                    if isinstance(app.get(key),str):
                        app[key]=app[key].replace(previous,app["name"])
                for version in app.get("versions",[]):
                    if isinstance(version.get("localizedDescription"),str):
                        version["localizedDescription"]=version["localizedDescription"].replace(previous,app["name"])
        if override.get("iconURL"):
            app["iconURL"]=override["iconURL"]
    manifest["apps"]=list(entries.values())
    manifest_path.write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n")
    state_path.write_text(json.dumps(state,indent=2,sort_keys=True)+"\n")
    review_path.write_text(json.dumps(review,ensure_ascii=False,indent=2,sort_keys=True)+"\n")
    if errors:
        print("::error::Some assets were not indexed. Check the job log.")
        raise SystemExit(1)

if __name__=="__main__": main()
