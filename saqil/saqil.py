#!/usr/bin/env python3
"""صَقْل by Thamer - self-hosted video/image studio. Needs: Python 3.9+, ffmpeg.
Run:  SAQIL_PASSWORD='long-password' python3 saqil.py        -> http://127.0.0.1:8777
"""
import base64, hmac, json, os, queue, shutil, subprocess, tempfile, threading, time, uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlsplit

HOST = os.getenv("SAQIL_HOST", "127.0.0.1")
PORT = int(os.getenv("SAQIL_PORT", "8777"))
PASSWORD = os.getenv("SAQIL_PASSWORD", "")
PUBLIC = os.getenv("SAQIL_PUBLIC") == "1"  # open to everyone, no password, strict limits
if PUBLIC:
    PASSWORD = ""
MAX_BYTES = int(os.getenv("SAQIL_PUBLIC_MB", "200") if PUBLIC else os.getenv("SAQIL_MAX_MB", "1024")) << 20
KEEP_SECONDS = 3600 if PUBLIC else 6 * 3600
MAX_SECONDS, MAX_PIXELS, MAX_QUEUE, PER_VISITOR, JOB_TIMEOUT = 180, 4096 * 2304, 6, 2, 1800
WORK = Path(os.getenv("SAQIL_DIR", tempfile.gettempdir() + "/saqil"))
# only real media containers: blocks playlist tricks that would read server files
SAFE = ["-protocol_whitelist", "file", "-format_whitelist",
        "mov,matroska,avi,mp3,wav,ogg,flac,aac,gif,image2,png_pipe,jpeg_pipe,webp_pipe"]
jobs, todo, lock = {}, queue.Queue(), threading.Lock()


def probe(path):
    out = subprocess.run(["ffprobe", "-v", "error", *SAFE, "-show_streams", "-show_format", "-of", "json", str(path)],
                         capture_output=True, text=True, timeout=60)
    if out.returncode:
        raise ValueError("الملف مو فيديو أو صورة مدعومة")
    data = json.loads(out.stdout)
    video = next((s for s in data["streams"] if s["codec_type"] == "video"), None)
    audio = any(s["codec_type"] == "audio" for s in data["streams"])
    return video, audio, float(data.get("format", {}).get("duration") or 0)


def num(o, key, default, low, high):
    try:
        value = float(o.get(key) or default)
    except ValueError:
        return default
    return min(high, max(low, value)) if value == value else default


def scale_filter(short):
    # short side becomes exactly the chosen value (up or down), even dimensions
    return (f"scale=w='if(lt(iw,ih),{short},-2)':h='if(lt(iw,ih),-2,{short})':flags=lanczos,"
            "scale=trunc(iw/2)*2:trunc(ih/2)*2")


def look(o):
    """Denoise, colour and sharpening filters shared by video and images."""
    f = []
    noise = {"light": "hqdn3d=2:1.5:3:2.5", "strong": "hqdn3d=6:4:8:6"}.get(o.get("denoise"))
    if noise:
        f.append(noise)
    if o.get("color") == "hdr":  # local contrast ("clarity") + vibrance + fine detail
        f += ["unsharp=13:13:0.9:13:13:0", "vibrance=intensity=0.35", "eq=contrast=1.08:saturation=1.12", "cas=0.5"]
    color = {"natural": "eq=contrast=1.04:saturation=1.08", "vivid": "eq=contrast=1.12:saturation=1.3",
             "cinema": "eq=contrast=1.1:saturation=0.9:gamma=0.97", "night": "eq=brightness=0.04:gamma=1.25:saturation=1.05",
             "bw": "hue=s=0,eq=contrast=1.12"}.get(o.get("color"))
    if color:
        f.append(color)
    sharp = num(o, "sharp", 0, 0, 1)
    if sharp:
        f.append(f"cas={sharp}")
    return f


