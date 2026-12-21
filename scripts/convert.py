"""Converte as animações do treino do Kaizen para 1080x1080 a 60 quadros e envia ao R2.

Uso: python scripts/convert.py SHARD TOTAL
A lista de vídeos fica criptografada em jobs.enc; a chave fica só no bucket (privado).
"""
import json, os, subprocess, sys, time, urllib.request
import concurrent.futures as cf
import numpy as np

BUCKET = "kaizen-videos"
EP = os.environ["R2_ENDPOINT"]
W, H = 480, 270


def aws(*args, check=True):
    return subprocess.run(["aws", "s3api", *args, "--endpoint-url", EP], capture_output=True, text=True, check=check)


def exists(key):
    return aws("head-object", "--bucket", BUCKET, "--key", key, check=False).returncode == 0


def bbox(src):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", src, "-vf", f"select='not(mod(n\\,5))',scale={W}:{H}", "-vsync", "vfr",
                          "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True).stdout
    fr = np.frombuffer(raw, np.uint8).reshape(-1, H, W)
    bg = np.median(fr[:, 0, :])
    mask = (np.abs(fr.astype(int) - bg) > 14).any(0)
    ys, xs = np.where(mask)
    if not len(xs):
        return None
    return xs.min(), ys.min(), xs.max(), ys.max()


def convert(src, out, size=1080, fps=60, crf=18):
    b = bbox(src)
    x0, y0, x1, y1 = (0, 0, W - 1, H - 1) if b is None else b
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    side = max(x1 - x0, y1 - y0) * 1.12 + 8
    k = 4
    s = int(min(side * k, 1080))
    X, Y = int(cx * k - s / 2), int(cy * k - s / 2)
    vf = (f"pad=iw+{2*s}:ih+{2*s}:{s}:{s}:color=white,crop={s}:{s}:{X+s}:{Y+s},hqdn3d=2:2:3:3,"
          f"scale={size}:{size}:flags=lanczos,minterpolate=fps={fps}:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1,format=yuv420p")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-vf", vf, "-an", "-c:v", "libx264", "-preset", "slow", "-crf", str(crf),
                    "-tune", "animation", "-movflags", "+faststart", out], check=True)


def fetch(fid, dst):
    for t in range(5):
        try:
            urllib.request.urlretrieve(f"https://drive.google.com/uc?export=download&id={fid}", dst)
            with open(dst, "rb") as f:
                if f.read(3) == b"GIF":
                    return
        except Exception:
            pass
        time.sleep(5 * (t + 1))
    raise RuntimeError("download falhou")


def job(x):
    key = f"{x['key']}.mp4"
    if exists(key):
        return "pulado"
    src, out = f"/tmp/{x['id']}.gif", f"/tmp/{x['id']}.mp4"
    try:
        fetch(x["id"], src)
        convert(src, out)
        aws("put-object", "--bucket", BUCKET, "--key", key, "--body", out, "--content-type", "video/mp4",
            "--cache-control", "public, max-age=31536000, immutable")
        return "ok"
    except Exception as e:
        return f"erro {x['key']}: {e}"
    finally:
        for p in (src, out):
            if os.path.exists(p):
                os.remove(p)


def main():
    shard, total = int(sys.argv[1]), int(sys.argv[2])
    aws("get-object", "--bucket", BUCKET, "--key", "_jobs/key.txt", "/tmp/key.txt")
    subprocess.run(["openssl", "enc", "-d", "-aes-256-cbc", "-pbkdf2", "-iter", "200000", "-in", "jobs.enc", "-out", "/tmp/jobs.json",
                    "-pass", "file:/tmp/key.txt"], check=True)
    jobs = [x for i, x in enumerate(json.load(open("/tmp/jobs.json"))) if i % total == shard]
    print(f"parte {shard}: {len(jobs)} vídeos", flush=True)
    errs, n = 0, 0
    with cf.ThreadPoolExecutor(int(os.environ.get("PAR", "2"))) as ex:
        for r in ex.map(job, jobs):
            n += 1
            if r.startswith("erro"):
                errs += 1
                print(r, flush=True)
            if n % 10 == 0:
                print(f"{n}/{len(jobs)}", flush=True)
    print(f"fim: {n - errs} certos, {errs} erros", flush=True)
    sys.exit(1 if errs else 0)


if __name__ == "__main__":
    main()
