"""Local authorized Telegram intake for Ufuq IPA. No secrets in GitHub."""
import asyncio, getpass, hashlib, json, os, pathlib, re, shutil, subprocess, tempfile, zipfile, plistlib
from telethon import TelegramClient
from PIL import Image, ImageOps
REPO="ufuq-official/ipa"
TAG="initial"
CHANNEL="ofuq_ipa"
HOME=pathlib.Path(os.environ["LOCALAPPDATA"])/"UfuqIPA"/"Telegram"
HOME.mkdir(parents=True,exist_ok=True)

def gh(*args):
    return subprocess.check_output(["gh",*args],text=True,encoding="utf-8")

def save(path,data):
    temp=path.with_suffix(".tmp")
    temp.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf-8")
    temp.replace(path)

def is_ipa(m):
    return bool(m.document and m.file and (m.file.name or "").lower().endswith(".ipa"))

def is_image(m):
    return bool(m.photo or (m.document and m.file and (m.file.mime_type or "").startswith("image/")))

def inspect(path):
    with zipfile.ZipFile(path) as z:
        p=next(n for n in z.namelist() if re.fullmatch(r"Payload/[^/]+\.app/Info\.plist",n))
        if z.getinfo(p).file_size>4*1024*1024: raise ValueError("Info.plist too large")
        d=plistlib.loads(z.read(p))
        return d["CFBundleIdentifier"],d["CFBundleShortVersionString"]

def ask_credentials():
    # Windows Forms works even when the Python installation omits Tk.
    # Capture the result locally without printing or passing credentials as arguments.
    dialog=pathlib.Path(__file__).resolve().with_name("Telegram-API-Setup.ps1")
    p=subprocess.run(["powershell.exe","-NoProfile","-STA","-ExecutionPolicy","RemoteSigned","-File",str(dialog)],capture_output=True,text=True,encoding="utf-8")
    if p.returncode==2:
        return None
    if p.returncode!=0:
        raise RuntimeError("API setup window could not open. If the downloaded script is blocked, review it and use Properties > Unblock.")
    try:
        cfg=json.loads(p.stdout)
        if not isinstance(cfg["api_id"],int) or cfg["api_id"]<=0 or not re.fullmatch(r"[0-9a-fA-F]{32}",cfg["api_hash"]):
            raise ValueError()
    except (ValueError,KeyError,TypeError):
        raise RuntimeError("Invalid API setup result.") from None
    return cfg

async def main():
    if not shutil.which("gh"): raise RuntimeError("Install GitHub CLI and run gh auth login first.")
    if json.loads(gh("api",f"repos/{REPO}"))["permissions"]["push"] is not True:
        raise RuntimeError("GitHub account has no write access")
    cfgpath=HOME/"credentials.json"
    if cfgpath.exists():
        cfg=json.loads(cfgpath.read_text(encoding="utf-8"))
    else:
        cfg=ask_credentials()
        if cfg is None: return
        save(cfgpath,cfg)
    print("Only your own @ofuq_ipa channel is enabled. Mark authorized IPA posts with #publish.")
    print("The marker authorizes public redistribution of the file AND any associated artwork.")
    if input("Confirm this policy (type YES): ").strip()!="YES": return
    statepath=HOME/"processed.json"
    state=json.loads(statepath.read_text(encoding="utf-8")) if statepath.exists() else {}
    async with TelegramClient(str(HOME/"account"),cfg["api_id"],cfg["api_hash"]) as client:
        channel=await client.get_entity(CHANNEL)
        if not getattr(channel,"creator",False) and not getattr(channel,"admin_rights",None):
            raise RuntimeError("Sign in as an administrator of @ofuq_ipa.")
        if getattr(channel,"noforwards",False): raise RuntimeError("Protected channel: intake disabled.")
        while True:
            release=json.loads(gh("api",f"repos/{REPO}/releases/tags/{TAG}"))
            if release["draft"]: raise RuntimeError("Target release is a draft")
            pages=json.loads(gh("api","--paginate","--slurp",f"repos/{REPO}/releases/{release['id']}/assets?per_page=100"))
            assets={a["name"]:a for page in pages for a in page if a["state"]=="uploaded"}
            digests={a.get("digest"):a["name"] for a in assets.values() if a.get("digest")}
            changed=False
            messages=[m async for m in client.iter_messages(channel,limit=200)]
            for m in reversed(messages):
                key=str(m.id)
                if key in state or not is_ipa(m) or getattr(m,"noforwards",False): continue
                group=[q for q in messages if m.grouped_id and q.grouped_id==m.grouped_id] or [m]
                if any(getattr(q,"noforwards",False) for q in group): continue
                if not any(re.search(r"(?<!\w)#publish\b",q.raw_text or "",re.I) for q in group): continue
                if m.file.size is None or not 0<m.file.size<2*1024**3:
                    print("Skipped: unsupported size",m.id);continue
                try:
                    with tempfile.TemporaryDirectory(dir=HOME) as td:
                        folder=pathlib.Path(td); path=folder/"download.ipa"
                        print("Downloading:",m.file.name,flush=True)
                        result=await client.download_media(m,file=str(path))
                        if not result or path.stat().st_size!=m.file.size: raise ValueError("Incomplete download")
                        bundle,version=inspect(path)
                        with path.open("rb") as f: digest=hashlib.file_digest(f,"sha256").hexdigest()
                        name=digests.get("sha256:"+digest) or ("ufuq-"+digest+".ipa")
                        if name not in assets:
                            target=folder/name;path.rename(target)
                            gh("release","upload",TAG,str(target),"--repo",REPO)
                            assets[name]={};digests["sha256:"+digest]=name;changed=True
                        # Associate artwork only when the album identifies a single IPA.
                        photos=[q for q in group if is_image(q) and (q.photo or (q.file.size or 0)<=25*1024*1024)]
                        if len([q for q in group if is_ipa(q)])==1 and photos:
                            best=None
                            for q in photos:
                                try:
                                    raw=await client.download_media(q,file=bytes)
                                    if not raw or len(raw)>25*1024*1024: continue
                                    from io import BytesIO
                                    im=ImageOps.exif_transpose(Image.open(BytesIO(raw)))
                                    w,h=im.size
                                    if min(w,h)<128 or max(w,h)>4096 or max(w,h)/min(w,h)>1.2: continue
                                    if best is None or min(im.size)>min(best.size): best=im.convert("RGBA")
                                except Exception: continue
                            if best is not None:
                                side=name[:-4]+".artwork.png"
                                if side not in assets:
                                    best.save(folder/side,optimize=True)
                                    gh("release","upload",TAG,str(folder/side),"--repo",REPO)
                                    assets[side]={};changed=True
                        state[key]={"asset":name,"bundle":bundle,"version":version,"sync_pending":True}
                        save(statepath,state)
                        print("Published asset:",bundle,version,flush=True)
                except Exception as e:
                    print("Failed message",m.id,type(e).__name__,flush=True)
            if changed or any(v.get("sync_pending") for v in state.values()):
                gh("workflow","run","sync-catalog.yml","--ref","main","--repo",REPO)
                for v in state.values():v["sync_pending"]=False
                save(statepath,state)
                print("Source synchronization requested. Check GitHub Actions.")
            print("Scan complete. Next scan in five minutes. Ctrl+C to stop.",flush=True)
            await asyncio.sleep(300)

if __name__=="__main__":
    try: asyncio.run(main())
    except KeyboardInterrupt: print("Stopped.")
