import json, os, subprocess, tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def run(*args):
    return subprocess.check_output(args,stderr=subprocess.STDOUT)
with tempfile.TemporaryDirectory() as td:
    os.chdir(td)
    os.environ["NEXUS_LOCAL_ONLY"]="1"
    os.environ.pop("GDRIVE_FOLDER_ID",None)
    Path("assets").mkdir()
    for color in ("blue","red"):
        run("ffmpeg","-v","error","-f","lavfi","-i",f"color=c={color}:s=320x180:r=24","-t","2","-c:v","libx264","-pix_fmt","yuv420p",f"assets/{color}.mp4")
    run("ffmpeg","-v","error","-f","lavfi","-i","sine=frequency=440:sample_rate=48000","-t","4","assets/master.wav")
    srt="1\r\n00:00:00,100 --> 00:00:01,900\r\nТроя\r\n"
    m={"project_name":"NarrativeFixture","timeline":[{"scene_id":c,"file_name":c+".mp4","duration":2,"video_duration_mode":"native","camera_policy":"native","transition":"cut","source_audio_enabled":False} for c in ("blue","red")],"export_settings":{"resolution":"720p","fps":24,"preset":"ultrafast","crf":24,"lower_third_config":{"enabled":False},"brand_identity":{"enabled":False}},"master_audio":{"file_name":"master.wav"},"subtitles_burn_in":{"burn_in":True,"srt_content":srt}}
    Path("manifest.json").write_text(json.dumps(m,ensure_ascii=False),encoding="utf-8")
    cmd=["python3",str(ROOT/"assemble_scenes.py"),"manifest.json","--assets-dir","assets"]
    run(*cmd,"--preflight")
    assert json.loads(Path("preflight_report.json").read_text())["status"]=="PASS"
    bad=json.loads(json.dumps(m));bad["timeline"][0]["file_name"]="absent.mp4"
    Path("bad.json").write_text(json.dumps(bad))
    assert subprocess.run(["python3",str(ROOT/"assemble_scenes.py"),"bad.json","--assets-dir","assets","--preflight"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode!=0
    print("CI323_REAL_MEDIA_PREFLIGHT_PASS")
    run(*cmd,"--preview-only")
    out="output/NarrativeFixture_720p_preview.mp4"
    p=json.loads(run("ffprobe","-v","error","-show_streams","-show_format","-of","json",out))
    v=next(s for s in p["streams"] if s["codec_type"]=="video")
    assert (v["width"],v["height"],v["r_frame_rate"])==(1280,720,"24/1")
    assert any(s["codec_type"]=="audio" for s in p["streams"])
    assert abs(float(p["format"]["duration"])-4)<0.1
    assert Path("output/nexus_source.srt").read_bytes()==srt.encode()
    for t,channel in (("0.5",2),("2.5",0)):
        rgb=run("ffmpeg","-v","error","-ss",t,"-i",out,"-frames:v","1","-vf","crop=100:100:0:0,scale=1:1","-pix_fmt","rgb24","-f","rawvideo","pipe:1")
        assert rgb[channel]>max(rgb[i] for i in range(3) if i!=channel)+40
    qc=json.loads(Path("qc_report.json").read_text())
    assert qc["scenes"]==2 and abs(qc["av_delta_ms"])<=qc["av_tolerance_ms"]
    print("CI323_NARRATIVE_FFMPEG_PASS")
