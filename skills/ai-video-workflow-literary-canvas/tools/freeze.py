import argparse,hashlib,io,json,subprocess,tarfile
from pathlib import Path

ORIGINAL_COMMIT="21953b70a26c57596e32c225f4042f9758269b19"
ALLOWED=("skills/ai-video-workflow-literary-canvas/",".agents/skills/ai-video-workflow-literary-canvas/","runs/literary-canvas/")
ALLOWED_EXACT=(".github/workflows/literary-canvas-ci.yml",)
def run(repo,*args,binary=False):
 p=subprocess.run(["git",*args],cwd=repo,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
 if p.returncode: raise RuntimeError(p.stderr.decode("utf-8","replace"))
 return p.stdout if binary else p.stdout.decode()
def inventory(repo):
 data=run(repo,"archive","--format=tar",ORIGINAL_COMMIT,binary=True); files={}
 with tarfile.open(fileobj=io.BytesIO(data),mode="r:") as tf:
  for m in tf.getmembers():
   if m.isfile():
    b=tf.extractfile(m).read(); files[m.name]={"sha256":hashlib.sha256(b).hexdigest(),"size":len(b)}
 return files
def verify(repo,manifest):
 expected=manifest["files"]; checked=modified=deleted=unexpected=0
 for name,record in expected.items():
  p=Path(repo)/name
  if not p.exists(): deleted+=1; continue
  if not p.is_file(): modified+=1; continue
  checked+=1; b=p.read_bytes()
  if len(b)!=record["size"] or hashlib.sha256(b).hexdigest()!=record["sha256"]: modified+=1
 tracked=set(filter(None,run(repo,"ls-files","-z").split("\0")))
 untracked=set(filter(None,run(repo,"ls-files","--others","--exclude-standard","-z").split("\0")))
 for name in (tracked|untracked)-set(expected):
  if not (name in ALLOWED_EXACT or any(name.startswith(x) for x in ALLOWED)): unexpected+=1
 status=run(repo,"status","--porcelain","--untracked-files=all").splitlines()
 dirty=[x for x in status if x[3:] and x[3:] not in ALLOWED_EXACT and not any(x[3:].startswith(a) for a in ALLOWED)]
 return {"original_commit":ORIGINAL_COMMIT,"checked":checked,"modified":modified,"deleted":deleted,"unexpected_added":unexpected,"original_paths_git_clean":not dirty,"original_dirty_status":dirty,"git_status":status,"passed":checked==len(expected) and modified==deleted==unexpected==0 and not dirty}
def main():
 p=argparse.ArgumentParser(); p.add_argument("--repo",default="."); p.add_argument("--output",default="runs/literary-canvas/freeze-manifest.json"); p.add_argument("--verify",action="store_true"); a=p.parse_args()
 repo=Path(a.repo).resolve(); out=repo/a.output
 if not out.exists():
  out.parent.mkdir(parents=True,exist_ok=True); m={"schema_version":"literary-canvas-freeze/1.0","original_commit":ORIGINAL_COMMIT,"files":inventory(repo)}
  out.write_text(json.dumps(m,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
 m=json.loads(out.read_text(encoding="utf-8")); result=verify(repo,m); result["manifest_sha256"]=hashlib.sha256(out.read_bytes()).hexdigest(); result["manifest_path"]=str(out.relative_to(repo))
 print(json.dumps(result,ensure_ascii=False,indent=2))
 if a.verify and not result["passed"]: raise SystemExit(1)
if __name__=="__main__": main()
