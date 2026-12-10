#!/usr/bin/env python3
"""Build a self-contained, offline browser worksheet for human visual-review decisions."""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Any

from tools.validate_artifact import validate as validate_artifact
from tools.media_frame_sampler import probe_frame, FrameSamplerError
from tools.visual_review_human_confirm import CATEGORIES, build_decision_template


class ReviewHtmlError(ValueError):
    pass


MAX_FRAMES = 200
MAX_IMAGE_BYTES = 10 * 1024 * 1024
MAX_TOTAL_IMAGE_BYTES = 100 * 1024 * 1024


def _read_json(path: Path, label: str) -> dict[str, Any]:
    if path.is_symlink() or not path.is_file():
        raise ReviewHtmlError(f"{label} must be a regular non-symlink file")
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ReviewHtmlError(f"cannot read {label}: {exc}") from exc
    if not isinstance(value, dict):
        raise ReviewHtmlError(f"{label} root must be an object")
    return value


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _script_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).replace(
        "<", "\\u003c"
    ).replace(">", "\\u003e").replace("&", "\\u0026")


def build_review_html(
    packet_path: Path, candidates_path: Path, manifest_path: Path
) -> str:
    packet = _read_json(packet_path, "review packet")
    candidates = _read_json(candidates_path, "AI candidate response")
    manifest = _read_json(manifest_path, "frame manifest")
    errors = validate_artifact("media_frame_evidence", manifest)
    if errors:
        raise ReviewHtmlError("frame manifest invalid: " + "; ".join(errors))
    if packet.get("project_id") != manifest.get("project_id") or packet.get("video_asset_id") != manifest.get("video_asset_id"):
        raise ReviewHtmlError("packet and frame manifest identity mismatch")
    if packet.get("frame_manifest_sha256") != _sha256(manifest_path):
        raise ReviewHtmlError("frame manifest changed since packet compilation")
    if len(packet.get("frames", [])) > MAX_FRAMES:
        raise ReviewHtmlError(f"frame count exceeds offline worksheet limit ({MAX_FRAMES})")
    template = build_decision_template(packet_path, candidates_path)
    manifest_root = manifest_path.parent.resolve()
    manifest_samples = {item["sample_id"]: item for item in manifest["samples"]}
    if len(manifest_samples) != len(manifest["samples"]):
        raise ReviewHtmlError("frame manifest contains duplicate sample IDs")
    packet_sample_ids = [frame.get("sample_id") for frame in packet["frames"]]
    if len(packet_sample_ids) != len(set(packet_sample_ids)) or set(packet_sample_ids) != set(manifest_samples):
        raise ReviewHtmlError("packet must cover every manifest sample exactly once")
    if packet.get("frame_count") != len(packet["frames"]):
        raise ReviewHtmlError("packet frame_count does not match its frames array")
    total_bytes = 0
    frames: dict[str, dict[str, Any]] = {}
    for frame in packet["frames"]:
        sample_id = frame["sample_id"]
        source = manifest_samples.get(sample_id)
        if source is None:
            raise ReviewHtmlError(f"packet sample missing from manifest: {sample_id}")
        for key in ("image_file", "sha256", "file_size_bytes", "width", "height"):
            if frame.get(key) != source.get(key):
                raise ReviewHtmlError(f"packet frame metadata mismatch for {sample_id}: {key}")
        image_path = manifest_root / source["image_file"]
        if image_path.is_symlink() or not image_path.is_file() or image_path.resolve().parent != manifest_root:
            raise ReviewHtmlError(f"unsafe or missing frame image: {sample_id}")
        size = image_path.stat().st_size
        if size != source["file_size_bytes"] or size > MAX_IMAGE_BYTES:
            raise ReviewHtmlError(f"frame image size invalid or exceeds {MAX_IMAGE_BYTES} bytes: {sample_id}")
        total_bytes += size
        if total_bytes > MAX_TOTAL_IMAGE_BYTES:
            raise ReviewHtmlError(f"embedded images exceed total limit ({MAX_TOTAL_IMAGE_BYTES} bytes)")
        if _sha256(image_path) != source["sha256"]:
            raise ReviewHtmlError(f"frame image SHA-256 mismatch: {sample_id}")
        try:
            dimensions = probe_frame(image_path)
        except (FrameSamplerError, OSError, ValueError, KeyError, TypeError) as exc:
            raise ReviewHtmlError(f"frame is not a valid fully decodable JPEG ({sample_id}): {exc}") from exc
        if dimensions["width"] != source["width"] or dimensions["height"] != source["height"]:
            raise ReviewHtmlError(f"decoded frame dimensions mismatch: {sample_id}")
        image_bytes = image_path.read_bytes()
        if len(image_bytes) != size or hashlib.sha256(image_bytes).hexdigest() != source["sha256"]:
            raise ReviewHtmlError(f"frame image changed while building worksheet: {sample_id}")
        encoded = base64.b64encode(image_bytes).decode("ascii")
        frame_data = {key: value for key, value in frame.items() if key != "image_path"}
        frames[sample_id] = {
            **frame_data,
            "image_data_url": "data:image/jpeg;base64," + encoded,
        }

    data = {
        "project_id": packet["project_id"],
        "video_asset_id": packet["video_asset_id"],
        "packet_sha256": _sha256(packet_path),
        "template": template,
        "frames": frames,
        "candidates": candidates,
        "categories": list(CATEGORIES),
    }
    payload = _script_json(data)
    return _HTML.replace("__REVIEW_DATA__", payload)


