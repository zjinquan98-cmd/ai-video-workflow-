#!/usr/bin/env python3
"""Guarded Kling 4.0 text/image-to-video API adapter."""
from __future__ import annotations
import argparse, base64, hashlib, json, os, re, sys, time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen
from typing import Any

DEFAULT_BASE_URL = "https://api-singapore.klingai.com"
ALLOWED_MODELS = {"kling-4.0", "kling-4.0-flash"}
SAFE_TASK_ID = re.compile(r"^[A-Za-z0-9._-]{1,200}$")
MAX_IMAGE_BYTES = 30 * 1024 * 1024
MAX_VIDEO_BYTES = 500 * 1024 * 1024

class KlingAdapterError(RuntimeError):
    pass

def load_config(environ: dict[str, str] | None = None) -> dict[str, Any]:
    env = os.environ if environ is None else environ
    key = env.get("KLING_API_KEY", "").strip()
    model = env.get("KLING_VIDEO_MODEL", "kling-4.0").strip()
    base = env.get("KLING_API_BASE_URL", DEFAULT_BASE_URL).strip().rstrip("/")
    if not key or key.lower() in {"replace-with-your-key", "your-api-key"}:
        raise KlingAdapterError("KLING_API_KEY is missing or still a placeholder")
    if model not in ALLOWED_MODELS:
        raise KlingAdapterError("KLING_VIDEO_MODEL must be kling-4.0 or kling-4.0-flash")
    parsed = urlparse(base)
    if parsed.scheme != "https" and not (parsed.scheme == "http" and parsed.hostname in {"127.0.0.1", "localhost"}):
        raise KlingAdapterError("KLING_API_BASE_URL must use HTTPS (HTTP only for localhost tests)")
    if parsed.hostname not in {"api-singapore.klingai.com", "127.0.0.1", "localhost"} or not parsed.netloc:
        raise KlingAdapterError("KLING_API_BASE_URL must use the official Singapore API host")
    try:
        timeout = int(env.get("KLING_TIMEOUT_SECONDS", "60"))
    except ValueError as exc:
        raise KlingAdapterError("KLING_TIMEOUT_SECONDS must be an integer") from exc
    if timeout <= 0:
        raise KlingAdapterError("KLING_TIMEOUT_SECONDS must be positive")
    return {"api_key": key, "model": model, "base_url": base, "timeout": timeout}

def sanitized_config(environ: dict[str, str] | None = None) -> dict[str, Any]:
    cfg = load_config(environ)
    return {"provider":"kling-ai","api_key_present":True,"api_key_display":"REDACTED",
            "base_url":cfg["base_url"],"model":cfg["model"],
            "timeout_seconds":cfg["timeout"],"network_request_performed":False}

def _request(method: str, url: str, config: dict[str, Any], body: dict[str, Any] | None = None) -> dict[str, Any]:
    headers = {"Authorization":f"Bearer {config['api_key']}","Content-Type":"application/json"}
    data = None if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = Request(url,data=data,headers=headers,method=method)
    try:
        with urlopen(req,timeout=config["timeout"]) as response:
            raw=response.read()
    except HTTPError as exc:
        raise KlingAdapterError(f"Kling API returned HTTP {exc.code}") from exc
    except (URLError,TimeoutError) as exc:
        raise KlingAdapterError(f"Kling API {method} request failed: {type(exc).__name__}") from exc
    try:
        result=json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError,json.JSONDecodeError) as exc:
        raise KlingAdapterError("Kling API returned invalid JSON") from exc
    if not isinstance(result,dict):
        raise KlingAdapterError("Kling API response must be a JSON object")
    if result.get("code",0) != 0:
        raise KlingAdapterError(f"Kling API rejected request (code={result.get('code')}, request_id={result.get('request_id','unknown')})")
    return result

def _validate_prompt_length(prompt: str) -> None:
    ascii_count=sum(1 for char in prompt if ord(char)<128)
    non_ascii_count=len(prompt)-ascii_count
    if ascii_count/26000 + non_ascii_count/11000 > 1:
        raise KlingAdapterError("prompt exceeds Kling 4.0 mixed-language character limit")

