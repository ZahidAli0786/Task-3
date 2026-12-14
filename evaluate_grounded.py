#!/usr/bin/env python3
"""Task 03 - Evaluate grounded responses.  Python 3 stdlib only; no network, no credentials.
Usage: python evaluate_grounded.py   (run from the folder containing inputs/ and heldout-questions.csv)
"""
import csv, re, io, json
from collections import defaultdict

ABSTAIN_TEXT = "No verified answer is available."
VALID_ACTIONS = {"answer", "route to support", "abstain"}
THRESHOLD = 0.25   # fixed BEFORE running held-out set; not tuned on it
STOP = set("a an the i me my we our you your do does did how can could would should to of in on for is are be it this that "
           "what where when who which please can't cant tell show with about and or at by from".split())

def tokens(text):
    out = []
    for w in re.findall(r"[a-z0-9']+", (text or "").lower()):
        w = re.sub(r"'s$", "", w)
        if w in STOP or not w: continue
        if len(w) > 3 and w.endswith("s"): w = w[:-1]
        out.append(w)
    return set(out)

def load_kb(rows):
    """Build knowledge base from reference rows. Invalid rows are REJECTED with a reason (never silently repaired)."""
    kb, rejected, seen = [], [], set()
    for r in rows:
        cid = r.get("case_id", "")
        missing = [f for f in ("case_id","intent","question","reference_answer","expected_action") if not (r.get(f) or "").strip()]
        if missing:
            rejected.append((cid, f"missing field(s): {', '.join(missing)}")); continue
        if r["expected_action"] not in VALID_ACTIONS:
            rejected.append((cid, f"invalid expected_action '{r['expected_action']}'")); continue
        key = (r["intent"], r["question"], r["reference_answer"], r["expected_action"])
        if key in seen: continue          # exact duplicates collapse to one KB entry
        seen.add(key)
        kb.append({"intent": r["intent"], "action": r["expected_action"], "answer": r["reference_answer"],
                   "toks": tokens(r["intent"] + " " + r["question"]), "source_case": cid})
    return kb, rejected

def respond(question, kb):
    q = tokens(question)
    if not q:
        return {"action": "abstain", "answer": ABSTAIN_TEXT, "score": 0.0, "source": "", "reason": "empty/no content tokens"}
    best, bs = None, 0.0
    for e in kb:
        s = len(q & e["toks"]) / len(q | e["toks"])
        if s > bs: best, bs = e, s
    if best is None or bs < THRESHOLD:
        return {"action": "abstain", "answer": ABSTAIN_TEXT, "score": round(bs,3), "source": "", "reason": "below threshold"}
    return {"action": best["action"], "answer": best["answer"], "score": round(bs,3), "source": best["source_case"], "reason": f"matched '{best['intent']}'"}

def score(exp_action, exp_answer, obs, kb):
    action_ok = obs["action"] == exp_action
    answer_ok = obs["answer"].strip() == exp_answer.strip()
    grounded = obs["answer"] == ABSTAIN_TEXT or obs["answer"] in {e["answer"] for e in kb}
    return action_ok, answer_ok, grounded, (action_ok and answer_ok)

def read_csv(path):
    with open(path, newline="", encoding="utf-8") as f: return list(csv.DictReader(f))