_HTML = r'''<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>人工视觉审核工作页</title>
<style>
:root{color-scheme:light;font-family:system-ui,-apple-system,"Segoe UI",sans-serif;color:#18212b;background:#f3f5f7}
*{box-sizing:border-box}body{margin:0}header{position:sticky;top:0;background:#fff;border-bottom:1px solid #d9e0e7;padding:12px 16px;z-index:5}
main{max-width:980px;margin:auto;padding:16px}.meta{font-size:13px;color:#536273}.notice{background:#fff8e7;border:1px solid #ead49a;border-radius:10px;padding:12px;margin:12px 0}
.card{background:#fff;border:1px solid #d9e0e7;border-radius:12px;padding:14px;margin:14px 0}
h1{font-size:20px;margin:0 0 6px}h2{font-size:17px;margin:0 0 10px}h3{font-size:15px;margin:12px 0 6px}
img{display:block;width:100%;max-height:460px;object-fit:contain;background:#111;border-radius:8px;margin:10px 0}
label{display:block;font-size:13px;font-weight:650;margin:10px 0 5px}
input,select,textarea{width:100%;font:inherit;border:1px solid #aeb9c5;border-radius:8px;padding:9px;background:#fff}
textarea{min-height:64px;resize:vertical}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:10px}
button{border:0;border-radius:9px;padding:11px 15px;font:inherit;font-weight:700;background:#165dba;color:white}
button:disabled{opacity:.4}.bar{display:flex;gap:10px;align-items:center;flex-wrap:wrap}.progress{font-size:13px;color:#455566}
.item{border-top:1px solid #e5e9ee;padding-top:10px;margin-top:10px}.muted{color:#5c6875;font-size:13px;white-space:pre-wrap}
.badge{display:inline-block;border-radius:99px;padding:3px 8px;background:#eef2f6;font-size:12px}
footer{padding:20px 0;color:#5c6875;font-size:12px}
</style>
</head>
<body>
<header><div class="bar"><div style="flex:1"><h1>人工视觉审核工作页</h1><div id="summary" class="meta"></div></div><div id="progress" class="progress"></div><button id="export">导出人工审核 JSON</button></div></header>
<main>
<div class="notice">本页面离线运行。AI 建议不是事实，必须由人工逐项判断。页面不会联网、不会自动判定成片合格，也不会直接修改 M07 发布门禁。</div>
<section class="card">
<h2>审核人信息</h2>
<div class="grid"><div><label for="reviewer">审核人标识（必填）</label><input id="reviewer" placeholder="填写审核人/审核记录编号"></div><div><label>项目</label><div id="project" class="meta"></div></div></div>
</section>
<section id="findings"></section>
<section id="unobservable"></section>
<section id="frames"></section>
<footer>导出文件必须与原始 packet、候选结果和 frame manifest 一起保存。导出后仍需运行 human-confirm CLI 校验；此页面不是最终验收器。</footer>
</main>
<script id="review-data" type="application/json">__REVIEW_DATA__</script>
<script>
"use strict";
const D=JSON.parse(document.getElementById("review-data").textContent);
const $=id=>document.getElementById(id);
const el=(tag,cls,text)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=String(text);return n;};
const select=(choices,placeholder)=>{const s=el("select");const blank=el("option","",placeholder);blank.value="";s.append(blank);for(const v of choices){const o=el("option","",v);o.value=v;s.append(o);}return s;};
const textarea=()=>el("textarea");
const findingsState=[],unobservableState=[],assessments={};
const frameIds=Object.keys(D.frames);
$("summary").textContent=D.project_id+" / "+D.video_asset_id+" · "+frameIds.length+" 帧 · "+D.candidates.findings.length+" 条建议";
$("project").textContent=D.project_id+" / "+D.video_asset_id;
function updateProgress(){
 const total=findingsState.length+unobservableState.length+frameIds.length*D.categories.length;
 let done=0;
 for(const x of [...findingsState,...unobservableState])if(x.choice.value&&x.notes.value.trim())done++;
 for(const id of frameIds)for(const cat of D.categories){const x=assessments[id][cat];if(x.status.value&&(x.status.value==="PASS"||x.notes.value.trim()))done++;}
 $("progress").textContent=done+" / "+total+" 项已填写";
}
function candidateCard(container,item,index,kind){
 const card=el("article","card"),f=D.frames[item.sample_id];
 card.append(el("h2", "",(kind==="finding"?"AI 建议 #":"不可观察 #")+(index+1)));
 if(f){card.append(el("div","meta",f.shot_id+" · "+f.sample_id+" · "+f.timestamp_seconds+" 秒 · "+f.purpose));const img=el("img");img.src=f.image_data_url;img.alt="抽帧 "+f.sample_id;card.append(img);}
 if(kind==="finding"){
  card.append(el("div","badge",item.category+" · 置信度 "+item.confidence));
  card.append(el("p","",item.observation));card.append(el("p","muted","证据描述："+item.evidence_detail));
 }else{card.append(el("div","badge",item.category));card.append(el("p","",item.reason));}
 const choice=select(kind==="finding"?["CONFIRMED","REJECTED","NEEDS_RECHECK"]:["ACKNOWLEDGED","DISAGREE"],"请选择人工结论");
 const notes=textarea();notes.placeholder="必填：说明判断依据";
 card.append(el("label","","人工结论"));card.append(choice);card.append(el("label","","审核备注（必填）"));card.append(notes);
 const state={choice,notes};(kind==="finding"?findingsState:unobservableState).push(state);
 choice.addEventListener("change",updateProgress);notes.addEventListener("input",updateProgress);container.append(card);
}
$("findings").append(el("h2","","AI 候选问题"));
D.candidates.findings.forEach((item,i)=>candidateCard($("findings"),item,i,"finding"));
if(!D.candidates.findings.length)$("findings").append(el("p","muted","没有 AI 候选问题。"));
$("unobservable").append(el("h2","","无法观察项目"));
D.candidates.unobservable_categories.forEach((item,i)=>candidateCard($("unobservable"),item,i,"unobservable"));
if(!D.candidates.unobservable_categories.length)$("unobservable").append(el("p","muted","没有无法观察项目。"));
$("frames").append(el("h2","","逐帧八类连续性审核"));
for(const id of frameIds){
 const f=D.frames[id],card=el("article","card");card.append(el("h2","",f.shot_id+" · "+id+" · "+f.timestamp_seconds+" 秒"));
 const img=el("img");img.src=f.image_data_url;img.alt="抽帧 "+id;card.append(img);
 const context=f.expected_continuity||{};
 card.append(el("details",""));const details=card.lastChild;details.append(el("summary","","查看批准的连续性上下文"));const pre=el("pre","muted",JSON.stringify(context,null,2));details.append(pre);
 assessments[id]={};
 for(const cat of D.categories){
  const wrap=el("div","item");wrap.append(el("h3","",cat));
  const status=select(["PASS","FAIL","BLOCKED","NOT RUN"],"选择人工评估");
  const notes=textarea();notes.placeholder="FAIL / BLOCKED / NOT RUN 必须填写依据";
  wrap.append(status,notes);card.append(wrap);assessments[id][cat]={status,notes};
  status.addEventListener("change",updateProgress);notes.addEventListener("input",updateProgress);
 }
 $("frames").append(card);
}
function exportDecisions(){
 const reviewer=$("reviewer").value.trim();if(!reviewer){alert("请填写审核人标识。");$("reviewer").focus();return;}
 const candidate_findings=findingsState.map((x,i)=>({finding_index:i,disposition:x.choice.value,reviewer_notes:x.notes.value.trim()}));
 const unobservable_acknowledgements=unobservableState.map((x,i)=>({unobservable_index:i,disposition:x.choice.value,reviewer_notes:x.notes.value.trim()}));
 if(candidate_findings.some(x=>!x.disposition||!x.reviewer_notes)||unobservable_acknowledgements.some(x=>!x.disposition||!x.reviewer_notes)){alert("每条 AI 建议和不可观察项目都必须选择结论并填写备注。");return;}
 const frameAssessments=[];
 for(const id of frameIds){
  const categories={};
  for(const cat of D.categories){
   const x=assessments[id][cat],status=x.status.value,notes=x.notes.value.trim();
   if(!status||(status!=="PASS"&&!notes)){alert("请完成 "+id+" / "+cat+" 的人工评估；非 PASS 必须填写备注。");return;}
   categories[cat]={status,notes};
  }
  frameAssessments.push({sample_id:id,sha256:D.frames[id].sha256,categories});
 }
 const payload={project_id:D.project_id,video_asset_id:D.video_asset_id,packet_sha256:D.packet_sha256,reviewer_ref:reviewer,reviewed_at_utc:new Date().toISOString(),candidate_findings,unobservable_acknowledgements,assessments:frameAssessments};
 const blob=new Blob([JSON.stringify(payload,null,2)+"\n"],{type:"application/json"});
 const url=URL.createObjectURL(blob),a=el("a");a.href=url;a.download="human-decisions.json";document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
 alert("已导出 human-decisions.json。请将其与原始证据文件一起保存，并运行命令行校验。");
}
$("export").addEventListener("click",exportDecisions);
updateProgress();
</script>
</body></html>'''


