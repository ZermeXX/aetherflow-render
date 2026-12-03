#!/usr/bin/env python3
"""
assemble_scenes.py — повествовательный монтаж N сцен (documentary pipeline).
v7: потолок битрейта (maxrate/bufsize) + normalize ключей + stereo-аудио
    + валидация loudnorm + retry финала + probe-валидация кэша + бюджетный guard.
Вызов: python3 assemble_scenes.py manifest.json [--assets-dir assets] [--preflight]
"""
import argparse
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

NL = chr(10)
VERSION_BANNER = "[ASSEMBLE] v8: asset verification + recursive Drive index + preflight report"
AUDIO_NORM = "aformat=sample_rates=48000:channel_layouts=stereo"

SECRET_KEYS = {
    "bot_token", "chat_id", "service_account", "sa_json", "pat", "github_token",
    "access_token", "refresh_token", "client_secret", "api_key", "token",
    "telegram_bot_token", "telegram_chat_id"
}
SEG_CACHE_DIR = Path("seg_cache")
SEG_CACHE_REMOTE = "gdrive:_aether_segcache"
CACHE_SCHEMA = 23

try:
    from lower_third_overlay import apply_lower_third_to_clip
    HAS_LT = True
except Exception:
    HAS_LT = False


def scrub(o):
    if isinstance(o, dict):
        return {k: scrub(v) for k, v in o.items() if k.lower() not in SECRET_KEYS}
    if isinstance(o, list):
        return [scrub(v) for v in o]
    return o


def normalize(o):
    if isinstance(o, dict):
        return {(k.strip() if isinstance(k, str) else k): normalize(v) for k, v in o.items()}
    if isinstance(o, list):
        return [normalize(v) for v in o]
    if isinstance(o, str):
        return o
    return o


def run(cmd, capture=False):
    print(f"{NL}[EXEC]: " + (" ".join(str(c) for c in cmd) if isinstance(cmd, list) else str(cmd)), flush=True)
    if capture:
        return subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    return subprocess.run(cmd, check=True)


def try_run(cmd):
    try:
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except Exception:
        return False


def probe(path):
    res = run(["ffprobe", "-v", "error", "-print_format", "json",
               "-show_format", "-show_streams", str(path)], capture=True)
    data = json.loads(res.stdout)
    dur = float(data.get("format", {}).get("duration", 0) or 0)
    a = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), None)
    v = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), {})
    try:
        video_duration = float(v.get("duration") or dur)
    except (TypeError, ValueError):
        video_duration = dur
    def stream_duration(stream):
        try:
            value = float((stream or {}).get("duration", "nan"))
            return value if math.isfinite(value) else None
        except (ValueError, TypeError):
            return None
    return {"duration": dur, "video_duration": video_duration, "audio_duration": stream_duration(a),
            "video_frames": int(v["nb_frames"]) if str(v.get("nb_frames", "")).isdigit() else None, "has_audio": a is not None, "has_video": bool(v),
            "width": v.get("width"), "height": v.get("height"),
            "fps": v.get("avg_frame_rate"),
            "bit_rate": int(v.get("bit_rate") or (data.get("format") or {}).get("bit_rate") or 0)}


def segment_is_valid(path, expected=None):
    try:
        info = probe(path)
        if not (info["duration"] > 0 and info["has_audio"] and info["has_video"]):
            return False
        if expected is None:
            return True
        dur, w, h, fps = expected
        num, den = map(int, info["fps"].split("/"))
        return (abs(info["video_duration"] - dur) <= 0.5 / fps
                and (info["video_frames"] is None or info["video_frames"] == round(dur * fps))
                and info["audio_duration"] is not None and abs(info["audio_duration"] - dur) <= 1 / fps
                and (info["width"], info["height"]) == (w, h)
                and den > 0 and abs(num / den - fps) < 0.05)
    except Exception:
        return False


def fmt_clock(sec):
    s = int(round(max(0.0, sec)))
    h, rem = divmod(s, 3600)
    m, ss = divmod(rem, 60)
    return f"{h}:{m:02d}:{ss:02d}" if h else f"{m}:{ss:02d}"


