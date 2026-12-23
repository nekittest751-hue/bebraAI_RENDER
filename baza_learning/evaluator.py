"""Heuristic evaluation; scores are diagnostics, not proof of factual accuracy."""
from . import dataset,trainer

def similarity(a,b):
    x,y=set(trainer.tokens(a)),set(trainer.tokens(b))
    return len(x&y)/len(x|y) if x|y else 0.0

def _accuracy(w,test,answers):
    if not test or len(answers)<2: return None
    hit=0
    for e in test:
        q=trainer.tokens(e["question"]+" "+e["context"]); own=trainer._score(w,q,trainer.tokens(e["answer"]))
        hit+=all(own>trainer._score(w,q,trainer.tokens(a)) for a in answers if a!=e["answer"])
    return round(hit/len(test),3)

def contradictions(examples):
    groups,found={},[]
    for e in examples: groups.setdefault((frozenset(trainer.tokens(e["question"])),e["context"]),[]).append(e)
    neg={"не","нет","not","no"}
    for group in groups.values():
        for i,a in enumerate(group):
            for b in group[i+1:]:
                same=a["answer"].lower()==b["answer"].lower()
                flip=bool(neg&set(a["answer"].lower().split()))!=bool(neg&set(b["answer"].lower().split()))
                if (same and a["label"]!=b["label"]) or (a["label"]==b["label"]==1 and (flip or similarity(a["answer"],b["answer"])<.2)):
                    found.append({"ids":[a["id"],b["id"]],"question":a["question"]})
    return found[:50]

def evaluate():
    ex=dataset.all_examples(); pos=[e for e in ex if e["label"]>0]; answers=list({e["answer"] for e in pos})
    hold=[e for e in pos if e["id"]%5==0]; held={e["id"] for e in hold}
    w_hold=trainer.fit([e for e in ex if e["id"] not in held])[0] if hold else {}
    return {"train_accuracy":_accuracy(trainer.load(),pos,answers),"holdout_accuracy":_accuracy(w_hold,hold,answers),"contradictions":contradictions(ex)}

def review_similar(threshold=0.45, limit=100):
    """Find lexically similar questions for human review; never auto-delete."""
    examples=dataset.all_examples()
    prepared=[]
    for item in examples:
        words=set(trainer.tokens(item["question"]+" "+item["context"]))
        if words:
            prepared.append((item,words))
    found=[]
    for i,(left,lwords) in enumerate(prepared):
        for right,rwords in prepared[i+1:]:
            union=lwords|rwords
            score=len(lwords&rwords)/len(union) if union else 0.0
            if score < threshold:
                continue
            answer_similarity=similarity(left["answer"],right["answer"])
            found.append({
                "ids":[left["id"],right["id"]],
                "questions":[left["question"],right["question"]],
                "answers":[left["answer"],right["answer"]],
                "labels":[left["label"],right["label"]],
                "score":round(score,3),
                "answer_similarity":round(answer_similarity,3),
                "possible_conflict":left["label"]==right["label"]==1 and answer_similarity<0.2
            })
    found.sort(key=lambda x:(x["possible_conflict"],x["score"]),reverse=True)
    return found[:max(1,min(int(limit),200))]
