"""Local MTProto route selection. No proxy credentials are logged or published."""
import asyncio, base64, binascii, pathlib, re, subprocess, time
from dataclasses import dataclass
from urllib.parse import urlsplit, parse_qs
from telethon import TelegramClient, connection, errors
from telethon.tl.functions.help import GetConfigRequest

@dataclass(frozen=True)
class Route:
    host: str
    port: int
    secret: str
    mode: str
    @property
    def label(self): return f"{self.host}:{self.port}"
    def options(self):
        cls=connection.ConnectionTcpMTProxyRandomizedIntermediate if self.mode=="dd" else connection.ConnectionTcpMTProxyAbridged
        return {"connection":cls,"proxy":(self.host,self.port,self.secret)}

def parse_routes(text):
    routes=[]; seen=set(); skipped={"fake_tls":0,"webproxy":0,"invalid":0,"duplicate":0}
    for link in re.findall(r"https?://t\.me/(?:proxy|webproxy)\?[^\s<>\"']+",text,re.I):
        try:
            u=urlsplit(link)
            if u.path.lower()=="/webproxy":
                skipped["webproxy"]+=1;continue
            q=parse_qs(u.query,strict_parsing=True)
            host=q["server"][0].lower().rstrip(".")
            port=int(q["port"][0])
            token=q["secret"][0]
            if not re.fullmatch(r"[a-z0-9.-]+",host) or not 0<port<65536: raise ValueError()
            if re.fullmatch(r"[0-9a-fA-F]+",token) and len(token)%2==0:
                raw=bytes.fromhex(token)
            else:
                raw=base64.b64decode(token+"="*(-len(token)%4),altchars=b"-_",validate=True)
            if len(raw)>17 and raw[0]==0xee:
                skipped["fake_tls"]+=1;continue
            if len(raw)==17 and raw[0]==0xdd:
                route=Route(host,port,raw.hex(),"dd")
            elif len(raw)==16:
                # Force URL-safe base64 encoding so Telethon cannot strip a
                # leading dd/ee byte from an ordinary 16-byte secret.
                encoded=base64.b64encode(raw).decode()
                route=Route(host,port,encoded,"plain")
            else: raise ValueError()
            if route in seen: skipped["duplicate"]+=1;continue
            seen.add(route);routes.append(route)
        except (ValueError,KeyError,IndexError,binascii.Error):
            skipped["invalid"]+=1
    return routes,skipped

def local_routes(home):
    path=home/"proxies.txt"
    if not path.exists():
        path.write_text("",encoding="utf-8")
    if not path.read_bytes().strip():
        print("Paste your Telegram proxy links into Notepad, save (Ctrl+S), then close Notepad.",flush=True)
        subprocess.run(["notepad.exe",str(path)],check=False)
    raw=path.read_bytes()
    text=raw.decode("utf-16" if raw.startswith((b"\xff\xfe",b"\xfe\xff")) else "utf-8-sig")
    routes,skipped=parse_routes(text)
    print(f"Supported unique proxies: {len(routes)} | skipped: {skipped}",flush=True)
    if not routes:
        raise RuntimeError("No supported MTProto links. Add plain/dd links to proxies.txt, or use direct mode with a trusted VPN.")
    return routes

class RotateProxy(ConnectionError):
    pass

def safe_error(exc):
    message=getattr(exc,"message","")
    return type(exc).__name__ + (": "+message if isinstance(message,str) and re.fullmatch(r"[A-Z][A-Z0-9_]{1,80}",message) else "")

def route_failure(exc):
    # Only connection-stage errors are eligible for failover.
    # Do not rotate around API credential errors or rate limits.
    message=str(getattr(exc,"message","")).upper()
    if isinstance(exc,errors.FloodError) or "API_ID" in message or "API_HASH" in message or "FLOOD" in message:
        return False
    return isinstance(exc,(OSError,asyncio.TimeoutError,ValueError,errors.BadRequestError,errors.ServerError))