def fmt_srt(sec):
    ms = int(round(max(0.0, sec) * 1000))
    h, rem = divmod(ms, 3600000)
    m, rem = divmod(rem, 60000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


DRIVE_INDEX = {}

def resolve_asset(name, assets_dir, folder_id):
    clean = str(name or "").strip()
    if not clean:
        return None
    relative = Path(clean)
    if relative.is_absolute() or ".." in relative.parts or "\\" in clean or ":" in clean or any(ord(ch)<32 for ch in clean):
        raise ValueError("Unsafe asset path: " + clean)
    root_dir = Path(assets_dir).resolve()
    for c in (Path(assets_dir) / clean,):
        if c.is_file():
            if not c.resolve().is_relative_to(root_dir):
                raise ValueError("Asset outside scoped directory")
            return c
    # Bundled emblem is the only permitted repository-local fallback.
    if clean == "histoviva_emblem_gold_v2.png" and Path(clean).is_file():
        return Path(clean)
    ad = Path(assets_dir)
    local = [f for f in ad.rglob("*") if f.is_file() and
             (f.relative_to(ad).as_posix().casefold() == clean.casefold()
              if "/" in clean else f.name.casefold() == clean.casefold())]
    if len(local) > 1:
        raise ValueError("Ambiguous local asset: " + clean)
    if local:
        if not local[0].resolve().is_relative_to(root_dir):
            raise ValueError("Asset outside scoped directory")
        return local[0]
    if folder_id and os.environ.get("NEXUS_LOCAL_ONLY") != "1":
        root = ["--drive-root-folder-id", folder_id]
        if folder_id not in DRIVE_INDEX:
            result = subprocess.run(["rclone", "lsjson", "gdrive:", "--recursive", "--files-only"] + root,
                                    check=True, capture_output=True, text=True)
            DRIVE_INDEX[folder_id] = [x["Path"] for x in json.loads(result.stdout)]
        paths = DRIVE_INDEX[folder_id]
        matches = [p for p in paths if (p.casefold() == clean.casefold()
                   if "/" in clean else Path(p).name.casefold() == clean.casefold())]
        if len(matches) > 1:
            raise ValueError("Ambiguous Drive asset: " + clean + " -> " + ", ".join(matches))
        if matches:
            dst = ad / clean
            dst.parent.mkdir(parents=True, exist_ok=True)
            partial = dst.with_name(dst.name + ".partial")
            try:
                if try_run(["rclone", "copyto", "gdrive:" + matches[0], str(partial)] + root):
                    if partial.is_file():
                        os.replace(partial, dst)
                        print(f"[DOWNLOAD] {clean} <- Google Drive ({matches[0]})", flush=True)
                        return dst
            finally:
                partial.unlink(missing_ok=True)
    return None


def verify_assets(entries, assets_dir, folder_id, lt_cfg, sentence_pad, strict=False, fps=24):
    report = {"status": "FAIL", "scenes": [], "errors": [], "warnings": [],
              "planned_duration_sec": 0.0, "estimated_effective_duration_sec": None}
    errors = report["errors"]
    cache = {}
    def check(name, kind, required=True):
        if not name:
            if required:
                errors.append(f"Missing {kind} reference")
            return None
        key = (str(name), kind)
        if key in cache:
            return cache[key]
        try:
            path = resolve_asset(name, assets_dir, folder_id)
            if path is None:
                raise ValueError("file not found")
            if kind == "emblem":
                from PIL import Image
                with Image.open(path) as im:
                    im.verify()
                info = {"file": str(name)}
            else:
                info = probe(path)
                if not info["has_video" if kind == "video" else "has_audio"]:
                    raise ValueError("required stream missing")
                if kind != "video" or path.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp", ".bmp"):
                    if not math.isfinite(info["duration"]) or info["duration"] <= 0:
                        raise ValueError("invalid media duration")
                info["file"] = str(name)
                info["path"] = str(path.resolve())
            cache[key] = info
            return info
        except Exception as exc:
            errors.append(f"{kind}: {name}: {exc}")
            cache[key] = None
            return None
    effective = 0.0
    seen_video = {}
    for i, e in enumerate(entries, 1):
        assets = e.get("assets") or {}
        video = check(e.get("file_name") or e.get("video_file") or assets.get("video_file") or assets.get("image_reference"), "video")
        voice_name = e.get("voiceover_file") or e.get("audio_file") or assets.get("voiceover_file")
        voice = check(voice_name, "voice", False)
        ambient = e.get("ambient_audio") or assets.get("ambient_audio")
        if isinstance(ambient, dict):
            ambient = ambient.get("file_name")
        ambient_info = check(ambient, "ambient", False)
        planned = float(e.get("duration_sec") or e.get("duration") or (video or {}).get("duration") or 6)
        duration = planned
        sync = {}
        if video:
            try:
                fingerprint = file_fingerprint(video["path"])["sha256"]
                if fingerprint in seen_video and e.get("allow_video_reuse") is not True:
                    errors.append(f"Scene {i}: duplicate video content from scene {seen_video[fingerprint]}")
                seen_video.setdefault(fingerprint, i)
                duration, sync = scene_timing(e, Path(video["path"]), Path(voice["path"]) if voice else None, sentence_pad, fps)
                sync["camera_policy"] = camera_policy(e, video["path"])
                if sync.get("extension_sec", 0) > 0:
                    warning = f"Scene {i} ({video['file']}): {sync['extension_strategy']} +{sync['extension_sec']:.3f}s"
                    report["warnings"].append(warning)
                    print("[SYNC EXTENSION] " + warning, flush=True)
            except Exception as exc:
                errors.append(f"Scene {i}: {exc}")
        report["planned_duration_sec"] += planned
        effective += duration
        report["scenes"].append({"scene_index": i, "scene_id": e.get("scene_id"), "video": video,
                                 "voice": voice, "ambient": ambient_info, "planned_duration_sec": planned,
                                 "estimated_duration_sec": duration, "sync": sync})
    if (lt_cfg.get("brand_identity") or {}).get("enabled") or (lt_cfg.get("enabled", True) and any(
            e.get("text_overlay") or e.get("lower_third") or e.get("location") or e.get("date_era") for e in entries)):
        before = len(errors)
        report["emblem"] = check(lt_cfg.get("emblem_path") or "histoviva_emblem_gold_v2.png", "emblem")
        if not strict and len(errors) > before:
            report["warnings"].extend(errors[before:])
            del errors[before:]
    report["status"] = "FAIL" if errors else "PASS"
    if not errors:
        report["estimated_effective_duration_sec"] = round(effective, 3)
    Path("preflight_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    if errors:
        for error in errors:
            print("[PREFLIGHT] " + error, file=sys.stderr)
        raise SystemExit(1)
    return effective


def scene_timing(entry, vid_path, voice_path=None, sentence_pad=0.35, fps=24):
    still = vid_path.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".bmp")
    mode = str(entry.get("video_duration_mode") or ("freeze" if still else "hybrid")).lower()
    if mode not in ("native", "hybrid", "stretch", "freeze", "loop"):
        raise ValueError("Unsupported video_duration_mode: " + mode)
    info = probe(vid_path)
    source = info["video_duration"] or info["duration"]
    if mode in ("native", "hybrid") and not still:
        if not math.isfinite(source) or source <= 0:
            raise ValueError("Invalid native video duration")
        active_end = None
        decoded = None
        if voice_path:
            # Decode to PCM: container duration can include MP3 encoder padding.
            import array
            raw = subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(voice_path),
                                           "-map", "0:a:0", "-ac", "1", "-ar", "48000",
                                           "-f", "f32le", "-"])
            samples = array.array("f")
            samples.frombytes(raw)
            if sys.byteorder != "little":
                samples.byteswap()
            decoded = len(samples) / 48000
            # Conservative -60 dBFS peak threshold, 10 ms blocks.
            # Keep a 50 ms tail after the last detected signal where available.
            threshold = 10 ** (-60 / 20)
            last = len(samples)
            while last > 0:
                first = max(0, last - 480)
                if any(abs(x) >= threshold for x in samples[first:last]):
                    break
                last = first
            if last == 0:
                raise ValueError("Voiceover appears silent")
            active_end = min(decoded, last / 48000 + 0.05)
            if active_end > source and mode == "native":
                raise ValueError(f"Voice exceeds native video after PCM analysis: {active_end:.3f}s > {source:.3f}s")
        if fps <= 0:
            raise ValueError("Invalid output fps")
        dur = math.ceil(max(source, active_end or 0) * fps - 1e-5) / fps
        extension = max(0.0, dur - source)
        limit = float(entry.get("max_extension_sec", 2.0))
        if not math.isfinite(limit) or not 0 <= limit <= 2:
            raise ValueError("max_extension_sec must be between 0 and 2")
        if mode == "hybrid" and extension > limit + 1e-5:
            raise ValueError(f"Hybrid extension {extension:.3f}s exceeds limit {limit:.3f}s")
        strategy = "none" if extension < 1e-5 else "micro_hold" if extension <= .15 else "short_hold" if extension <= .8 else "long_hold_review"
        return dur, {"mode": mode, "source_duration_sec": source, "voice_active_end_sec": active_end,
                        "extension_sec": extension, "extension_strategy": strategy, "output_frames": round(dur*fps),
                        "voice_decoded_duration_sec": decoded, "voice_start_sec": 0.0,
                        "silence_threshold_db": -60, "voice_tail_guard_sec": 0.05}
    dur = float(entry.get("duration_sec") or entry.get("duration") or source or 6.0)
    if voice_path:
        dur = max(dur, probe(voice_path)["duration"] + float(entry.get("voice_start", 0.2)) + sentence_pad)
    return dur, {"mode": mode, "source_duration_sec": source,
                 "voice_start_sec": float(entry.get("voice_start", 0.2))}


def entry_duration(entry, vid_path, voice_path=None, sentence_pad=0.35):
    return scene_timing(entry, vid_path, voice_path, sentence_pad)[0]


def file_fingerprint(path):
    if not path:
        return None
    path = Path(path)
    if not path.is_file():
        return {"missing": str(path)}
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return {"size": path.stat().st_size, "sha256": digest.hexdigest()}