def build(o, src, out_dir):
    """Turn options into (list of ffmpeg commands, output file, expected seconds)."""
    video, audio, duration = probe(src)
    tool = o.get("tool", "video")
    if PUBLIC:
        if video and video.get("width", 0) * video.get("height", 0) > MAX_PIXELS:
            raise ValueError("الأبعاد أكبر من المسموح")
        if duration > MAX_SECONDS:
            raise ValueError(f"أقصى طول للمقطع {MAX_SECONDS // 60} دقائق")
        if video and video.get("width", 0) * video.get("height", 0) * num(o, "upscale", 1, 1, 4) ** 2 > 40_000_000 \
                and tool == "image":
            raise ValueError("الصورة بعد التكبير أكبر من المسموح")
    start = num(o, "from", 0, 0, 86400)
    end = num(o, "to", 0, 0, 86400)
    if end and end <= start:
        raise ValueError("أوقات القص غلط")
    cut = (["-ss", str(start)] if start else []) + (["-to", str(end)] if end else [])
    length = max(0.1, (end or duration) - start)
    base = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-progress", "pipe:1"]
    inp = [*cut, *SAFE, "-i", str(src)]
    if tool != "audio" and not video:
        raise ValueError("ما فيه صورة في الملف")

    if tool == "image":
        kind = o.get("format") if o.get("format") in ("jpg", "png", "webp") else "jpg"
        f = look(o)
        k = num(o, "upscale", 1, 1, 4)
        if k > 1:
            f.insert(0, f"scale=iw*{k}:ih*{k}:flags=lanczos")
        out = out_dir / f"saqil.{kind}"
        q = {"jpg": ["-q:v", "2"], "png": [], "webp": ["-quality", "92"]}[kind]
        return [base + [*SAFE, "-i", str(src), *(["-vf", ",".join(f)] if f else []), "-frames:v", "1", *q, str(out)]], out, 1

    if tool == "audio":
        if not audio:
            raise ValueError("المقطع ما فيه صوت")
        out = out_dir / "saqil.mp3"
        return [base + inp + ["-vn", "-c:a", "libmp3lame", "-q:a", "2", str(out)]], out, length

    if tool == "gif":
        out = out_dir / "saqil.gif"
        graph = "fps=12,scale='min(480,iw)':-2:flags=lanczos,split[a][b];[a]palettegen[p];[b][p]paletteuse"
        return [base + inp + ["-filter_complex", graph, str(out)]], out, length

    f = []
    stream = video.get("color_transfer")
    if stream in ("smpte2084", "arib-std-b67"):  # HDR phone footage -> normal colours
        f.append("zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=hable:desat=0,"
                 "zscale=t=bt709:m=bt709:r=tv,format=yuv420p")
    if o.get("stabilize") == "1":
        f.append("deshake")
    f += look(o)
    res = int(num(o, "res", 0, 0, 2160))
    if o.get("shape") == "vertical":
        w = res or 1080
        h = int(w * 16 / 9) // 2 * 2
        f.append(f"split[a][b];[a]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},gblur=sigma=30[bg];"
                 f"[b]scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2:flags=lanczos[fg];"
                 "[bg][fg]overlay=(W-w)/2:(H-h)/2")
    elif res:
        f.append(scale_filter(res))
    else:
        f.append("scale=trunc(iw/2)*2:trunc(ih/2)*2")
    speed = num(o, "speed", 1, 0.5, 2)
    if speed != 1:
        f.append(f"setpts=PTS/{speed}")
    if o.get("fps") in ("60m", "60f"):  # motion-compensated (slow) or blended (fast)
        f.append("minterpolate=fps=60:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1" if o["fps"] == "60m"
                 else "framerate=fps=60")
    elif o.get("fps") == "30":
        f.append("fps=30")
    f.append("format=yuv420p")

    af = []
    if audio and o.get("sound") != "mute":
        if o.get("cleanaudio") == "1":
            af.append("afftdn=nf=-25")
        if o.get("loud") == "1":
            af.append("loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000")
        if speed != 1:
            af.append(f"atempo={speed}")
        acodec = ["-map", "0:a:0", *(["-af", ",".join(af)] if af else []), "-c:a", "aac", "-b:a", "192k"]
    else:
        acodec = ["-an"]

    out = out_dir / "saqil.mp4"
    out_length = length / speed
    size_mb = num(o, "size", 0, 0, 4000)
    if size_mb:  # fit under a size limit
        kbps = int(size_mb * 8192 * 0.94 / out_length - (192 if acodec != ["-an"] else 0))
        if kbps < 100:
            raise ValueError("الحجم المطلوب صغير جداً على طول المقطع")
        rate = ["-b:v", f"{kbps}k", "-maxrate", f"{kbps}k", "-bufsize", f"{kbps * 2}k"]
    else:
        rate = ["-crf", {"max": "16", "high": "19", "small": "25"}.get(o.get("quality"), "19")]
    graph = "[0:v:0]" + ",".join(f) + "[v]"
    cmd = base + inp + ["-filter_complex", graph, "-map", "[v]", *acodec, "-c:v", "libx264", "-preset", "veryfast" if res > 1080 else "medium",  # large frames need less memory and time
                        
                        *rate, "-movflags", "+faststart", "-map_metadata", "-1", str(out)]
    return [cmd], out, out_length