class ProxyPool:
    def __init__(self,routes,cfg,session):
        self.routes=routes
        self.cfg=cfg
        self.session=session
        self.cooldown={}
        self.active=None
        self.preferred=None
        self.previous=None
        self.last_switch=0
        self.tcp={}
    async def rank(self):
        sem=asyncio.Semaphore(12)
        async def test(route):
            if route is None:return route,0.0
            async with sem:
                start=time.monotonic()
                writer=None
                try:
                    _,writer=await asyncio.wait_for(asyncio.open_connection(route.host,route.port),2.5)
                    return route,(time.monotonic()-start)*1000
                except (OSError,asyncio.TimeoutError):return route,float("inf")
                finally:
                    if writer:
                        writer.close()
                        try: await asyncio.wait_for(writer.wait_closed(),1)
                        except (OSError,asyncio.TimeoutError):pass
        result=await asyncio.gather(*(test(r) for r in self.routes))
        self.tcp=dict(result)
        return sorted((r for r,ms in result if ms!=float("inf") and self.cooldown.get(r,0)<=time.monotonic()),key=lambda r:self.tcp[r])
    @staticmethod
    async def ping(client):
        start=time.monotonic()
        await asyncio.wait_for(client(GetConfigRequest()),12)
        return (time.monotonic()-start)*1000
    async def open_one(self,route):
        options=route.options() if route is not None else {}
        client=TelegramClient(self.session,self.cfg["api_id"],self.cfg["api_hash"],timeout=8,connection_retries=0,request_retries=1,raise_last_call_error=True,auto_reconnect=False,receive_updates=True,flood_sleep_threshold=0,**options)
        try:
            await asyncio.wait_for(client.connect(),20)
            ms=await self.ping(client)
            return client,ms
        except BaseException:
            await client.disconnect()
            raise
    async def connect(self):
        ranked=await self.rank()
        if self.preferred in ranked and self.preferred is not None:
            ranked.remove(self.preferred);ranked.insert(0,self.preferred)
        for route in ranked:
            label=route.label if route else "Direct / VPN"
            print("Testing Telegram route:",label,flush=True)
            try:
                client,ms=await self.open_one(route)
            except Exception as exc:
                if not route_failure(exc): raise
                print("Route rejected:",label,safe_error(exc),flush=True)
                self.cooldown[route]=time.monotonic()+60
                continue
            # An idle optimization is accepted only after an actual Telegram ping.
            if self.previous and route!=self.previous[0] and ms>=self.previous[1]*0.85:
                old=self.previous[0]
                self.previous=None;self.preferred=None
                self.cooldown[route]=time.monotonic()+120
                await client.disconnect()
                try:
                    client,ms=await self.open_one(old);route=old
                except Exception as exc:
                    if not route_failure(exc): raise
                    print("Previous route unavailable:",safe_error(exc),flush=True)
                    self.cooldown[old]=time.monotonic()+60
                    continue
            self.active=route;self.preferred=None;self.previous=None
            self.last_switch=time.monotonic()
            print(f"[OK] Telegram route {route.label if route else 'Direct / VPN'} | RPC {ms:.0f} ms",flush=True)
            return client
        raise RotateProxy("No working Telegram route found; retrying in 20 seconds.")
    async def idle(self,client,seconds=300):
        end=time.monotonic()+seconds
        while time.monotonic()<end:
            await asyncio.sleep(min(20,max(0,end-time.monotonic())))
            try:
                ms=await self.ping(client)
            except Exception as exc:
                if not route_failure(exc): raise
                self.failed()
                raise RotateProxy("Telegram health check failed: "+safe_error(exc)) from None
            ranked=await self.rank()
            print(f"Telegram RPC ping: {ms:.0f} ms | reachable candidate endpoints: {len(ranked)}",flush=True)
            if self.active is None or not ranked or time.monotonic()-self.last_switch<120:continue
            best=ranked[0]
            current_tcp=self.tcp.get(self.active,float("inf"))
            if best!=self.active and self.tcp[best]+30<current_tcp*0.7:
                self.preferred=best;self.previous=(self.active,ms)
                raise RotateProxy("Checking a potentially faster route between downloads.")
    def failed(self):
        if self.active is not None and self.previous is None:
            self.cooldown[self.active]=time.monotonic()+60
