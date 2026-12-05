"""Authorize exactly one planned Batch 002 attempt. Fail closed."""
import json
import os
from datetime import datetime, date
from zoneinfo import ZoneInfo
from urllib.request import Request, urlopen

ET = ZoneInfo("America/New_York")
NOT_BEFORE = date(2026, 12, 5)
MIB = 1024**2
REPOSITORY_ARTIFACT_CAP = 450*MIB
BATCH_CAP = 250*MIB

def decision(now, current_run, run_number, attempt, runs, artifacts):
    if now.astimezone(ET).date() < NOT_BEFORE:
        return False, "Batch 002 is not authorized before December 5 ET"
    if attempt != 1:
        return False, "Automatic repeat attempts disabled; review prior batch first"
    for run in runs:
        if int(run["id"]) == current_run or run["head_branch"] != "main":
            continue
        created = datetime.fromisoformat(run["created_at"].replace("Z","+00:00"))
        if int(run["run_number"]) < run_number and created.astimezone(ET).date() >= NOT_BEFORE:
            return False, "Earlier Batch 002 attempt exists; review before authorizing another"
    retained = sum(int(a["size_in_bytes"]) for a in artifacts if not a["expired"])
    if retained + BATCH_CAP > REPOSITORY_ARTIFACT_CAP:
        return False, "Conservative repository artifact storage ceiling would be exceeded"
    return True, "One models-first attempt authorized; 250 MiB transfer cap"

def get(path):
    url="https://api.github.com/repos/"+os.environ["GITHUB_REPOSITORY"]+path
    req=Request(url, headers={"Authorization":"Bearer "+os.environ["GH_TOKEN"],
        "Accept":"application/vnd.github+json","User-Agent":"DragonDefenseAssetIntake/0.7"})
    with urlopen(req,timeout=30) as r:
        payload=json.load(r)
    key="workflow_runs" if "workflow_runs" in payload else "artifacts"
    rows=payload[key]
    if payload["total_count"]>len(rows):
        raise ValueError("Incomplete history; refusing to acquire")
    return rows

def main():
    allowed, reason = False, "Guard failed closed"
    try:
        if os.environ["GITHUB_REPOSITORY"]!="erin6374/dragon-defense-assets" or os.environ["GITHUB_REF"]!="refs/heads/main":
            raise ValueError("Unauthorized repository or branch")
        allowed,reason=decision(datetime.now(ET),int(os.environ["GITHUB_RUN_ID"]),
            int(os.environ["GITHUB_RUN_NUMBER"]),int(os.environ["GITHUB_RUN_ATTEMPT"]),
            get("/actions/workflows/acquire.yml/runs?per_page=100"),
            get("/actions/artifacts?per_page=100"))
    except Exception as exc:
        reason="Guard refused: "+type(exc).__name__
    print(reason)
    with open(os.environ["GITHUB_OUTPUT"],"a",encoding="utf-8") as out:
        out.write("allowed="+str(allowed).lower()+"\n")

if __name__=="__main__":
    main()