def worker():
    while True:
        job = jobs.get(todo.get())
        if not job or job["state"] != "waiting":
            continue
        try:
            cmds, out, seconds = build(job["opts"], job["src"], job["dir"])
            for cmd in cmds:
                with lock:
                    if job["state"] == "cancelled":
                        break
                    errors = open(job["dir"] / "log.txt", "w+")
                    job["proc"] = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=errors, text=True)
                    job["state"] = "running"
                timer = threading.Timer(JOB_TIMEOUT if PUBLIC else 6 * 3600, job["proc"].kill)
                timer.start()
                for line in job["proc"].stdout:
                    key, _, value = line.strip().partition("=")
                    if key == "out_time_us" and value.isdigit():
                        job["progress"] = min(0.99, int(value) / 1e6 / seconds)
                code = job["proc"].wait()
                timer.cancel()
                errors.seek(0)
                tail = errors.read()[-300:].replace(str(job["dir"]), "")
                errors.close()
                if code and job["state"] != "cancelled":
                    raise ValueError("فشلت المعالجة: " + tail)
            if job["state"] != "cancelled":
                v = probe(out)[0]
                info = ""
                if v and out.suffix != ".mp3":
                    info = f"{v['width']}×{v['height']}"
                    if out.suffix == ".mp4":
                        top, _, bottom = v.get("r_frame_rate", "0/1").partition("/")
                        info += f" · {round(int(top) / max(1, int(bottom or 1)))} إطار"
                job.update(state="done", progress=1, out=out, size=out.stat().st_size, info=info)
        except Exception as error:
            job.update(state="error", error=str(error))


def cleanup():
    while True:
        time.sleep(300)
        for key, job in list(jobs.items()):
            if time.time() - job["born"] > KEEP_SECONDS and job["state"] != "running":
                shutil.rmtree(job["dir"], ignore_errors=True)
                jobs.pop(key, None)