def seg_cache_key(entry, vid, voice, ambient, w, h, fps, preset, crf, lt_on, dur, maxrate, lt_cfg, bufsize):
    payload = {
        "ver": CACHE_SCHEMA,
        "renderer": file_fingerprint(__file__),
        "vid": file_fingerprint(vid),
        "voice": file_fingerprint(voice),
        "ambient": file_fingerprint(ambient),
        "dur": dur,
        "vs": entry.get("voice_start", 0.2),
        "camera_policy": camera_policy(entry, vid),
        "camera_movement": entry.get("camera_movement", "static"),
        "camera_zoom": entry.get("camera_zoom", 1.12),
        "w": w, "h": h, "fps": fps, "preset": preset, "crf": crf,
        "maxrate": maxrate, "bufsize": bufsize,
        "lt": bool(lt_on),
        "overlay": entry.get("text_overlay"),
        "lower_third": entry.get("lower_third"),
        "lt_cfg": lt_cfg if lt_on else None,
        "emblem": file_fingerprint(lt_cfg.get("emblem_path")) if lt_on else None,
        "overlay_engine": file_fingerprint(Path(__file__).with_name("lower_third_overlay.py")) if lt_on else None,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def cache_get(key, expected):
    local = SEG_CACHE_DIR / f"{key}.mp4"
    SEG_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    if local.is_file():
        if segment_is_valid(local, expected):
            print(f"[CACHE HIT] seg {key[:10]} (local)", flush=True)
            return local
        local.unlink()
        print(f"[CACHE INVALID] {key[:10]} (local)", flush=True)
    if os.environ.get("NEXUS_LOCAL_ONLY") == "1":
        return None
    partial = local.with_suffix(f".{os.getpid()}.download")
    try:
        if try_run(["rclone", "copyto", f"{SEG_CACHE_REMOTE}/{key}.mp4", str(partial), "--transfers", "2"]):
            if partial.is_file() and segment_is_valid(partial, expected):
                os.replace(partial, local)
                print(f"[CACHE HIT] seg {key[:10]} (Google Drive)", flush=True)
                return local
            print(f"[CACHE INVALID] {key[:10]} (Google Drive)", flush=True)
    finally:
        partial.unlink(missing_ok=True)
    return None


def cache_put(key, path):
    dst = SEG_CACHE_DIR / f"{key}.mp4"
    partial = dst.with_suffix(f".{os.getpid()}.tmp")
    try:
        SEG_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, partial)
        os.replace(partial, dst)
        if os.environ.get("NEXUS_LOCAL_ONLY") != "1" and not try_run(["rclone", "copyto", str(dst), f"{SEG_CACHE_REMOTE}/{key}.mp4", "--transfers", "2"]):
            print(f"[CACHE WARN] remote upload failed: {key[:10]}", flush=True)
    except Exception as exc:
        print(f"[CACHE WARN] {exc}", flush=True)
    finally:
        partial.unlink(missing_ok=True)


def camera_policy(entry, path):
    still = Path(path).suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".bmp")
    policy = str(entry.get("camera_policy") or ("cinematic" if still else "native")).lower()
    if policy not in ("native", "cinematic"):
        raise ValueError("Unsupported camera_policy: " + policy)
    return policy


def cinematic_camera_filter(entry, w, h, fps, dur):
    """Apply explicitly requested camera motion, including image-derived MP4s."""
    mode = str(entry.get("camera_movement") or "static").lower()
    if mode in ("static", "none"):
        return None
    if mode not in ("zoom_in", "zoom_out", "pan_left", "pan_right", "pan_up", "pan_down"):
        raise ValueError(f"Unsupported camera_movement: {mode}")
    zoom = float(entry.get("camera_zoom", 1.12))
    if not math.isfinite(zoom) or not 1.0 <= zoom <= 1.5:
        raise ValueError("camera_zoom must be between 1.0 and 1.5")
    frames = max(1, math.ceil(dur * fps) - 1)
    p = f"(0.5-0.5*cos(PI*min(on/{frames},1)))"
    z = str(zoom)
    x, y = "(iw-iw/zoom)/2", "(ih-ih/zoom)/2"
    if mode == "zoom_in":
        z = f"1+{zoom-1}*{p}"
    elif mode == "zoom_out":
        z = f"{zoom}-{zoom-1}*{p}"
    elif mode == "pan_left":
        x = f"(iw-iw/zoom)*(1-{p})"
    elif mode == "pan_right":
        x = f"(iw-iw/zoom)*{p}"
    elif mode == "pan_up":
        y = f"(ih-ih/zoom)*(1-{p})"
    elif mode == "pan_down":
        y = f"(ih-ih/zoom)*{p}"
    # Oversample to reduce integer crop-position jitter; d=1 preserves video motion.
    sw, sh = w * 2, h * 2
    return (f"scale={sw}:{sh}:force_original_aspect_ratio=increase,"
            f"crop={sw}:{sh},setsar=1,fps={fps},"
            f"zoompan=z='{z}':x='{x}':y='{y}':d=1:s={w}x{h}:fps={fps},"
            "format=yuv420p")


def transition_filter(incoming, outgoing, dur):
    """Non-overlapping dip transitions; audio and timeline remain untouched."""
    def half(entry):
        if not entry:
            return 0.0, "black"
        mode = str(entry.get("transition") or "cut").lower()
        if mode in ("cut", "none", "hard_cut"):
            return 0.0, "black"
        if mode not in ("fade", "dip_to_black", "fade_black", "dip_to_white", "fade_white"):
            raise ValueError(f"Unsupported transition: {mode}")
        seconds = float(entry.get("transition_duration", 0.5))
        if not math.isfinite(seconds) or seconds < 0:
            raise ValueError("transition_duration must be finite and non-negative")
        return seconds / 2, "white" if "white" in mode else "black"
    a, ac = half(incoming)
    b, bc = half(outgoing)
    a, b = min(a, dur / 2), min(b, dur / 2)
    filters = []
    if a:
        filters.append(f"fade=t=in:st=0:d={a}:color={ac}")
    if b:
        filters.append(f"fade=t=out:st={dur-b}:d={b}:color={bc}")
    return ",".join(filters)


def track_loudness(path, duration):
    result = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-map", "0:a:0",
         "-t", str(duration), "-af", AUDIO_NORM + ",loudnorm=I=-16:TP=-1:LRA=11:print_format=json",
         "-f", "null", "-"], capture_output=True, text=True, check=True)
    matches = re.findall(r'\{[^{}]*"input_i"[^{}]*\}', result.stderr)
    if not matches:
        return None
    value = float(json.loads(matches[-1])["input_i"])
    return value if math.isfinite(value) and value > -70 else None


def adaptive_gain(path, duration, target, manual):
    if manual == 0:
        return 0.0
    measured = track_loudness(path, duration)
    if measured is None:
        return manual
    db = max(-24.0, min(18.0, target - measured))
    return manual * 10 ** (db / 20)