def _build_settings(options: dict[str, Any] | None) -> dict[str, Any]:
    if options is not None and not isinstance(options, dict):
        raise KlingAdapterError("options must be a JSON object")
    values=options or {}
    allowed={"aspect_ratio","duration","resolution","generate_audio","dynamic_range"}
    unknown=set(values)-allowed
    if unknown:
        raise KlingAdapterError("unsupported request option(s): "+", ".join(sorted(unknown)))
    settings={}
    ratio=values.get("aspect_ratio")
    if ratio is not None:
        if not isinstance(ratio, str) or ratio not in {"21:9","16:9","9:16","1:1","4:3","3:4","adaptive"}:
            raise KlingAdapterError("unsupported Kling aspect_ratio")
        settings["aspect_ratio"]=ratio
    duration=values.get("duration")
    if duration is not None:
        if not isinstance(duration,int) or isinstance(duration,bool) or not 3<=duration<=30:
            raise KlingAdapterError("Kling 4.0 duration must be an integer from 3 to 30 seconds")
        settings["duration"]=duration
    resolution=values.get("resolution")
    if resolution is not None:
        if not isinstance(resolution, str) or resolution not in {"720p","1080p","4k"}:
            raise KlingAdapterError("Kling resolution must be 720p, 1080p, or 4k")
        settings["resolution"]=resolution
    if "generate_audio" in values:
        if not isinstance(values["generate_audio"],bool):
            raise KlingAdapterError("generate_audio must be a boolean")
        settings["audio"]="native" if values["generate_audio"] else "off"
    dynamic=values.get("dynamic_range")
    if dynamic is not None:
        if not isinstance(dynamic, str) or dynamic not in {"sdr","hdr"}:
            raise KlingAdapterError("dynamic_range must be sdr or hdr")
        if dynamic=="hdr" and resolution not in {"1080p","4k"}:
            raise KlingAdapterError("Kling HDR requires 1080p or 4k resolution")
        settings["dynamic_range"]=dynamic
    return settings

def submit_video(prompt: str, options: dict[str,Any] | None = None,
                 first_frame_path: Path | None = None,
                 environ: dict[str,str] | None = None, *,
                 allow_live_submit: bool = False) -> dict[str,Any]:
    if not allow_live_submit:
        raise KlingAdapterError("paid video submission is disabled; explicitly pass allow_live_submit=True after confirming model access and cost")
    if not isinstance(prompt,str) or not prompt.strip():
        raise KlingAdapterError("prompt must be a non-empty string")
    _validate_prompt_length(prompt)
    cfg=load_config(environ)
    settings=_build_settings(options)
    if cfg["model"] == "kling-4.0-flash":
        if settings.get("duration", 10) > 20:
            raise KlingAdapterError("Kling 4.0 Flash supports a maximum duration of 20 seconds")
        if settings.get("resolution") not in {None, "720p"}:
            raise KlingAdapterError("Kling 4.0 Flash supports 720p only")
        if settings.get("dynamic_range") == "hdr":
            raise KlingAdapterError("Kling 4.0 Flash supports SDR only")
    if first_frame_path is not None and "aspect_ratio" in settings:
        raise KlingAdapterError("Kling 4.0 image-to-video derives aspect ratio from the first frame; aspect_ratio is not supported")
    if first_frame_path is None:
        body={"prompt":prompt.strip(),"settings":settings,"options":{"watermark_info":{"enabled":False}}}
        endpoint="/text-to-video/"+cfg["model"]
    else:
        path=Path(first_frame_path)
        if path.suffix.lower() not in {".jpg",".jpeg",".png"}:
            raise KlingAdapterError("first frame must be a JPEG or PNG image")
        if path.is_symlink() or not path.is_file():
            raise KlingAdapterError("first frame must be an existing regular non-symlink file")
        size=path.stat().st_size
        if size<=0 or size>MAX_IMAGE_BYTES:
            raise KlingAdapterError("first frame must be non-empty and no larger than 30 MiB")
        encoded=base64.b64encode(path.read_bytes()).decode("ascii")
        body={"contents":[{"type":"prompt","text":prompt.strip()},
                          {"type":"first_frame","url":encoded,"id":"first_frame"}],
              "settings":settings,"options":{"watermark_info":{"enabled":False}}}
        endpoint="/image-to-video/"+cfg["model"]
    result=_request("POST",cfg["base_url"]+endpoint,cfg,body)
    data=result.get("data")
    if not isinstance(data,dict) or not isinstance(data.get("id"),str) or not data["id"]:
        raise KlingAdapterError("Kling submit response did not include a task id")
    return {"platform":"kling","provider_task_id":data["id"],"status":"SUBMITTED",
            "provider_status":data.get("status","submitted"),"model":cfg["model"],
            "request_id":result.get("request_id"),"provider_response":result,
            "warning":"Submission is not proof of generation success; poll and inspect the downloaded media.",
            "billing_note":"Charges depend on model, settings, input assets, and output duration; verify the account console before submission."}