PAGE = r"""<!DOCTYPE html><html lang="ar" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>صَقْل by Thamer</title><style>
:root{color-scheme:dark}body{margin:0;background:#0b0f14;color:#e8eef5;font:16px/1.6 system-ui,sans-serif}
main{max-width:620px;margin:auto;padding:18px}h1{margin:0;color:#5eead4}h1 small,small{color:#93a4b8;font-size:14px}
nav{display:grid;grid-template-columns:repeat(5,1fr);gap:6px;margin:12px 0}
button,select,input{font:inherit;box-sizing:border-box;border-radius:10px;border:1px solid #2b3645;background:#141b24;color:inherit;padding:10px}
button{cursor:pointer}nav button{padding:8px 2px}nav button[aria-pressed=true],#go,a.save{background:#14b8a6;color:#04201c;font-weight:700;border:0}
.card,.job{background:#141b24;border-radius:14px;padding:14px;margin-top:12px}.card select,.card input{width:100%;background:#0b0f14}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:10px}label{display:block;font-size:14px}
#go{width:100%;margin-top:14px;padding:14px}progress{width:100%}a.save{display:inline-block;padding:8px 18px;border-radius:10px;text-decoration:none;margin-inline-end:8px}
[hidden]{display:none!important}
</style></head><body><main>
<h1>صَقْل <small>by Thamer</small></h1>
<nav></nav>
<div class="card">
<input type="file" id="files" multiple>
<small>تقدر تختار أكثر من ملف وتنضاف للطابور.</small>
<div class="grid" id="opts">
<label data-for="video">الدقة<select name="res"><option value="0">الأصلية</option><option value="720">720</option><option value="1080">1080</option><option value="1440">1440</option><option value="2160">4K</option></select></label>
<label data-for="video">المقاس<select name="shape"><option value="">الأصلي</option><option value="vertical">طولي 9:16</option></select></label>
<label data-for="video">الإطارات<select name="fps"><option value="">الأصلية</option><option value="30">30</option><option value="60f">60 سريع (دمج)</option><option value="60m">60 بتتبع الحركة (بطيء)</option></select></label>
<label data-for="video">جودة الملف<select name="quality"><option value="max">أعلى</option><option value="high" selected>عالية</option><option value="small">حجم أصغر</option></select></label>
<label data-for="video image">الألوان<select name="color"><option value="">بدون تغيير</option><option value="hdr">لمعة HDR</option><option value="natural">طبيعي</option><option value="vivid">قوي</option><option value="cinema">سينمائي</option><option value="night">إضاءة ليلية</option><option value="bw">أبيض وأسود</option></select></label>
<label data-for="video image">إزالة التشويش<select name="denoise"><option value="">بدون</option><option value="light">خفيف</option><option value="strong">قوي</option></select></label>
<label data-for="video image">الحدة<select name="sharp"><option value="0">بدون</option><option value="0.3">خفيفة</option><option value="0.6">متوسطة</option><option value="0.9">قوية</option></select></label>
<label data-for="video">تثبيت الاهتزاز<select name="stabilize"><option value="">لا</option><option value="1">نعم</option></select></label>
<label data-for="video">السرعة<select name="speed"><option value="0.5">0.5×</option><option value="1" selected>عادية</option><option value="1.5">1.5×</option><option value="2">2×</option></select></label>
<label data-for="video">الصوت<select name="sound"><option value="">إبقاء</option><option value="mute">حذف</option></select></label>
<label data-for="video">تنقية الصوت<select name="cleanaudio"><option value="">لا</option><option value="1">نعم</option></select></label>
<label data-for="video">توحيد مستوى الصوت<select name="loud"><option value="">لا</option><option value="1">نعم</option></select></label>
<label data-for="video">أقصى حجم (م.ب)<input name="size" type="number" min="1" placeholder="بدون حد"></label>
<label data-for="image">التكبير<select name="upscale"><option value="1">بدون</option><option value="2">2×</option><option value="4">4×</option></select></label>
<label data-for="image">الصيغة<select name="format"><option>jpg</option><option>png</option><option>webp</option></select></label>
<label data-for="video gif audio">قص من (ثانية)<input name="from" type="number" min="0" step="0.1"></label>
<label data-for="video gif audio">إلى (ثانية)<input name="to" type="number" min="0" step="0.1"></label>
</div>
<button id="go">ابدأ</button><div id="msg" role="status"></div>
</div>
<div id="jobs"></div>
</main><script>
const $=s=>document.querySelector(s), TABS={video:'فيديو',image:'صور',gif:'GIF',audio:'صوت MP3',compress:'ضغط'};
let tab='video';
function show(t){tab=t;
  document.querySelectorAll('nav button').forEach(b=>b.setAttribute('aria-pressed',b.dataset.t===t));
  const eff=t==='compress'?'video':t;
  document.querySelectorAll('#opts label').forEach(l=>{const name=l.querySelector('[name]').name;
    l.hidden=t==='compress'?!['size','quality','res','from','to'].includes(name):!l.dataset.for.split(' ').includes(eff)});
  if(t==='compress'){$('[name=res]').value='0';$('[name=quality]').value='small'}}
for(const [k,v] of Object.entries(TABS)){const b=document.createElement('button');b.textContent=v;b.dataset.t=k;b.onclick=()=>show(k);$('nav').append(b)}
show('video');
const api=(url,o={})=>fetch(url,{...o,headers:{'X-Saqil':'1'}});
function options(){const p=new URLSearchParams({tool:tab==='compress'?'video':tab});
  document.querySelectorAll('#opts label:not([hidden]) [name]').forEach(e=>p.set(e.name,e.value));return p}
function card(name){const d=document.createElement('div');d.className='job';
  d.innerHTML='<b></b><progress max="1" value="0"></progress><div class="s">جاري الرفع…</div><a class="save" hidden>حفظ</a><button type="button">إلغاء</button>';
  d.querySelector('b').textContent=name;$('#jobs').prepend(d);return d}
function send(file,params){const d=card(file.name), bar=d.querySelector('progress'), s=d.querySelector('.s'), x=new XMLHttpRequest(), stop=d.querySelector('button');
  params.set('name',file.name);x.open('POST','api/jobs?'+params);x.setRequestHeader('X-Saqil','1');stop.onclick=()=>x.abort();
  x.upload.onprogress=e=>bar.value=e.loaded/e.total;
  x.onabort=()=>s.textContent='تم الإلغاء';x.onerror=()=>s.textContent='انقطع الرفع';
  x.onload=()=>{let r;try{r=JSON.parse(x.responseText)}catch{r={error:'خطأ '+x.status}}
    if(!r.id){s.textContent=r.error;return}
    stop.onclick=()=>api('api/jobs/'+r.id,{method:'DELETE'});watch(r.id,d,file.name)};
  x.send(file)}
async function watch(id,d,name){const s=d.querySelector('.s');let j;
  try{j=await(await api('api/jobs/'+id)).json()}catch{return setTimeout(()=>watch(id,d,name),3000)}
  d.querySelector('progress').value=j.progress||0;
  s.textContent={waiting:'في الطابور',running:'جاري المعالجة '+Math.round(j.progress*100)+'%',done:'جاهز ✓ '+(j.info?j.info+' · ':'')+(j.size/1048576).toFixed(1)+' م.ب',cancelled:'تم الإلغاء',error:j.error}[j.state]||j.error;
  if(j.state==='waiting'||j.state==='running')return setTimeout(()=>watch(id,d,name),1000);
  d.querySelector('button').hidden=true;
  if(j.state==='done'){const a=d.querySelector('a');a.href='api/jobs/'+id+'/file';a.hidden=false}}
$('#go').onclick=()=>{const f=[...$('#files').files];$('#msg').textContent=f.length?'':'اختر ملف أول';
  if(tab==='compress'&&!$('[name=size]').value&&f.length)$('#msg').textContent='بدون حد للحجم: بينضغط بجودة "حجم أصغر"';
  f.forEach(file=>send(file,options()))};
</script></body></html>"""