def cta_assets(cfg, dur, w, h, fps, folder, emblem):
    from PIL import Image, ImageDraw, ImageFont
    import wave
    import array
    import random
    start, end = map(float, cfg.get("show_sec", [1.0, min(8.2, dur)]))
    click = float(cfg.get("click_sec", start + (end-start)*0.35))
    bell = float(cfg.get("bell_sec", start + (end-start)*0.65))
    if not 0 <= start < click < bell < end <= dur:
        raise ValueError("CTA timing must fit native scene")
    # Quantize visual and audio events to the same output frame clock.
    start, click, bell, end = (math.ceil(t*fps-1e-8)/fps for t in (start, click, bell, end))
    end = min(end, dur)
    if not 0 <= start < click < bell < end <= dur:
        raise ValueError("CTA events must occupy distinct output frames")
    print(f"[CTA SYNC] start={start:.6f} click={click:.6f} bell={bell:.6f} end={end:.6f} fps={fps}", flush=True)
    folder.mkdir(parents=True, exist_ok=True)
    pw, ph = int(w*.76)//2*2, int(h*.15)//2*2
    def font(size):
        return ImageFont.truetype("DejaVuSans-Bold.ttf", max(10,int(size)))
    logo = None
    if emblem:
        logo = Image.open(emblem).convert("RGBA")
        logo.thumbnail((int(ph*.78),int(ph*.78)))
    for i in range(math.ceil(dur*fps)):
        t = i/fps
        im = Image.new("RGBA",(pw,ph))
        if start <= t < end:
            d = ImageDraw.Draw(im)
            d.rounded_rectangle((1,1,pw-2,ph-2),radius=int(ph*.15),fill=(18,20,22,235),outline="#CAA65C",width=max(2,ph//65))
            if logo:
                im.alpha_composite(logo,(int(ph*.12),(ph-logo.height)//2))
            d.text((int(ph*1.05),int(ph*.17)),"HISTOVIVA",font=font(ph*.32),fill="white")
            d.text((int(ph*1.05),int(ph*.60)),"DISCOVER HIDDEN HISTORY",font=font(ph*.13),fill="#CAA65C")
            x=int(pw*.56); y=int(ph*.20); bw=int(pw*.30)
            pulse = math.sin(math.pi*min(1,max(0,(t-click)/.22))) if t>=click else 0
            inset = int(ph*.045*pulse)
            d.rounded_rectangle((x+inset,y+inset,x+bw-inset,ph-y-inset),radius=int(ph*.10),fill="#B91C1C" if t<click else "#276749")
            d.text((x+bw//2,ph//2),"SUBSCRIBE" if t<click else "SUBSCRIBED",font=font(ph*.23),fill="white",anchor="mm")
            bx=int(pw*.93); by=int(ph*.48); rad=int(ph*.19)
            icon=Image.new("RGBA",(ph,ph)); q=ImageDraw.Draw(icon)
            c="#EBC66C" if t>=bell else "#AAAAAA"
            q.ellipse((ph//2-rad,ph//2-rad,ph//2+rad,ph//2+rad),fill=c)
            q.rectangle((ph//2-rad,ph//2,ph//2+rad,ph//2+rad),fill=c)
            q.rounded_rectangle((ph//2-rad-int(ph*.06),ph//2+rad-int(ph*.04),ph//2+rad+int(ph*.06),ph//2+rad+int(ph*.04)),radius=max(2,ph//30),fill=c)
            q.ellipse((ph//2-ph//18,ph//2+rad+ph//18,ph//2+ph//18,ph//2+rad+ph//6),fill=c)
            angle=15*math.sin((t-bell)*35)*math.exp(-5*(t-bell)) if bell<=t<bell+1 else 0
            im.alpha_composite(icon.rotate(angle,resample=Image.Resampling.BICUBIC),(bx-ph//2,by-ph//2))
            if bell <= t < bell+.65:
                ring = (t-bell)/.65
                rr = int(rad*(1.5+ring*.65))
                ring_layer = Image.new("RGBA", (pw,ph))
                rd = ImageDraw.Draw(ring_layer)
                for a0,a1 in ((-50,50),(130,230)):
                    rd.arc((bx-rr,by-rr,bx+rr,by+rr),a0,a1,fill=(235,198,108,int(220*(1-ring))),width=max(2,ph//45))
                im.alpha_composite(ring_layer)
            progress=max(0,min(1,(t-start)/.30,(end-t)/.30))
            opacity=progress*progress*(3-2*progress)
            im.putalpha(im.getchannel("A").point(lambda a: int(a*opacity)))
            shifted=Image.new("RGBA",(pw,ph))
            shifted.alpha_composite(im,(0,int(ph*.18*(1-opacity))))
            im=shifted
        im.save(folder / f"cta_{i:06d}.png")
    wav=folder/"cta.wav"
    rng=random.Random(81)
    samples=array.array("h")
    gain=float(cfg.get("sfx_volume",0.5)) if cfg.get("sfx_enabled", True) else 0.0
    if not math.isfinite(gain) or not 0<=gain<=1:
        raise ValueError("CTA sfx_volume must be 0..1")
    for i in range(round(dur*48000)):
        t=i/48000
        a=t-start; b=t-click; c=t-bell
        v=0.0
        if 0<=a<.3:
            v+=.09*math.sin(math.pi*a/.3)**2*(rng.uniform(-1,1)*.4+math.sin(2*math.pi*(180*a+900*a*a))*.6)
        if 0<=b<.12:
            v+=.18*math.exp(-40*b)*math.sin(2*math.pi*1200*b)
        if 0<=c<1.2:
            v+=.15*min(1,c/.008)*math.exp(-4*c)*(math.sin(2*math.pi*880*c)+.4*math.sin(2*math.pi*1760*c)+.15*math.sin(2*math.pi*2640*c))
        v *= max(0,min(1,(end-t)/.08))
        samples.append(int(max(-1,min(1,v*gain))*32767))
    with wave.open(str(wav),"wb") as f:
        f.setnchannels(1); f.setsampwidth(2); f.setframerate(48000); f.writeframes(samples.tobytes())
    return folder/"cta_%06d.png", wav


def build_segment(entry, idx, assets_dir, folder_id, w, h, fps, preset, crf,
                  maxrate_mbps, bufsize_mbps, lt_cfg, tmp_dir, incoming=None, outgoing=None,
                  audio_bitrate=192, sentence_pad=0.35):
    fn = (entry.get("file_name") or entry.get("video_file")
          or (entry.get("assets") or {}).get("video_file")
          or (entry.get("assets") or {}).get("image_reference"))
    vid = resolve_asset(fn, assets_dir, folder_id)
    if vid is None:
        raise SystemExit(f"[P0-GUARD] Сцена #{idx}: не удалось найти {fn}")
    voice_name = (entry.get("voiceover_file") or entry.get("audio_file")
                  or (entry.get("assets") or {}).get("voiceover_file"))
    voice = resolve_asset(voice_name, assets_dir, folder_id) if str(voice_name or "").strip() else None
    ambient_name = entry.get("ambient_audio") or (entry.get("assets") or {}).get("ambient_audio")
    ambient_cfg = ambient_name if isinstance(ambient_name, dict) else {}
    ambient_name = ambient_cfg.get("file_name") if ambient_cfg else ambient_name
    ambient = resolve_asset(ambient_name, assets_dir, folder_id) if str(ambient_name or "").strip() else None
    if voice_name and voice is None:
        raise SystemExit(f"[AUDIO] Scene {idx}: missing voiceover {voice_name}")
    if ambient_name and ambient is None:
        raise SystemExit(f"[AUDIO] Scene {idx}: missing ambient {ambient_name}")
    source = probe(vid)
    source_enabled = entry.get("source_audio_enabled", True)
    if not isinstance(source_enabled, bool):
        raise ValueError("source_audio_enabled must be boolean")
    source_gain = float(entry.get("source_audio_volume", 1.0))
    if not math.isfinite(source_gain) or not 0 <= source_gain <= 4:
        raise ValueError("source_audio_volume must be finite and between 0 and 4")
    source_on = source_enabled and source["has_audio"] and source_gain > 0
    voice_gain = float(entry.get("voiceover_volume", 1.0))
    ambient_gain = float(ambient_cfg.get("volume", entry.get("ambient_volume", 0.35)))
    if not all(math.isfinite(g) and 0 <= g <= 4 for g in (voice_gain, ambient_gain)):
        raise ValueError("Audio volume must be finite and between 0 and 4")
    dur, sync = scene_timing(entry, vid, voice, sentence_pad, fps)
    dur = math.ceil(dur * fps - 1e-5) / fps
    frame_count = round(dur * fps)
    sample_count = round(frame_count * 48000 / fps)
    adaptive = entry.get("adaptive_audio", True)
    ducking = entry.get("audio_ducking", True)
    if not isinstance(adaptive, bool) or not isinstance(ducking, bool):
        raise ValueError("adaptive_audio and audio_ducking must be boolean")
    text_overlay = str(entry.get("text_overlay") or "").strip()
    lower = entry.get("lower_third") or {}
    if isinstance(lower, dict) and not text_overlay:
        location = str(lower.get("location") or entry.get("location") or "").strip()
        era = str(lower.get("era") or entry.get("date_era") or "").strip()
        title = str(lower.get("title") or "").strip()
        text_overlay = location + "\n" + " • ".join(x for x in (era, title) if x)
        text_overlay = text_overlay.strip()
    lt_cfg = dict(lt_cfg)
    brand_cfg = dict(lt_cfg.get("brand_identity") or {})
    brand_visible = entry.get("brand_identity_visible", Path(vid).stem.casefold() != "histoviva_bumper")
    if not isinstance(brand_visible, bool):
        raise ValueError("brand_identity_visible must be boolean")
    brand_cfg["enabled"] = bool(brand_cfg.get("enabled", False)) and brand_visible
    lt_cfg["brand_identity"] = brand_cfg
    lt_on = (bool(lt_cfg.get("enabled", True)) and bool(text_overlay)) or bool((lt_cfg.get("brand_identity") or {}).get("enabled", False))
    if lt_on and not HAS_LT:
        raise SystemExit("[BRANDING] lower_third_overlay unavailable")
    lt_cfg = dict(lt_cfg)
    if lt_on:
        emblem = resolve_asset(lt_cfg.get("emblem_path") or "histoviva_emblem_gold_v2.png", assets_dir, folder_id)
        if emblem is None:
            emblem = resolve_asset("histoviva_emblem_gold_v2.png", assets_dir, folder_id)
        if emblem is None:
            print("[BRANDING WARN] emblem missing; rendering text panel only", flush=True)
        lt_cfg["emblem_path"] = str(emblem) if emblem else ""

    key = seg_cache_key(entry, vid, voice, ambient, w, h, fps, preset, crf, lt_on, dur, maxrate_mbps, lt_cfg, bufsize_mbps)
    cta = entry.get("cta_config") or {}
    cta_on = cta.get("enabled") is True and cta.get("style") == "subscribe_bell"
    transition = transition_filter(incoming, outgoing, dur)
    key = hashlib.sha256(f'{key}|{transition}|{voice_gain}|{ambient_gain}|{audio_bitrate}|{sentence_pad}|{sync["mode"]}|{source_on}|{source_gain}|{adaptive}|{ducking}|{json.dumps(cta,sort_keys=True)}'.encode()).hexdigest()
    expected = (dur, w, h, fps)
    # Measure source tracks even on cache hits, so QC is reproducible.
    audio_qc = {"scene_index": idx, "scene_id": entry.get("scene_id"),
                "adaptive_audio": adaptive, "audio_ducking": ducking, "tracks": {}}
    def prepare_track(label, path, enabled, manual, target):
        measured = track_loudness(path, dur) if enabled and path is not None else None
        gain = manual
        if adaptive and measured is not None and manual > 0:
            gain *= 10 ** (max(-24.0, min(18.0, target - measured)) / 20)
        audio_qc["tracks"][label] = {
            "enabled": bool(enabled), "input_lufs": measured, "target_lufs": target,
            "manual_gain": manual, "applied_gain": gain if enabled else 0.0,
            "estimated_pre_duck_lufs": measured + 20 * math.log10(gain)
                if enabled and measured is not None and gain > 0 else None}
        return gain
    voice_gain = prepare_track("voice", voice, voice is not None and voice_gain > 0, voice_gain, -16.0)
    source_gain = prepare_track("source_environment", vid, source_on, source_gain,
                                -22.0 if ambient is None else -25.0)
    ambient_gain = prepare_track("external_ambient", ambient, ambient is not None and ambient_gain > 0,
                                 ambient_gain, -22.0 if not source_on else -25.0)
    audio_qc["cta"] = {"enabled": cta_on and bool(cta.get("sfx_enabled", True)),
                       "sfx_volume": cta.get("sfx_volume", 0.5) if cta_on else 0.0,
                       "show_sec": cta.get("show_sec"), "click_sec": cta.get("click_sec"),
                       "bell_sec": cta.get("bell_sec")}
    vox_level = audio_qc["tracks"]["voice"]["estimated_pre_duck_lufs"]
    audio_qc["warnings"] = []
    for label in ("source_environment", "external_ambient"):
        level = audio_qc["tracks"][label]["estimated_pre_duck_lufs"]
        if level is not None and vox_level is not None:
            if level > vox_level - 3:
                audio_qc["warnings"].append(label + ": close to narration before ducking")
            elif level < vox_level - 18:
                audio_qc["warnings"].append(label + ": potentially too quiet before ducking")
    hit = cache_get(key, expected)
    if hit:
        audio_qc["mixed_segment_lufs"] = track_loudness(hit, dur)
        return hit, dur, sync["voice_start_sec"], audio_qc
    print(f"[ADAPTIVE AUDIO] Scene {idx}: voice={voice_gain:.3f} source={source_gain:.3f} ambient={ambient_gain:.3f} ducking={ducking}", flush=True)
    voice_start = sync["voice_start_sec"]
    delay_ms = max(0, int(round(voice_start * 1000)))
    out = tmp_dir / f"seg_{idx:03d}.mp4"
    scale = (f"scale={w}:{h}:force_original_aspect_ratio=decrease,"
             f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={fps},format=yuv420p")

    inputs = ["-i", str(vid)]
    if voice is not None:
        inputs += ["-i", str(voice)]
    if ambient is not None:
        inputs += ["-stream_loop", "-1", "-i", str(ambient)]

    policy = camera_policy(entry, vid)
    camera = cinematic_camera_filter(entry, w, h, fps, dur) if policy == "cinematic" else None
    print(f"[CAMERA] Scene {idx}: {policy}; filter={'cinematic' if camera else 'fit without crop'}", flush=True)
    # Never repeat source motion unless explicitly requested.
    mode = sync["mode"]
    source_dur = source.get("video_duration") or source["duration"]
    still = vid.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".bmp")
    timing = "setpts=PTS-STARTPTS,"
    if mode == "loop" and not still:
        inputs = ["-stream_loop", "-1"] + inputs
    elif still:
        timing += f"tpad=stop_mode=clone:stop_duration={dur},"
    elif not math.isfinite(source_dur) or source_dur <= 0:
        raise ValueError("Invalid source video duration: " + str(vid))
    elif source_dur < dur and mode == "stretch":
        timing += f"setpts={dur/source_dur:.9f}*PTS,"
    # Clone the final frame to cover rounding or an early stream end.
    print(f"[VIDEO FIT] Scene {idx}: {source_dur:.3f}s -> {dur:.3f}s ({mode})", flush=True)
    v_chain = (f"[0:v]{timing}{camera or scale},tpad=stop_mode=clone:stop_duration={dur},trim=duration={dur},setpts=PTS-STARTPTS"
               + (f",{transition}" if transition else "") + "[v]")
    a_parts, mix_inputs = [], []
    if voice is not None:
        a_parts.append(
            f"[1:a]{AUDIO_NORM},volume={voice_gain},adelay={delay_ms}:all=1,apad,atrim=0:{dur},"
            f"asetpts=PTS-STARTPTS,{AUDIO_NORM}[vox]"
        )
        mix_inputs.append("[vox]")
    if ambient is not None:
        aidx = 2 if voice is not None else 1
        a_parts.append(
            f"[{aidx}:a]volume={ambient_gain},aresample=48000,apad,atrim=0:{dur},"
            f"asetpts=PTS-STARTPTS,{AUDIO_NORM}[amb]"
        )
        mix_inputs.append("[amb]")
    if source_on:
        # Preserve source audio timestamps relative to the video. Explicit stretch
        # modes need matching audio tempo; native mode never changes tempo.
        tempo = ""
        if mode == "stretch" and not still and source_dur < dur:
            ratio = source_dur / dur
            factors = []
            while ratio < 0.5:
                factors.append("atempo=0.5")
                ratio *= 2
            factors.append(f"atempo={ratio:.9f}")
            tempo = "," + ",".join(factors)
        tail_fade = ""
        if mode == "hybrid" and dur - source_dur > .04:
            fade = min(.25, source_dur / 2)
            tail_fade = f",afade=t=out:st={source_dur-fade}:d={fade}"
        a_parts.append(
            f"[0:a:0]aresample=48000:async=1:first_pts=0,{AUDIO_NORM}{tempo}{tail_fade},"
            f"volume={source_gain},apad,atrim=0:{dur},asetpts=PTS-STARTPTS[srcenv]"
        )
        mix_inputs.append("[srcenv]")
    print(f"[SOURCE AUDIO] Scene {idx}: present={source['has_audio']} enabled={source_on} gain={source_gain}", flush=True)
    if cta_on:
        emblem = resolve_asset(lt_cfg.get("emblem_path") or "histoviva_emblem_gold_v2.png", assets_dir, folder_id)
        frames, fx = cta_assets(cta, dur, w, h, fps, tmp_dir / f"cta_{idx:03d}", emblem)
        cidx = 1 + int(voice is not None) + int(ambient is not None)
        inputs += ["-framerate", str(fps), "-i", str(frames), "-i", str(fx)]
        v_chain = v_chain[:-3] + "[base];" + f"[base][{cidx}:v]overlay=x=(W-w)/2:y=H-h-H*0.08:eof_action=pass[v]"
        if cta.get("sfx_enabled", True):
            a_parts.append(f"[{cidx+1}:a]{AUDIO_NORM},apad,atrim=0:{dur}[ctafx]")
            mix_inputs.append("[ctafx]")
    if ducking and "[vox]" in mix_inputs and voice_gain > 0 and len(mix_inputs) > 1:
        beds = [label for label in mix_inputs if label != "[vox]"]
        a_parts.append("[vox]asplit=2[voice_main][voice_key]")
        if len(beds) > 1:
            a_parts.append(f"{''.join(beds)}amix=inputs={len(beds)}:duration=first:normalize=0[bed]")
            bed = "[bed]"
        else:
            bed = beds[0]
        a_parts.append(
            f"{bed}[voice_key]sidechaincompress=threshold=0.025:ratio=2.5:"
            "attack=25:release=450:knee=2.5:detection=rms[ducked]"
        )
        mix_inputs = ["[voice_main]", "[ducked]"]
    if not mix_inputs:
        a_parts.append(f"anullsrc=r=48000:cl=stereo,atrim=0:{dur},{AUDIO_NORM}[aout]")
        amix = "[aout]"
    elif len(mix_inputs) == 1:
        a_parts.append(f"{mix_inputs[0]}alimiter=limit=0.95:level=0:latency=1,{AUDIO_NORM}[aout]")
        amix = "[aout]"
    else:
        a_parts.append(
            f"{''.join(mix_inputs)}amix=inputs={len(mix_inputs)}:duration=first:"
            f"dropout_transition=0:normalize=0,alimiter=limit=0.95:level=0:latency=1,{AUDIO_NORM}[aout]"
        )
        amix = "[aout]"

    a_parts.append(f"{amix}apad,atrim=end_sample={sample_count},asetpts=N/SR/TB[exactaudio]")
    amix = "[exactaudio]"
    fc = v_chain + ";" + ";".join(a_parts)
    t_seg = time.monotonic()
    # CRF управляет качеством, maxrate/bufsize срезают пики битрейта от зерна.
    rate_args = []
    if maxrate_mbps > 0:
        rate_args = ["-maxrate", f"{maxrate_mbps}M", "-bufsize", f"{bufsize_mbps}M"]
    run(["ffmpeg", "-y"] + inputs + ["-filter_complex", fc, "-map", "[v]", "-map", amix,
         "-c:v", "libx264", "-preset", preset, "-crf", str(crf)] + rate_args +
        ["-pix_fmt", "yuv420p", "-g", str(fps * 2), "-keyint_min", str(fps * 2),
         "-c:a", "aac", "-b:a", f"{audio_bitrate}k", "-ar", "48000", "-ac", "2", "-frames:v", str(frame_count), "-t", f"{dur:.9f}",
         "-movflags", "+faststart", str(out)])
    wall = (time.monotonic() - t_seg) / 60.0

    final_out = out
    if lt_on:
        ov = tmp_dir / f"seg_{idx:03d}_ov.mp4"
        show = lt_cfg.get("show_sec", [0.5, 5.5])
        apply_lower_third_to_clip(
            input_video_path=str(out), output_video_path=str(ov),
            text_overlay=text_overlay, fps=fps,
            emblem_path=str(lt_cfg.get("emblem_path", "")) or None,
            show_start=float(show[0]), show_end=float(show[1]),
            anim_dur=float(lt_cfg.get("anim_sec", 0.55)),
            work_dir=str(tmp_dir / f"lt_{idx:03d}"), config=lt_cfg,
            crf=crf, preset=preset, maxrate=maxrate_mbps, bufsize=bufsize_mbps,
        )
        final_out = ov
    if not segment_is_valid(final_out, expected):
        raise SystemExit(f"[P0-GUARD] Сегмент сцены #{idx} собран невалидно (нет видео/аудио).")
    mb = final_out.stat().st_size / (1024 * 1024)
    print(f"[SEG {idx}] {dur:.1f}s контента за {wall:.1f} мин wall • {mb:.1f} MB "
          f"(speed {dur / 60.0 / max(wall, 0.01):.2f}x)", flush=True)
    cache_put(key, final_out)
    audio_qc["mixed_segment_lufs"] = track_loudness(final_out, dur)
    return final_out, dur, voice_start, audio_qc


def _is_finite(value):
    try:
        return math.isfinite(float(value))
    except (TypeError, ValueError):
        return False


def measure_loudness(concat_list):
    """Первый проход loudnorm. None, если измерения невалидны или вырождены."""
    res = subprocess.run(
        ["ffmpeg", "-f", "concat", "-safe", "0", "-i", str(concat_list),
         "-map", "0:a", "-af", "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    m = re.findall(r"\{[^{}]*\"input_i\"[^{}]*\}", res.stderr)
    if not m:
        return None
    try:
        data = json.loads(m[-1])
    except Exception:
        return None
    keys = ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset")
    if not all(_is_finite(data.get(k)) for k in keys):
        print("[LOUDNORM] Измерения содержат inf/NaN — переход на однопроходный режим.", flush=True)
        return None
    if float(data["input_i"]) <= -70.0 or float(data["input_lra"]) <= 0.0:
        print("[LOUDNORM] Измерения вырождены (тишина/сбой чтения) — переход на однопроходный режим.", flush=True)
        return None
    return data


def main():
    print(VERSION_BANNER, flush=True)
    ap = argparse.ArgumentParser()
    ap.add_argument("manifest", nargs="?", default="manifest.json")
    ap.add_argument("--assets-dir", default="assets")
    ap.add_argument("--preflight", action="store_true")
    ap.add_argument("--preview-only", action="store_true", help="Render full timeline directly at 720p")
    args = ap.parse_args()

    path = Path(args.manifest)
    if not path.is_file():
        path = Path("current_manifest.json")
    manifest = normalize(scrub(json.loads(path.read_text(encoding="utf-8"))))

    entries = manifest.get("timeline") or manifest.get("scenes") or []
    if not entries:
        raise SystemExit("[P0-GUARD] Манифест не содержит сцен (timeline/scenes пусты).")

    export = dict(manifest.get("export_settings") or {})
    if args.preview_only:
        export.update(resolution="720p", preset="ultrafast", crf=24, bitrate_mbps=6, bitrate_cap="on", preview_duration_sec=0)
        print("[PREVIEW] Direct full timeline 720p; no 4K master", flush=True)
    res_mode = str(export.get("resolution", "4k")).lower()
    dims = {"720p": (1280, 720), "1080p": (1920, 1080), "2k": (2560, 1440), "4k": (3840, 2160)}
    w, h = dims.get(res_mode, (3840, 2160))
    fps = int(export.get("fps", 24))
    preset = str(export.get("preset", "ultrafast" if res_mode == "720p" else "veryfast"))
    crf = int(export.get("crf", 23 if preset == "ultrafast" else 20))
    lt_cfg = dict(export.get("lower_third_config") or {})
    brand = dict(export.get("brand_identity") or lt_cfg.get("brand_identity") or {})
    project = str(manifest.get("project_name", ""))
    if "enabled" not in brand:
        brand["enabled"] = project.lower().startswith("histoviva")
    if brand["enabled"] and not brand.get("episode_label"):
        match = re.match(r"histoviva_(EP\d+)_(.+)", project, re.I)
        brand["episode_label"] = (match.group(1) + " | " + match.group(2).replace("_", " ")) if match else project
    lt_cfg["brand_identity"] = brand
    audio_bitrate = int(export.get("audio_bitrate_kbps", 192))
    sentence_pad = float((manifest.get("anti_desync_locks") or {}).get("voiceover_sentence_pad_sec", 0.35))
    if not 64 <= audio_bitrate <= 320 or not math.isfinite(sentence_pad) or sentence_pad < 0:
        raise ValueError("Invalid audio bitrate or sentence padding")

    # Потолок битрейта: берём bitrate_mbps из манифеста с запасом x1.3 (по умолчанию 45M для 4K).
    default_cap = {3840: 45, 2560: 25, 1920: 16, 1280: 8}.get(w, 45)
    declared = float(export.get("bitrate_mbps") or 0)
    maxrate_mbps = int(round(declared * 1.3)) if declared > 0 else default_cap
    if str(export.get("bitrate_cap", "on")).lower() in ("off", "false", "0", "none"):
        maxrate_mbps = 0
    bufsize_mbps = max(2, maxrate_mbps * 2)

    folder_id = str(
        manifest.get("gdrive_folder_id")
        or (manifest.get("cloud_export") or {}).get("target_folder_id")
        or os.environ.get("GDRIVE_FOLDER_ID", "")
    ).strip()

    assets_dir = Path(args.assets_dir)
    assets_dir.mkdir(parents=True, exist_ok=True)
    total_content = verify_assets(entries, assets_dir, folder_id, lt_cfg, sentence_pad,
                                  strict=str(manifest.get("manifest_version")) == "8.0", fps=fps)
    master = manifest.get("master_audio") or {}
    master_name = master.get("file_name") if isinstance(master, dict) else master
    master_path = resolve_asset(master_name, assets_dir, folder_id) if master_name else None
    if master_name and (not master_path or not probe(master_path)["has_audio"]):
        raise SystemExit("[PREFLIGHT] Missing or invalid master audio")
    if args.preflight:
        print(f"[PREFLIGHT] OK: {len(entries)} сцен, все ассеты найдены.", flush=True)
        return

    project_name = manifest.get("project_name", "output")
    out_dir = Path("output")
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp_dir = out_dir / f"_build_{project_name}{'_preview' if args.preview_only else ''}"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    SEG_CACHE_DIR.mkdir(parents=True, exist_ok=True)

    budget_min = float(os.environ.get("AETHER_BUDGET_MINUTES", "330"))
    cap_label = f"{maxrate_mbps}M" if maxrate_mbps > 0 else "без потолка"
    est_gb = (maxrate_mbps or 200) * 1e6 / 8 * total_content / 1e9
    print(f"[PLAN] Контента: {total_content / 60:.1f} мин • {w}x{h} {fps}fps "
          f"{preset} crf{crf} • maxrate {cap_label} • ожидание ~{est_gb:.2f} GB • бюджет {budget_min:.0f} мин",
          flush=True)

    t0 = time.monotonic()
    content_done = 0.0
    segments, actual_timings, audio_scene_qc = [], [], []
    cursor = 0.0
    try:
        for i, entry in enumerate(entries, 1):
            seg_path, dur, actual_voice_start, scene_audio_qc = build_segment(entry, i, assets_dir, folder_id, w, h, fps,
                                          preset, crf, maxrate_mbps, bufsize_mbps, lt_cfg, tmp_dir,
                                          incoming=entries[i-2] if i > 1 else None,
                                          outgoing=entry if i < len(entries) else None,
                                          audio_bitrate=audio_bitrate, sentence_pad=sentence_pad)
            audio_scene_qc.append(scene_audio_qc)
            actual_timings.append({
                "scene_index": i,
                "scene_start": round(cursor, 3),
                "voice_start": round(cursor + actual_voice_start, 3),
                "scene_end": round(cursor + dur, 3),
                "duration": round(dur, 3),
            })
            cursor += dur
            content_done += dur
            segments.append(seg_path)

            elapsed = (time.monotonic() - t0) / 60.0
            if i >= 3 and elapsed > 0.5:
                speed = (content_done / 60.0) / elapsed
                finalize_est = max(5.0, (total_content / 60.0) * 0.12)
                projected = elapsed + ((total_content - content_done) / 60.0) / max(speed, 0.01) + finalize_est
                print(f"[BUDGET] готово {content_done / 60:.1f}/{total_content / 60:.1f} мин контента, "
                      f"speed {speed:.2f}x, проекция {projected:.0f} мин", flush=True)
                if projected > budget_min:
                    print(f"""[BUDGET-ABORT] Проекция не влезает в 6-часовой кап GitHub Actions.
  Текущая скорость: {speed:.2f}x при {w}x{h} {preset} crf{crf}.
  Варианты: (а) resolution 2k/1080p; (б) preset ultrafast + crf 23;
  (в) self-hosted runner / NVENC; (г) разбить манифест на два запуска.
  Сегменты сохранены в кэше — после смены настроек прогресс не потеряется.""",
                          file=sys.stderr, flush=True)
                    raise SystemExit(2)

        bad = [p for p in segments if not p.is_file() or not segment_is_valid(p)]
        if bad:
            raise SystemExit(f"[P0-GUARD] Невалидные сегменты для concat: {[str(p) for p in bad]}")

        Path("build").mkdir(exist_ok=True)
        Path("build/actual_timings.json").write_text(
            json.dumps(actual_timings, ensure_ascii=False, indent=2), encoding="utf-8")

        concat_list = tmp_dir / "concat.txt"
        concat_list.write_text(
            "".join(f"file '{p.resolve().as_posix()}'{NL}duration {round(t['duration'] * fps) / fps:.9f}{NL}"
                    for p, t in zip(segments, actual_timings)), encoding="utf-8")
        total_frames = sum(round(t["duration"] * fps) for t in actual_timings)
        total = total_frames / fps
        final_samples = round(total_frames * 48000 / fps)
        exact_tail = f",aresample=48000,apad,atrim=end_sample={final_samples},asetpts=N/SR/TB"

        measured = measure_loudness(concat_list)
        ln = "loudnorm=I=-14:TP=-1.5:LRA=11"
        if measured:
            ln += (f":measured_I={measured['input_i']}:measured_TP={measured['input_tp']}"
                   f":measured_LRA={measured['input_lra']}:measured_thresh={measured['input_thresh']}"
                   f":offset={measured['target_offset']}:linear=true")

        final_out = out_dir / (f"{project_name}_720p_preview.mp4" if args.preview_only else f"{project_name}.mp4")
        final_cmd = ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_list),
                     "-map", "0:v", "-map", "0:a", "-c:v", "copy", "-c:a", "aac", "-b:a", f"{audio_bitrate}k",
                     "-ar", "48000", "-ac", "2", "-af", ln + exact_tail, "-movflags", "+faststart", str(final_out)]
        loudnorm_mode = "two-pass" if measured else "single-pass"
        try:
            run(final_cmd)
        except subprocess.CalledProcessError:
            loudnorm_mode = "single-pass"
            print("[WARN] Двухпроходный loudnorm отклонён FFmpeg — повторяю финал в однопроходном режиме.",
                  flush=True)
            run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_list),
                 "-map", "0:v", "-map", "0:a", "-c:v", "copy", "-c:a", "aac", "-b:a", f"{audio_bitrate}k",
                 "-ar", "48000", "-ac", "2", "-af", "loudnorm=I=-14:TP=-1.5:LRA=11" + exact_tail,
                 "-movflags", "+faststart", str(final_out)])

        if master_path:
            mixed = tmp_dir / "master_mix.mp4"
            run(["ffmpeg", "-y", "-i", str(final_out), "-i", str(master_path), "-map", "0:v", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac", "-b:a", f"{audio_bitrate}k", "-ar", "48000", "-ac", "2", "-af", "loudnorm=I=-14:TP=-1.5:LRA=11" + exact_tail, "-movflags", "+faststart", str(mixed)])
            os.replace(mixed, final_out)
        subtitle = manifest.get("subtitles_burn_in") or {}
        source_srt = subtitle.get("srt_content")
        if isinstance(source_srt, str) and source_srt.strip():
            # Fixed filename for filtergraph safety; source text is never shell-interpolated.
            srt_path = out_dir / "nexus_source.srt"
            srt_path.write_bytes(source_srt.encode("utf-8"))
            if subtitle.get("burn_in") is True:
                burned = tmp_dir / "subtitles.mp4"
                run(["ffmpeg", "-y", "-i", str(final_out), "-vf", "subtitles=output/nexus_source.srt", "-c:v", "libx264", "-preset", preset, "-crf", str(crf), "-c:a", "copy", "-movflags", "+faststart", str(burned)])
                os.replace(burned, final_out)
        final_info = probe(final_out)
        av_delta = (final_info["audio_duration"] - final_info["video_duration"]
                    if final_info["audio_duration"] is not None else None)
        if (av_delta is None or abs(av_delta) > 1 / fps or
                abs(final_info["video_duration"] - total) > 1 / fps or
                (final_info["video_frames"] is not None and final_info["video_frames"] != total_frames)):
            raise SystemExit(f"[AV SYNC] Output outside frame tolerance: {final_info}, expected {total_frames} frames")
        size_mb = round(final_out.stat().st_size / (1024 * 1024), 2)
        print(f"[DONE] {final_out} | {fmt_clock(total)} | {len(segments)} сцен | {size_mb} MB | "
              f"wall {(time.monotonic() - t0) / 60:.1f} мин", flush=True)
        (out_dir / "final_output_name.txt").write_text(final_out.name, encoding="utf-8")

        chapters = []
        for t in actual_timings:
            label = (entries[t["scene_index"] - 1].get("title")
                     or entries[t["scene_index"] - 1].get("name")
                     or f"Scene {t['scene_index']}")
            chapters.append(f"{fmt_clock(t['scene_start'])} {label}")
        (out_dir / "output_chapters.txt").write_text(NL.join(chapters) + NL, encoding="utf-8")

        for lang in ("en", "ru"):
            lines, n = [], 1
            for t in actual_timings:
                subs = entries[t["scene_index"] - 1].get("subtitles") or {}
                text = str(subs.get(lang) or subs.get(lang.upper()) or "").strip()
                if text and t["scene_end"] > t["voice_start"]:
                    lines.append(f"{n}{NL}{fmt_srt(t['voice_start'])} --> {fmt_srt(t['scene_end'])}{NL}{text}{NL}")
                    n += 1
            if lines:
                (out_dir / f"{project_name}_{lang.upper()}.srt").write_text(NL.join(lines), encoding="utf-8")

        card = [f"# Release Card: {manifest.get('video_title', project_name)}", "",
                f"- **Project:** `{project_name}`",
                f"- **Duration:** `{total:.2f}s` (`{fmt_clock(total)}`)",
                f"- **File Size:** `{size_mb} MB`",
                f"- **Resolution:** `{w}x{h} @ {fps}fps`",
                f"- **Bitrate cap:** `{cap_label}`",
                f"- **Scenes:** `{len(segments)}`",
                f"- **Loudness target:** `-14 LUFS / -1.5 dBTP`", "",
                "## Chapters", "", *chapters, ""]
        (out_dir / "RELEASE_CARD.md").write_text(NL.join(card), encoding="utf-8")

        preview = out_dir / f"{project_name}_720p_preview.mp4"
        preview_limit = export.get("preview_duration_sec")
        preview_args = []
        if preview_limit is not None:
            try:
                limit = float(preview_limit)
                if not math.isfinite(limit) or limit < 0:
                    raise ValueError("expected a finite non-negative duration")
                if limit > 0:
                    preview_args = ["-t", str(limit)]
            except (TypeError, ValueError) as exc:
                raise SystemExit(f"[PREVIEW] Invalid preview_duration_sec: {exc}") from exc
        if not args.preview_only:
            run(["ffmpeg", "-y", "-i", str(final_out)] + preview_args +
                ["-vf", "scale=1280:720", "-c:v", "libx264", "-crf", "24",
                 "-preset", "veryfast", "-c:a", "copy", "-movflags", "+faststart", str(preview)])

        final_measure = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(final_out),
                                        "-map", "0:a:0", "-af", "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json",
                                        "-f", "null", "-"], capture_output=True, text=True, check=True)
        final_matches = re.findall(r'\{[^{}]*"input_i"[^{}]*\}', final_measure.stderr)
        final_levels = json.loads(final_matches[-1]) if final_matches else {}
        def finite_level(key):
            value = float(final_levels.get(key, "nan"))
            return value if math.isfinite(value) else None
        qc = {"render_mode": "preview" if args.preview_only else "master", "duration_sec": round(total, 3), "duration_formatted": fmt_clock(total),
              "integrated_lufs": finite_level("input_i"), "true_peak_dbtp": finite_level("input_tp"),
              "loudness_range_lu": finite_level("input_lra"), "target_lufs": -14.0, "target_true_peak_dbtp": -1.5,
              "scene_audio_qc": audio_scene_qc,
              "audio_qc_note": "Source measurements and estimated pre-duck levels; mixed segment measured before master normalization.",
              "expected_video_frames": total_frames, "actual_video_frames": final_info["video_frames"],
              "video_duration_sec": final_info["video_duration"], "audio_duration_sec": final_info["audio_duration"],
              "av_delta_ms": round(av_delta * 1000, 3), "av_tolerance_ms": 1000 / fps,
              "scenes": len(segments),
              "resolution": f"{w}x{h}", "fps": fps, "file_size_mb": size_mb,
              "bitrate_cap_mbps": maxrate_mbps,
              "loudnorm_mode": loudnorm_mode,
              "encode_speed_x": round((content_done / 60.0) / max((time.monotonic() - t0) / 60.0, 0.01), 3)}
        Path("qc_report.json").write_text(json.dumps(qc, ensure_ascii=False, indent=2), encoding="utf-8")
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)  # seg_cache/ НЕ удаляем — это резюм


if __name__ == "__main__":
    main()
