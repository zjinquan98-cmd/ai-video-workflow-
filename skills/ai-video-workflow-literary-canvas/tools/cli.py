import argparse,json
from pathlib import Path
import sys\nHERE=Path(__file__).resolve().parents[1]\nsys.path.insert(0,str(HERE))\nfrom tools.engine import audit,markdown,dispatch
def read(p): return json.loads(Path(p).read_text(encoding="utf-8"))
def main():
 p=argparse.ArgumentParser(); sub=p.add_subparsers(dest="cmd",required=True)
 a=sub.add_parser("audit"); a.add_argument("--input",required=True); a.add_argument("--config",default="skills/ai-video-workflow-literary-canvas/config/project.default.json"); a.add_argument("--output-dir",required=True)
 b=sub.add_parser("dispatch"); b.add_argument("--audit",required=True); b.add_argument("--confirmation",required=True); b.add_argument("--plan-hash",required=True); b.add_argument("--output",default="runs/literary-canvas/local-queue.json")
 x=p.parse_args()
 if x.cmd=="audit":
  r=audit(read(x.input),read(x.config)); d=Path(x.output_dir); d.mkdir(parents=True,exist_ok=True); (d/"audit.json").write_text(json.dumps(r,ensure_ascii=False,indent=2),encoding="utf-8"); (d/"audit.md").write_text(markdown(r),encoding="utf-8"); print(json.dumps({"plan_hash":r["plan_hash"],"nodes":len(r["plan"]["nodes"]),"risks":len(r["risk_notice"]),"dispatch":False}))
 else:
  q=dispatch(read(x.audit),x.confirmation,x.plan_hash); o=Path(x.output); o.parent.mkdir(parents=True,exist_ok=True); o.write_text(json.dumps(q,ensure_ascii=False,indent=2),encoding="utf-8"); print(json.dumps({"queue":str(o),"jobs":len(q["jobs"]),"provider_submission":False}))
if __name__=="__main__": main()