class Handler(BaseHTTPRequestHandler):
    timeout = 60  # drops stalled connections

    def reply(self, code, body, kind="application/json", extra=()):
        data = body if isinstance(body, bytes) else (body if isinstance(body, str) else json.dumps(body)).encode()
        self.send_response(code)
        for k, v in (("Content-Type", kind), ("Content-Length", str(len(data))), ("X-Content-Type-Options", "nosniff"),
                     ("X-Frame-Options", "DENY"), *extra):
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def allowed(self, needs_header=False):
        if PASSWORD:
            try:
                given = base64.b64decode(self.headers.get("Authorization", "")[6:]).decode().partition(":")[2]
            except Exception:
                given = ""
            if not hmac.compare_digest(given.encode(), PASSWORD.encode()):
                time.sleep(1 if given else 0)
                self.reply(401, {"error": "كلمة المرور"}, extra=[("WWW-Authenticate", 'Basic realm="Saqil"')])
                return False
        if needs_header and self.headers.get("X-Saqil") != "1":  # blocks cross-site requests
            self.reply(403, {"error": "طلب مرفوض"})
            return False
        return True

    def job(self):
        parts = urlsplit(self.path).path.strip("/").split("/")
        return (jobs.get(parts[2]) if len(parts) > 2 else None), parts

    def do_GET(self):
        if not self.allowed():
            return
        job, parts = self.job()
        if urlsplit(self.path).path == "/":
            return self.reply(200, PAGE, "text/html; charset=utf-8")
        if not job:
            return self.reply(404, {"error": "غير موجود"})
        if parts[-1] != "file":
            return self.reply(200, {k: job.get(k) for k in ("state", "progress", "error", "size", "info")})
        if job["state"] != "done":
            return self.reply(409, {"error": "ما جهز"})
        name = Path(job["name"]).stem[:60] + "-" + job["out"].name
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(job["size"]))
        self.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + quote(name))
        self.end_headers()
        with open(job["out"], "rb") as f:
            shutil.copyfileobj(f, self.wfile)

    def do_POST(self):
        if not self.allowed(True):
            return
        url = urlsplit(self.path)
        size = int(self.headers.get("Content-Length") or 0)
        if url.path != "/api/jobs" or not 0 < size <= MAX_BYTES:
            self.close_connection = True
            return self.reply(413, {"error": f"الحد {MAX_BYTES >> 20} م.ب"})
        if shutil.disk_usage(WORK).free < size * 3 + (3 << 30):  # never fill the disk other sites use
            self.close_connection = True
            return self.reply(507, {"error": "مساحة السيرفر ما تكفي"})
        # behind Caddy the last forwarded address is the real visitor
        visitor = self.headers.get("X-Forwarded-For", self.client_address[0]).split(",")[-1].strip()
        if PUBLIC:
            active = [j for j in list(jobs.values()) if j["state"] in ("waiting", "running")]
            if len(active) >= MAX_QUEUE or sum(j["visitor"] == visitor for j in active) >= PER_VISITOR:
                self.close_connection = True
                return self.reply(429, {"error": "الطابور مليان، جرّب بعد شوي"})
        key = uuid.uuid4().hex
        folder = WORK / key
        folder.mkdir(parents=True)
        src = folder / "input"  # the user's file name is never used on disk
        left = size
        with open(src, "wb") as f:
            while left:
                chunk = self.rfile.read(min(left, 1 << 20))
                if not chunk:
                    shutil.rmtree(folder, ignore_errors=True)
                    return
                f.write(chunk)
                left -= len(chunk)
        opts = {k: v[0] for k, v in parse_qs(url.query).items()}
        jobs[key] = {"state": "waiting", "progress": 0, "dir": folder, "src": src, "opts": opts,
                     "born": time.time(), "visitor": visitor, "name": opts.get("name") or "video"}
        todo.put(key)
        self.reply(200, {"id": key})

    def do_DELETE(self):
        if not self.allowed(True):
            return
        job, _ = self.job()
        if not job:
            return self.reply(404, {"error": "غير موجود"})
        with lock:
            if job["state"] in ("waiting", "running"):
                job["state"] = "cancelled"
                if job.get("proc"):
                    job["proc"].kill()
        self.reply(200, {"ok": True})

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        raise SystemExit("ثبّت ffmpeg أول")
    if HOST not in ("127.0.0.1", "localhost") and len(PASSWORD) < 10 and not PUBLIC:
        raise SystemExit("للفتح على الشبكة حط SAQIL_PASSWORD من 10 خانات على الأقل")
    shutil.rmtree(WORK, ignore_errors=True) if "SAQIL_DIR" not in os.environ else None
    WORK.mkdir(parents=True, exist_ok=True)
    os.chmod(WORK, 0o700)
    threading.Thread(target=worker, daemon=True).start()
    threading.Thread(target=cleanup, daemon=True).start()
    print(f"صَقْل يعمل على http://{HOST}:{PORT}")
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
