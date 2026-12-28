"""Family photos and short videos from Dropbox folder "Family Daily Photo" (an iPhone shortcut saves hearted
photos there every day). House rules:
- up to 10 new photos and 2 new videos per issue, no captions describing them
- no new photos -> "Look back" with 4 older photos from the photo box (library/photos in this private repo)
- used photos are deleted from Dropbox (Dropbox keeps deleted files 30 days, originals stay on the iPhone).
  They're deleted 2+ days after use, so the old Claude newsletter can still see them while both run side by side."""
import datetime as dt
import io
import json
import os
import random
import shutil
import subprocess
import tempfile
from pathlib import Path

from .util import http, IMG, LIB

FOLDER = "/Family Daily Photo"
PHOTO_EXT = (".heic", ".heif", ".jpg", ".jpeg", ".png")


def _tail(f):
    """Short unique name for a Dropbox file (the end of its id; the start is the same for every file)."""
    return f["id"].split(":")[-1][-10:]
VIDEO_EXT = (".mov", ".mp4", ".m4v")


def _token():
    k, s, r = (os.environ.get(n, "").strip() for n in ("DROPBOX_APP_KEY", "DROPBOX_APP_SECRET", "DROPBOX_REFRESH_TOKEN"))
    if not (k and s and r):
        return None
    import base64, urllib.parse
    body = urllib.parse.urlencode({"grant_type": "refresh_token", "refresh_token": r}).encode()
    auth = base64.b64encode(f"{k}:{s}".encode()).decode()
    j = json.loads(http("https://api.dropboxapi.com/oauth2/token", data=body,
                        headers={"Authorization": "Basic " + auth, "Content-Type": "application/x-www-form-urlencoded"}))
    return j["access_token"]


def _rpc(tok, path, args):
    return json.loads(http("https://api.dropboxapi.com/2/" + path, data=json.dumps(args).encode(),
                           headers={"Authorization": "Bearer " + tok, "Content-Type": "application/json"}))


def _download(tok, path):
    return http("https://content.dropboxapi.com/2/files/download", data=b"",
                headers={"Authorization": "Bearer " + tok, "Dropbox-API-Arg": json.dumps({"path": path}),
                         "Content-Type": "text/plain"}, timeout=180)


def list_files(tok):
    out, j = [], _rpc(tok, "files/list_folder", {"path": FOLDER, "recursive": False})
    out += j.get("entries", [])
    while j.get("has_more"):
        j = _rpc(tok, "files/list_folder/continue", {"cursor": j["cursor"]})
        out += j.get("entries", [])
    return [e for e in out if e.get(".tag") == "file"]


def to_jpeg(raw, max_px=1200):
    from PIL import Image, ImageOps
    try:
        import pillow_heif
        pillow_heif.register_heif_opener()
    except Exception:
        pass
    im = ImageOps.exif_transpose(Image.open(io.BytesIO(raw))).convert("RGB")
    im.thumbnail((max_px, max_px), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=82, optimize=True, progressive=True)
    return buf.getvalue(), im.width, im.height


def to_video(raw, out_mp4, out_jpg):
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg missing")
    with tempfile.TemporaryDirectory() as d:
        src = Path(d) / "in.mov"
        src.write_bytes(raw)
        for crf in (28, 31, 34):
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(src), "-t", "20", "-vf", "scale='min(720,iw)':-2",
                            "-c:v", "libx264", "-profile:v", "main", "-pix_fmt", "yuv420p", "-crf", str(crf), "-preset", "veryfast",
                            "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", str(out_mp4)], check=True)
            if out_mp4.stat().st_size < 5_500_000:
                break
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", "0.5", "-i", str(out_mp4), "-frames:v", "1", "-q:v", "4",
                        str(out_jpg)], check=True)
        p = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                            "-of", "csv=p=0", str(out_mp4)], capture_output=True, text=True)
        w, h = (int(x) for x in p.stdout.strip().split(",")[:2])
    return w, h


