"""Train lightweight word-pair association weights; this is not an LLM."""
import math, random, re
from .learning_memory import db
from . import dataset

STOP=set("и в во на с со к по о об а но или что это как для из у за не же ли бы the a an of to is are and".split())
ENDINGS=re.compile(r"(иями|ями|ами|ого|его|ому|ему|ыми|ими|ая|яя|ое|ее|ые|ие|ый|ий|ой|ов|ев|ам|ям|ах|ях|ом|ем|ы|и|а|я|у|ю|е|о|ь)$")
LR,L2,CLIP,EPOCHS=.25,.002,3.0,12

def tokens(text):
    """Return normalized words plus adjacent phrase features."""
    words=[]
    for t in re.findall(r"[a-zа-я0-9]+",str(text).lower().replace("ё","е")):
        if t not in STOP:
            s=ENDINGS.sub("",t)
            words.append(s if len(s)>=3 else t)
    words=list(dict.fromkeys(words))[:60]
    phrases=["bg:"+a+"_"+b for a,b in zip(words,words[1:])]
    return (words+phrases)[:119]

def _score(w,q,a):
    return sum(w.get((x,y),0.0) for x in q for y in a)/math.sqrt(len(q)*len(a)) if q and a else 0.0

def fit(examples):
    rng,w,loss=random.Random(42),{},0.0
    data=[(tokens(e["question"]+" "+e["context"]),tokens(e["answer"]),e["label"],.5 if e["source"]=="feedback" else 1.0) for e in sorted(examples,key=lambda e:e["id"])]
    answers=[a for _,a,l,_ in data if l>0]
    for _ in range(EPOCHS):
        total=n=0
        for q,a,label,strength in rng.sample(data,len(data)):
            pairs=[(a,1 if label>0 else 0)]
            if label>0:
                other=[x for x in answers if x!=a]
                pairs += [(x,0) for x in rng.sample(other,min(3,len(other)))]
            for ans,target in pairs:
                if not q or not ans: continue
                p=1/(1+math.exp(-max(-30,min(30,_score(w,q,ans)))))
                total-=math.log(max(p if target else 1-p,1e-9)); n+=1
                step=LR*strength*(target-p)/math.sqrt(len(q)*len(ans))
                for x in q:
                    for y in ans:
                        old=w.get((x,y),0.0); w[x,y]=max(-CLIP,min(CLIP,old*(1-LR*L2)+step))
        loss=total/max(n,1)
    return {k:v for k,v in w.items() if abs(v)>.01},loss

def concepts(examples):
    seen={}
    for e in examples:
        for t in tokens(e["question"]+" "+e["answer"]): seen[t]=seen.get(t,0)+1
    return {t:c for t,c in seen.items() if c>=2}

def load():
    with db() as run: return {(q,a):v for q,a,v in run("SELECT q,a,w FROM bl_weights").fetchall()}

def train():
    ex=dataset.all_examples()
    if not any(e["label"] > 0 for e in ex):
        raise ValueError("Добавьте хотя бы один положительный обучающий пример")
    w,loss=fit(ex); old=load(); c=len(concepts(ex))
    changed=sum(abs(w.get(k,0)-old.get(k,0))>1e-4 for k in set(w)|set(old))
    with db() as run:
        run("DELETE FROM bl_weights")
        if w:\n            for (q,a),v in w.items():\n                run("INSERT INTO bl_weights(q,a,w) VALUES(?,?,?)",(q,a,v))
        run("INSERT INTO bl_history(examples,concepts,params,changed,loss) VALUES(?,?,?,?,?)",(len(ex),c,len(w),changed,loss))
    return {"examples":len(ex),"concepts":c,"params":len(w),"changed":changed,"loss":round(loss,4)}

def rerank(question,candidates,text=lambda c:c,alpha=1.0):
    w,q,n=load(),tokens(question),max(len(candidates),1)
    ranked=sorted(enumerate(candidates),key=lambda p:-((n-p[0])/n+alpha*_score(w,q,tokens(text(p[1])))))
    return [c for _,c in ranked]
