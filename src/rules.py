"""Evaluate untrusted regex in a killable child process, never in HTTP threads."""
import json
import re
import subprocess
import sys
from itertools import islice
from pathlib import Path

FIELDS = {"all", "title", "description", "company", "department", "location"}


def evaluate(jobs, rules, mode="all"):
    if not isinstance(rules, list) or len(rules) > 20 or mode not in {"all", "any"}:
        raise ValueError("规则最多20条，组合方式为 all 或 any")
    for rule in rules:
        if not isinstance(rule, dict) or rule.get("field") not in FIELDS or rule.get("kind") not in {"include", "exclude"}:
            raise ValueError("规则字段或匹配方式无效")
        pattern = rule.get("pattern", "")
        if not isinstance(pattern, str) or not pattern or len(pattern) > 500:
            raise ValueError("正则长度应为1至500字符")
    if not rules:
        return {"jobs": [{**job, "evidence": []} for job in jobs], "rejected": [], "total": len(jobs)}
    try:
        result = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--worker"], input=json.dumps({"jobs": jobs, "rules": rules, "mode": mode}), text=True, encoding="utf-8", capture_output=True, timeout=3)
    except subprocess.TimeoutExpired:
        raise ValueError("正则执行超过3秒，请简化表达式") from None
    if result.returncode:
        raise ValueError("正则执行失败")
    output = json.loads(result.stdout)
    if "error" in output:
        raise ValueError(output["error"])
    return output


def worker(payload):
    compiled = []
    for rule in payload["rules"]:
        try:
            compiled.append((rule, re.compile(rule["pattern"], (re.I if rule.get("ignore_case", True) else 0) | (re.M if rule.get("multiline") else 0))))
        except re.error as exc:
            return {"error": f"正则语法错误：{exc}"}
    accepted, rejected = [], []
    for job in payload["jobs"]:
        includes, exclusions, evidence, keyword_matches = [], [], [], []
        for index,(rule, regex) in enumerate(compiled):
            text = "\n".join(str(job.get(f, "")) for f in sorted(FIELDS - {"all"})) if rule["field"] == "all" else str(job.get(rule["field"], ""))
            match = regex.search(text)
            (includes if rule["kind"] == "include" else exclusions).append(bool(match))
            evidence.append({"field": rule["field"], "kind": rule["kind"], "pattern": rule["pattern"], "matched": bool(match), "snippet": text[max(0, match.start()-30):match.end()+50][:200] if match else ""})
            if rule['kind']=='include' and rule['field'] in {'all','title','description'}:
                for field in ['title','description'] if rule['field']=='all' else [rule['field']]:
                    field_text=str(job.get(field,'') or '')
                    found={}
                    for hit in islice(regex.finditer(field_text),32):
                        if hit.end()==hit.start():continue
                        term=hit.group()[:120]
                        found.setdefault(term.casefold(),{'field':field,'text':term,'rule_index':index,'exact':hit.start()==0 and hit.end()==len(field_text)})
                    keyword_matches.extend(found.values())
        ok = (not includes or (all(includes) if payload["mode"] == "all" else any(includes))) and not any(exclusions)
        job = {**job, "evidence": evidence, 'keyword_matches':keyword_matches}
        (accepted if ok else rejected).append(job)
    return {"jobs": accepted, "rejected": rejected, "total": len(payload["jobs"])}


if __name__ == "__main__":
    print(json.dumps(worker(json.load(sys.stdin)), ensure_ascii=True))