def write_review_html(content: str, output: Path) -> None:
    if output.is_symlink() or output.exists():
        raise ReviewHtmlError(f"output exists or is a symlink; refusing overwrite: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=output.name + ".", suffix=".tmp", dir=output.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        if output.exists() or output.is_symlink():
            raise ReviewHtmlError(f"output appeared during write: {output}")
        Path(temp_name).replace(output)
    finally:
        if Path(temp_name).exists():
            Path(temp_name).unlink()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--packet", required=True, type=Path)
    parser.add_argument("--candidates", required=True, type=Path)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        resolved = {args.packet.resolve(), args.candidates.resolve(), args.manifest.resolve()}
        if args.output.resolve() in resolved:
            raise ReviewHtmlError("output must differ from all input files")
        content = build_review_html(args.packet, args.candidates, args.manifest)
        write_review_html(content, args.output)
    except (OSError, ValueError, KeyError, TypeError, ReviewHtmlError) as exc:
        print(json.dumps({"status": "ERROR", "message": str(exc)}, ensure_ascii=False, indent=2))
        return 2
    print(json.dumps({
        "status": "OFFLINE_HUMAN_REVIEW_WORKSPACE_CREATED",
        "output": str(args.output),
        "human_decisions_required": True,
        "network_requests": 0,
        "release_decision_made": False,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