def query_video(task_id: str, environ: dict[str,str] | None = None) -> dict[str,Any]:
    if not isinstance(task_id,str) or not SAFE_TASK_ID.fullmatch(task_id):
        raise KlingAdapterError("task_id contains unsupported characters")
    cfg=load_config(environ)
    raw=_request("GET",cfg["base_url"]+"/tasks?"+urlencode({"task_ids":task_id}),cfg)
    data=raw.get("data")
    if not isinstance(data,list):
        raise KlingAdapterError("Kling task query response data must be an array")
    task=next((item for item in data if isinstance(item,dict) and item.get("id")==task_id),None)
    if task is None:
        raise KlingAdapterError("Kling task query returned no matching task")
    status=str(task.get("status","unknown")).lower()
    mapping={"submitted":"QUEUED","processing":"RUNNING","succeeded":"SUCCEEDED","failed":"FAILED"}
    outputs=task.get("outputs") if isinstance(task.get("outputs"),list) else []
    video=next((item for item in outputs if isinstance(item,dict) and item.get("type")=="video"),{})
    return {"platform":"kling","provider_task_id":task_id,"status":mapping.get(status,"UNKNOWN"),
            "provider_status":status,"video_url":video.get("url"),
            "watermark_url":video.get("watermark_url"),"duration":video.get("duration"),
            "usage":task.get("usage",{}),"billing":task.get("billing",[]),
            "error":task.get("message"),"provider_response":task}

def wait_video(task_id: str,poll_interval_seconds:float=10.0,max_wait_seconds:float=900.0,
               environ:dict[str,str] | None=None) -> dict[str,Any]:
    if poll_interval_seconds<=0 or max_wait_seconds<=0:
        raise KlingAdapterError("poll interval and max wait must be positive")
    deadline=time.monotonic()+max_wait_seconds
    while True:
        result=query_video(task_id,environ)
        if result["status"] in {"SUCCEEDED","FAILED"}:
            return result
        remaining=deadline-time.monotonic()
        if remaining<=0:
            result["wait_timed_out"]=True
            result["warning"]="Local polling deadline reached; provider task may still be running."
            return result
        time.sleep(min(poll_interval_seconds,remaining))

def download_video(video_url:str,destination:Path,environ:dict[str,str] | None=None) -> dict[str,Any]:
    cfg=load_config(environ)
    parsed=urlparse(video_url)
    if parsed.scheme!="https" or not parsed.netloc:
        raise KlingAdapterError("video_url must be an absolute HTTPS URL")
    if destination.exists():
        raise KlingAdapterError(f"destination already exists: {destination}")
    destination.parent.mkdir(parents=True,exist_ok=True)
    req=Request(video_url)  # Never forward the API key to the media host.
    temp=destination.with_name(destination.name+".part")
    digest=hashlib.sha256()
    total=0
    temp_created=False
    try:
        with urlopen(req,timeout=cfg["timeout"]) as response:
            with temp.open("xb") as handle:
                temp_created=True
                declared=response.headers.get("Content-Length")
                if declared and int(declared)>MAX_VIDEO_BYTES:
                    raise KlingAdapterError("video exceeds 500 MiB download limit")
                while True:
                    chunk=response.read(1024*1024)
                    if not chunk: break
                    total+=len(chunk)
                    if total>MAX_VIDEO_BYTES:
                        raise KlingAdapterError("video exceeds 500 MiB download limit")
                    digest.update(chunk); handle.write(chunk)
        if total==0: raise KlingAdapterError("downloaded video is empty")
        temp.replace(destination)
    except (HTTPError,URLError,TimeoutError) as exc:
        raise KlingAdapterError(f"video download failed: {type(exc).__name__}") from exc
    finally:
        if temp_created and temp.exists(): temp.unlink()
    return {"path":str(destination),"size_bytes":total,"sha256":digest.hexdigest()}

def main() -> int:
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="command",required=True)
    sub.add_parser("check-config")
    submit=sub.add_parser("submit"); submit.add_argument("--prompt-file",required=True,type=Path)
    submit.add_argument("--options-json",type=Path); submit.add_argument("--first-frame",type=Path)
    submit.add_argument("--allow-live-submit",action="store_true",help="authorize a potentially billable API submission")
    status=sub.add_parser("status"); status.add_argument("--task-id",required=True)
    wait=sub.add_parser("wait"); wait.add_argument("--task-id",required=True)
    wait.add_argument("--poll-interval",type=float,default=10.0); wait.add_argument("--max-wait",type=float,default=900.0)
    download=sub.add_parser("download"); download.add_argument("--video-url",required=True); download.add_argument("--output",required=True,type=Path)
    args=parser.parse_args()
    try:
        if args.command=="check-config": result=sanitized_config()
        elif args.command=="submit":
            opts=json.loads(args.options_json.read_text(encoding="utf-8")) if args.options_json else None
            result=submit_video(args.prompt_file.read_text(encoding="utf-8"),opts,args.first_frame,
                                allow_live_submit=args.allow_live_submit)
        elif args.command=="status": result=query_video(args.task_id)
        elif args.command=="wait": result=wait_video(args.task_id,args.poll_interval,args.max_wait)
        else: result=download_video(args.video_url,args.output)
    except (OSError,json.JSONDecodeError,KlingAdapterError,ValueError) as exc:
        print(json.dumps({"status":"ERROR","message":str(exc)},ensure_ascii=False),file=sys.stderr); return 2
    print(json.dumps(result,ensure_ascii=False,indent=2)); return 0

if __name__=="__main__":
    raise SystemExit(main())
