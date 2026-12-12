import hashlib,json,re
from copy import deepcopy

STATES={"pending_confirm","flagged_hold","approved","retry_needed"}
PROTECTED={"axis","axis_line","camera","camera_position","camera_path","lens","screen_direction","eyeline","blocking","prop","prop_state","prop_owner","prop_location","character_id","shot_order"}
def digest(obj):
 return hashlib.sha256(json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()).hexdigest()
def merge_style(project,episode):
 bad=PROTECTED.intersection(episode or {})
 if bad: raise ValueError("style cannot override continuity fields: "+",".join(sorted(bad)))
 return {**(project or {}),**(episode or {})}
def dialogue_time(text,cfg):
 text=text or ""; count=len(re.sub(r"\\s+","",text)); rate=max(1,float(cfg.get("characters_per_minute",240)))
 pauses=[]
 for token,key in [("，","comma_pause_seconds"),(",", "comma_pause_seconds"),("、","breath_pause_seconds"),("。","sentence_pause_seconds"),(".","sentence_pause_seconds"),("！","sentence_pause_seconds"),("？","sentence_pause_seconds"),("……","emotional_pause_seconds"),("—","emotional_pause_seconds")]:
  pauses += [{"after_character":m.end(),"token":token,"seconds":float(cfg.get(key,0))} for m in re.finditer(re.escape(token),text)]
 base=count/rate*60; extra=sum(p["seconds"] for p in pauses)
 return {"estimated_character_count":count,"pause_points":sorted(pauses,key=lambda p:p["after_character"]),"recommended_read_seconds":round(base+extra,2),"pause_seconds":round(extra,2)}
def audit(source,cfg):
 style=merge_style(cfg.get("style_profile"),source.get("episode_style",{})); timing=cfg.get("dialogue_timing",{}); nodes=[]; risks=[]
 shots=sorted(source.get("shots",[]),key=lambda x:x["storyboard_order"])
 orders=[x["storyboard_order"] for x in shots]
 if len(orders)!=len(set(orders)): raise ValueError("duplicate storyboard_order")
 for s in shots:
  d=dialogue_time(s.get("dialogue",""),timing)
  handles={k:float(s.get(k,timing.get(k,0))) for k in ("head_handle_seconds","tail_handle_seconds","reaction_seconds","environmental_silence_seconds")}
  if "reaction_seconds" not in s: handles["reaction_seconds"]=float(timing.get("reaction_seconds",0))
  if "environmental_silence_seconds" not in s: handles["environmental_silence_seconds"]=float(timing.get("environmental_silence_seconds",0))
  total=round(d["recommended_read_seconds"]+sum(handles.values()),2)
  n={"shot_id":s["shot_id"],"storyboard_order":s["storyboard_order"],"episode_id":source.get("episode_id","EP-001"),"scene_id":s.get("scene_id","SC-001"),"shot_group_id":s.get("shot_group_id","SG-001"),"character_anchor_ids":s.get("character_anchor_ids",[]),"scene_anchor_id":s.get("scene_anchor_id","SCENE-001"),"keyframe_anchor_id":s.get("keyframe_anchor_id",s["shot_id"]+"-KF-01"),"active_candidate":deepcopy(s.get("candidate",{})),"history_versions":deepcopy(s.get("history_versions",[])),"dialogue_timing":{**d,**handles,"total_shot_seconds":total},"style_profile":style,"status":"pending_confirm"}
  text=" ".join(str(s.get(k,"")) for k in ("dialogue","visual_prompt","candidate")); hits=[]
  for category,terms in cfg.get("risk_terms",{}).items():
   for term in terms:
    if term and term.casefold() in text.casefold(): hits.append({"category":category,"term":term})
  if hits:
   n["status"]="flagged_hold"; risks.append({"shot_id":s["shot_id"],"hits":hits,"rewrite_draft":"改用非露骨、非伤害细节、可拍摄的动作与环境反应表达，保持人物动机和连续性。","affected_node":s["shot_id"],"timing_or_style_impact":"重新估算朗读与反应留白；不得改变镜头硬约束。","alternative":"使用画外音、物件特写、环境声或角色反应镜头。"})
  nodes.append(n)
 plan={"schema_version":"1.0","plan_number":int(source.get("plan_number",1)),"project_id":cfg.get("project_id"),"episode_id":source.get("episode_id","EP-001"),"canvas":{"group_by":["episode_id","scene_id","shot_group_id"],"active_candidate_field":"active_candidate","history_field":"history_versions","sort_by":"storyboard_order","allowed_states":sorted(STATES)},"nodes":nodes,"risk_review":{"draft_created_before_notice":True,"matches":risks},"dispatch":{"mode":"local_only","provider_submission_enabled":False}}
 h=digest(plan)
 return {"phase":"A","plan_hash":h,"plan":plan,"dispatch_performed":False,"risk_notice":risks}
def dispatch(report,phrase,plan_hash):
 if digest(report["plan"])!=report["plan_hash"] or plan_hash!=report["plan_hash"]: raise ValueError("plan changed or hash mismatch")
 num=report["plan"]["plan_number"]
 if phrase not in ("确认执行阶段B",f"确认执行方案 {num}"): raise PermissionError("exact Phase B confirmation required")
 if any(n["status"]=="flagged_hold" for n in report["plan"]["nodes"]): raise PermissionError("flagged_hold nodes require rewrite and re-audit")
 jobs=[{"shot_id":n["shot_id"],"storyboard_order":n["storyboard_order"],"status":"pending_confirm","execution":"LOCAL_QUEUE_ONLY","provider_submission":False} for n in report["plan"]["nodes"]]
 return {"plan_hash":report["plan_hash"],"jobs":jobs,"provider_submission_enabled":False}
def markdown(report):
 lines=["# Literary Canvas 阶段 A 审计",f"方案 SHA-256：{report['plan_hash']}","阶段 A：仅审计，无派发"]
 for n in report["plan"]["nodes"]:
  t=n["dialogue_timing"]; lines += [f"## {n['storyboard_order']}. {n['shot_id']} — {n['status']}",f"- 预估字符数：{t['estimated_character_count']}",f"- 停顿点：{json.dumps(t['pause_points'],ensure_ascii=False)}",f"- 建议朗读时长：{t['recommended_read_seconds']} 秒",f"- 分镜总时长：{t['total_shot_seconds']} 秒",f"- 起幅/落幅：{t['head_handle_seconds']} / {t['tail_handle_seconds']} 秒",f"- 情绪反应/环境留白：{t['reaction_seconds']} / {t['environmental_silence_seconds']} 秒"]
 lines += ["## 风险提醒（改写草稿先于提醒）"]
 for r in report["risk_notice"]: lines += [f"- 节点 {r['shot_id']}：{r['hits']}",f"  - 改写：{r['rewrite_draft']}",f"  - 影响：{r['timing_or_style_impact']}",f"  - 替代：{r['alternative']}"]
 return "\n".join(lines)+"\n"