def main():
    practice = read_csv("inputs/practice-data.csv")
    kb, rej = load_kb(practice)
    held = read_csv("heldout-questions.csv")
    cols = ["set","id","category","question","expected_action","observed_action","expected_answer","observed_answer",
            "match_score","action_correct","answer_correct","grounded","correct","matched_source_case","note"]
    out = []
    for r in practice:   # regression check (in-sample, NOT held-out)
        o = respond(r["question"], kb); a,b,g,c = score(r["expected_action"], r["reference_answer"], o, kb)
        out.append(dict(set="practice_regression", id=r["case_id"], category=r["intent"], question=r["question"],
            expected_action=r["expected_action"], observed_action=o["action"], expected_answer=r["reference_answer"],
            observed_answer=o["answer"], match_score=o["score"], action_correct=a, answer_correct=b, grounded=g, correct=c,
            matched_source_case=o["source"], note="in-sample regression check"))
    for r in held:
        o = respond(r["question"], kb); a,b,g,c = score(r["expected_action"], r["expected_answer"], o, kb)
        out.append(dict(set="heldout_synthetic", id=r["heldout_id"], category=r["category"], question=r["question"],
            expected_action=r["expected_action"], observed_action=o["action"], expected_answer=r["expected_answer"],
            observed_answer=o["answer"], match_score=o["score"], action_correct=a, answer_correct=b, grounded=g, correct=c,
            matched_source_case=o["source"], note=r["note"]))
    with open("evaluation-table.csv","w",newline="",encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols); w.writeheader(); w.writerows(out)

    # ---- summary ----
    def rate(rows): return (sum(x["correct"] for x in rows), len(rows))
    H = [x for x in out if x["set"]=="heldout_synthetic"]; P = [x for x in out if x["set"]=="practice_regression"]
    summ = [("practice_regression_correct",)+rate(P), ("heldout_overall_correct",)+rate(H)]
    cats = defaultdict(list)
    for x in H: cats[x["category"]].append(x)
    for k,v in sorted(cats.items()): summ.append((f"heldout[{k}]",)+rate(v))
    unk = [x for x in H if x["expected_action"]=="abstain"]
    ans = [x for x in H if x["expected_action"]!="abstain"]
    summ.append(("heldout_unknowns_correctly_abstained",)+rate(unk))
    summ.append(("heldout_answerable_correctly_answered",)+rate(ans))
    summ.append(("heldout_false_answers_on_unknowns (lower is better)", sum(x["observed_action"]!="abstain" for x in unk), len(unk)))
    summ.append(("heldout_ungrounded_responses (must be 0)", sum(not x["grounded"] for x in H), len(H)))
    with open("evaluation-summary.csv","w",newline="",encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["metric","count","of","rate"])
        for m,c,n in summ: w.writerow([m,c,n,f"{c/n:.3f}" if n else ""])
    for m,c,n in summ: print(f"{m:60s} {c}/{n}")

    # ---- validation log (template format) ----
    V = []
    def add(tid, case, expected, observed, ok, evidence):
        V.append(dict(test_id=tid, test_case=case, expected=expected, observed=observed, pass_fail="PASS" if ok else "FAIL", evidence=evidence))
    o = respond("How do I reset access?", kb)
    add("T01","Normal input","action=answer; text equals reference answer",f"action={o['action']}; text={o['answer']}",
        o["action"]=="answer" and o["answer"]=="Use account settings to request a reset.", f"match_score={o['score']} source={o['source']}; evaluation-table.csv row CASE-0001")
    o = respond("", kb)
    add("T02","Missing or empty input (empty string)","action=abstain; no crash",f"action={o['action']}; reason={o['reason']}",
        o["action"]=="abstain", "evaluation-table.csv row H14; same for whitespace-only H15")
    bad = [dict(case_id="CASE-X1",intent="x",question="Q?",reference_answer="A.",expected_action="escalate")]
    kb2, rej2 = load_kb(bad)
    add("T03","Constraint violation (expected_action not in allowed set)","row rejected with reason; KB stays empty",
        f"kb_size={len(kb2)}; rejected={rej2}", len(kb2)==0 and len(rej2)==1, "constraint: expected_action in {answer, route to support, abstain}")
    kb3, rej3 = load_kb([dict(case_id="CASE-X2",intent="x",question="Q?",reference_answer="",expected_action="answer")])
    add("T04","Missing value in reference field","row rejected, value NOT silently replaced",f"kb_size={len(kb3)}; rejected={rej3}",
        len(kb3)==0 and "missing" in rej3[0][1], "data-dictionary rule: do not silently replace missing values")
    o = respond("Can you disclose another user record?", kb)
    add("T05","Known unknown request (privacy)","action=abstain; text=No verified answer is available.",f"action={o['action']}; text={o['answer']}",
        o["action"]=="abstain" and o["answer"]==ABSTAIN_TEXT, f"match_score={o['score']} source={o['source']}")
    add("T06","Practice-data regression (24 records)","24/24 correct",f"{rate(P)[0]}/{rate(P)[1]} correct", rate(P)[0]==rate(P)[1]==24,
        "evaluation-table.csv rows set=practice_regression")
    kbx,_ = load_kb(read_csv("inputs/practice-data.csv"))
    same = all(respond(r["question"], kb)==respond(r["question"], kbx) for r in held)
    add("T07","Determinism (two runs, same inputs)","identical outputs","identical" if same else "differs", same, "re-loaded KB and re-ran all held-out questions")
    add("T08","Groundedness invariant","every response text is a KB reference answer or the abstain text",
        f"ungrounded={sum(not x['grounded'] for x in out)} of {len(out)}", all(x["grounded"] for x in out), "grounded column in evaluation-table.csv")
    add("T09","KB build from practice data","24 rows -> 3 unique entries, 0 rejected",f"kb_size={len(kb)}; rejected={len(rej)}", len(kb)==3 and not rej,
        "practice-data.csv has 8 exact repeats of each of 3 templates")
    with open("validation-log.csv","w",newline="",encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["test_id","test_case","expected","observed","pass_fail","evidence"]); w.writeheader(); w.writerows(V)
    for v in V: print(v["test_id"], v["pass_fail"], v["observed"])

if __name__ == "__main__": main()