def collect(state, today, log, dry=False):
    """Returns {"mode": "new"|"lookback"|"none", "photos": [...], "videos": [...], "note": str}."""
    res = {"mode": "none", "photos": [], "videos": [], "note": ""}
    done = state.setdefault("dropbox_done", {})  # dropbox file id -> date used
    LIB.mkdir(parents=True, exist_ok=True)
    tok = None
    try:
        tok = _token()
    except Exception as e:
        res["note"] = "Dropbox sign-in failed"
        log(f"dropbox token failed: {str(e)[:120]}")
    if tok:
        try:
            files = list_files(tok)
            log(f"dropbox: {len(files)} files in folder")
            if not state.get("dropbox_init"):
                # First run: the photos already in the folder were shown by the old newsletter. Put them in the
                # photo box (for Look back) instead of showing them again as new.
                cut = os.environ.get("INIT_SHOWN_BEFORE", "2026-12-16T23:00:00Z")  # last issue the old newsletter made
                for f in files:
                    if (f.get("server_modified") or "") >= cut:
                        continue  # arrived after the old newsletter stopped: still new
                    if f["name"].lower().endswith(PHOTO_EXT):
                        try:
                            jpg, _, _ = to_jpeg(_download(tok, f["path_lower"]))
                            day = (f.get("client_modified") or today.isoformat())[:10]
                            (LIB / f"{day}_{_tail(f)}.jpg").write_bytes(jpg)
                        except Exception as e:
                            log(f"photo box import failed: {str(e)[:80]}")
                    done[f["id"]] = today.isoformat()
                state["dropbox_init"] = today.isoformat()
                log("first run: photos the old newsletter already showed went to the photo box")
            new = [f for f in files if f["id"] not in done]
            # Photos that sat in the folder more than ~2 days (e.g. while the Claude backup newsletter ran, or the
            # runs were paused) aren't "yesterday's" any more: put them in the photo box instead of showing them now.
            old_cut = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=40)).strftime("%Y-%m-%dT%H:%M:%SZ")
            stale = [f for f in new if (f.get("server_modified") or "9") < old_cut]
            for f in stale:
                if f["name"].lower().endswith(PHOTO_EXT):
                    try:
                        jpg, _, _ = to_jpeg(_download(tok, f["path_lower"]))
                        day = (f.get("client_modified") or today.isoformat())[:10]
                        (LIB / f"{day}_{_tail(f)}.jpg").write_bytes(jpg)
                    except Exception as e:
                        log(f"photo box import failed: {str(e)[:80]}")
                done[f["id"]] = today.isoformat()
            if stale:
                log(f"{len(stale)} older files went to the photo box")
            new = [f for f in new if f not in stale]
            # Newest taken first (12/26: the oldest-first order showed photos from days before). The iPhone shortcut
            # sometimes uploads the same photo twice ("IMG_1234-2"); skip copies with the same time and size.
            new.sort(key=lambda f: f.get("client_modified") or f.get("server_modified") or "", reverse=True)
            # 12/28: the shortcut also re-uploads a photo the paper already showed ("IMG_8802-2" the next night),
            # so skip any file with the same time and size as one already used, not only copies within today's batch.
            used_keys = set(tuple(k) for k in state.get("used_keys", []))
            used_keys |= {(f.get("client_modified"), f.get("size")) for f in files if f["id"] in done}
            seen, uniq = set(used_keys), []
            for f in new:
                k = (f.get("client_modified"), f.get("size"))
                if k in seen:
                    done[f["id"]] = today.isoformat()
                    continue
                seen.add(k)
                uniq.append(f)
            photos = [f for f in uniq if f["name"].lower().endswith(PHOTO_EXT)][:10]
            videos = [f for f in uniq if f["name"].lower().endswith(VIDEO_EXT)][:2]
            photos.sort(key=lambda f: f.get("client_modified") or "")  # show them in the order they were taken
            for i, f in enumerate(photos, 1):
                try:
                    jpg, w, h = to_jpeg(_download(tok, f["path_lower"]))
                    name = f"ph_{today:%m%d}_{i}.jpg"
                    (IMG / name).write_bytes(jpg)
                    (LIB / f"{today.isoformat()}_{i}.jpg").write_bytes(jpg)  # photo box for Look back
                    state.setdefault("lib_ids", []).append(f["id"])
                    res["photos"].append({"file": f"img/{name}", "w": w, "h": h})
                    state.setdefault("used_keys", []).append([f.get("client_modified"), f.get("size")])
                    done[f["id"]] = today.isoformat()
                except Exception as e:
                    log(f"photo {i} failed: {str(e)[:100]}")
            for i, f in enumerate(videos, 1):
                try:
                    mp4, jpg = IMG / f"vd_{today:%m%d}_{i}.mp4", IMG / f"vd_{today:%m%d}_{i}.jpg"
                    w, h = to_video(_download(tok, f["path_lower"]), mp4, jpg)
                    res["videos"].append({"file": f"img/{mp4.name}", "poster": f"img/{jpg.name}", "w": w, "h": h})
                    state.setdefault("used_keys", []).append([f.get("client_modified"), f.get("size")])
                    done[f["id"]] = today.isoformat()
                except Exception as e:
                    log(f"video {i} failed: {str(e)[:100]}")
                    res["note"] = "a video couldn't be converted"
            state["used_keys"] = state.get("used_keys", [])[-400:]
            # Delete used originals from Dropbox 2+ days after use
            if not dry and os.environ.get("DELETE_USED", "true").lower() != "false":
                cutoff = (today - dt.timedelta(days=2)).isoformat()
                for f in files:
                    used = done.get(f["id"])
                    if used and used <= cutoff:
                        if f["name"].lower().endswith(PHOTO_EXT) and not list(LIB.glob(f"*_{_tail(f)}.jpg")) \
                                and f["id"] not in state.setdefault("lib_ids", []):
                            try:
                                jpg, _, _ = to_jpeg(_download(tok, f["path_lower"]))
                                day = (f.get("client_modified") or today.isoformat())[:10]
                                (LIB / f"{day}_{_tail(f)}.jpg").write_bytes(jpg)
                            except Exception as e:
                                log(f"photo box copy failed: {str(e)[:80]}")
                                continue  # keep the original until it's copied
                        try:
                            _rpc(tok, "files/delete_v2", {"path": f["path_lower"]})
                            log("deleted a used file from Dropbox")
                        except Exception as e:
                            log(f"delete failed: {str(e)[:80]}")
        except Exception as e:
            res["note"] = "Dropbox couldn't be read"
            log(f"dropbox failed: {str(e)[:150]}")
    if res["photos"] or res["videos"]:
        res["mode"] = "new"
        return res
    # Look back: 4 older photos spread over different days, not shown in the last week
    recent = set(state.get("lookback_recent", []))
    lib = sorted(p.name for p in LIB.glob("*.jpg"))
    by_day = {}
    for n in lib:
        by_day.setdefault(n[:10], []).append(n)
    days = list(by_day)
    random.shuffle(days)
    picks = []
    for d in days:
        cands = [n for n in by_day[d] if n not in recent] or by_day[d]
        picks.append(random.choice(cands))
        if len(picks) >= 4:
            break
    if len(picks) < 4:
        rest = [n for n in lib if n not in picks and n not in recent]
        random.shuffle(rest)
        picks += rest[: 4 - len(picks)]
    from PIL import Image
    for i, n in enumerate(picks, 1):
        name = f"ph_{today:%m%d}_lb{i}.jpg"
        shutil.copy(LIB / n, IMG / name)
        with Image.open(LIB / n) as im:
            w, h = im.size
        res["photos"].append({"file": f"img/{name}", "w": w, "h": h})
    if picks:
        res["mode"] = "lookback"
        state["lookback_recent"] = (list(recent) + picks)[-28:]
    return res
