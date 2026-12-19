"""Local premise retrieval and risk ranking for peer-review comments.

A high rank asks for verification. It cannot certify that a criticism is wrong.
"""
from collections import Counter, defaultdict
from math import log
import re

TOKEN = re.compile(r"[^\W_]+(?:[.-][^\W_]+)*",re.UNICODE)
STOP = set("""a an and any are as at authors author article be been being but by can could did do does done
for from had has have how if in into is it its may might more no not of on one or our paper research should
so some study than that the their them there these they this those to was we were what when where whether which
why will with would you your also work result results approach method model methods models proposed report
present include provide using use show explain discuss mention experiment experiments section table figure
detail details very only other much about most such all without lack missing unclear clear however please""".split())
ALIASES = {}
for group in ("report mention state specify describe provide present indicate", "compare comparison compared comparator",
              "accuracy performance scores score", "train trained training", "evaluate evaluation evaluated testing test",
              "data dataset datasets corpus corpora", "variance uncertainty deviation intervals interval",
              "parameter parameters hyperparameters hyperparameter", "samples participants subjects cohort",
              "ablation ablations", "results findings", "appendix supplement supplementary",
              "limitations limitation shortcomings", "runtime latency speed", "implementation code github"):
    for word in group.split():
        ALIASES[word]=group.split()[0]

ABSENT = re.compile(
    r"\b(?:no (?:\w+ ){0,2}(?:mention|details?|discussion|analysis|comparison|explanation|information|evidence|experiments?|evaluation|results?|description)|"
    r"lack(?:s|ing)?(?: of)?|missing|omitted?|omits?|absent|without|"
    r"(?:not|never|n['’]t|fails? to|failed to)\s+(?:(?:explicitly|clearly|ever|even|really|adequately)\s+)?"
    r"(?:address|discuss|show|provide|report|consider|specify|describe|state|mention|include|clarify|"
    r"explain|compare|give|evaluate|test|use|present|indicate|say|define|perform|detail|find|see|tell|cover)\w*)\b"
    r"|\b(?:does|do|did|is|are|was|have|has)n['’]t\s+(?:mention|describe|report|specify|provide|explain|include|discuss)"
    r"|\bno\s+(?!(?:longer|better|worse|significant|difference|doubt|need|improvement)\b)\w+",re.I)
QUESTION = re.compile(r"\b(?:how (?:many|much|is|are|do|does|did|was|were)|where (?:is|are|did)|"
                      r"what (?:is|are|was|were|kind|type|does|did)|which (?:data|model|method)|"
                      r"(?:it is |it's |remains )?unclear (?:how|what|if|whether|where)|"
                      r"(?:is|are|was|were|did|do|does) (?:the authors|the model|the data|they|there))\b",re.I)
FACT = re.compile(r"\b(?:the (?:paper|authors?|article|study|method|approach|model)|they|this (?:paper|work|study))"
                  r"\s+(?:only |just |also |actually |mainly |directly )?(?:use|assume|claim|argue|state|"
                  r"propose|train|compare|evaluate|consider|report|focus|adopt|test|assert|take|apply|show|"
                  r"introduce|present|rely|ignore|suggest|address|say|perform|make|conduct|build|treat|define)\w*\b",re.I)
LIMIT = re.compile(r"\b(?:only|solely|entirely|all|always|never|none|rather than|instead of|ignores?|assumes?|restricted to|limited to)\b",re.I)
SOFT = re.compile(r"\b(?:should|would|could|recommend|suggest|interesting|helpful|typo|grammar|rephrase|"
                  r"spelling|better|please|nice|further|additional|future work|prefer|more detailed|"
                  r"not (?:enough|sufficient|convincing|clear|well)|insufficient|adequately|sufficiently)\b",re.I)
LOC = re.compile(r"\b(?:section|table|fig(?:ure)?|equation|eq|appendix)\.?\s*(\d+(?:\.\d+)?|[A-Z])\b",re.I)
NUMBER = re.compile(r"(?<!\w)\d+(?:\.\d+)?%?(?!\w)")
NEG = re.compile(r"\b(?:no|never|not|without|neither|cannot|unable|lack\w*)\b",re.I)
CUT = re.compile(r"(?<=[!?;])\s+|(?<!fig\.)(?<!eq\.)(?<=\.)\s+(?=[A-Z])|\n+",re.I)


def words(text):
    for word in TOKEN.findall(text.casefold()):
        if word not in STOP and (len(word)>2 or word.isdigit()):
            yield ALIASES.get(word,word[:-1] if len(word)>4 and word.endswith("s") else word)


def premises(text):
    for clause in CUT.split(text):
        clause=clause.strip()
        if len(clause.split())<3:
            continue
        absent=ABSENT.search(clause)
        question=QUESTION.search(clause)
        fact=FACT.search(clause)
        mode="absence" if absent else "answer" if question else "attribution" if fact else "scope" if LIMIT.search(clause) else "other"
        focus=clause
        if absent:
            tail=clause[absent.end():].strip()
            focus=(absent.group()+" "+tail) if len(set(words(tail)))>=2 else clause
        yield mode,clause,focus


class Index:
    def __init__(self,lines):
        self.rows=[]
        self.postings=defaultdict(list)
        bibliography=False
        for i,line in enumerate(lines,1):
            if re.fullmatch(r"\s*#*\s*(?:references|bibliography)\s*",line,re.I):
                bibliography=True
            if re.match(r"^\s*#*\s*(?:appendix|appendices|supplement\w*)\b",line,re.I):
                bibliography=False
            if bibliography:
                continue
            for passage in CUT.split(line):
                passage=passage.strip()
                for offset in range(0,len(passage),420):
                    text=passage[offset:offset+480].strip()
                    terms=set(words(text))
                    if len(terms)<2:
                        continue
                    for term in terms:
                        self.postings[term].append(len(self.rows))
                    self.rows.append((i,text,terms))
        self.idf={k:1+log((len(self.rows)+1)/(len(ids)+1)) for k,ids in self.postings.items()}

    def lookup(self,focus):
        query=sorted(set(words(focus)))
        scores=Counter()
        for word in query:
            for j in self.postings.get(word,()):
                scores[j]+=self.idf[word]
        total=sum(self.idf.get(w,5) for w in query) or 1
        top=sorted(scores,key=lambda j:(-scores[j]/(1+len(self.rows[j][2])/60),j))[:2]
        return [dict(line=self.rows[j][0],quote=self.rows[j][1],coverage=round(scores[j]/total,4),
                     shared=len(self.rows[j][2].intersection(query))) for j in top]

    def check(self,text):
        items=[]
        for mode,clause,focus in premises(text):
            matches=self.lookup(focus)
            if not matches:
                continue
            first=matches[0]
            strength=first["coverage"]*min(1,first["shared"]/3)
            score={"absence":2.9,"answer":2.65,"attribution":2.0,"scope":1.45,"other":0.3}[mode]
            score+=1.8*strength if mode in ("absence","answer") else .45*strength
            score+=.55*bool(LIMIT.search(clause))+.3*bool(LOC.search(clause))
            score-=.85*bool(SOFT.search(clause))+.35*(len(clause.split())>55)
            if mode=="absence" and NEG.search(first["quote"]):
                score-=.65
            items.append(dict(kind=mode,premise=clause,evidence=matches,score=round(score,5)))
        return sorted(items,key=lambda x:-x["score"])


def rerank(item,probabilities):
    """NLI columns are contradiction, entailment and neutral. Never turn them into truth labels."""
    contradiction=max(p[0] for p in probabilities)
    support=max(p[1] for p in probabilities)
    return round(item["score"]+1.6*contradiction-1.3*support,5)


def infer(items,model_dir,device="cpu",batch=32,max_length=192):
    """Optional local inference. Only tokenizers, JSON configs and safetensors are read."""
    import os
    from pathlib import Path
    os.environ["HF_HUB_OFFLINE"]="1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"]="1"
    root=Path(model_dir).resolve()
    if not (root/"model.safetensors").is_file() or not (root/"tokenizer.json").is_file():
        raise ValueError("Provide a local DeBERTa NLI directory with tokenizer.json and model.safetensors")
    try:
        import torch
        from transformers import DebertaV2ForSequenceClassification, PreTrainedTokenizerFast
    except ImportError as exc:
        raise ValueError("Local NLI requires PyTorch and Transformers") from exc
    tokenizer=PreTrainedTokenizerFast(tokenizer_file=str(root/"tokenizer.json"),pad_token="[PAD]",
                                     sep_token="[SEP]",cls_token="[CLS]",unk_token="[UNK]")
    model=DebertaV2ForSequenceClassification.from_pretrained(str(root),local_files_only=True,
                                                            use_safetensors=True).eval()
    if [str(model.config.id2label.get(i)).lower() for i in range(3)]!=["contradiction","entailment","neutral"]:
        raise ValueError("Unexpected NLI label mapping")
    if device=="cuda":
        model.half()
    model.to(device)
    # Restore passage identities after length bucketing.
    pairs=[(i,j,ev["quote"],item["premise"]) for i,item in enumerate(items)
           if item.get("check_all") or item["score"]>=1.3 for j,ev in enumerate(item["evidence"])]
    pairs.sort(key=lambda x:len(x[2])+len(x[3]))
    predictions=defaultdict(list)
    with torch.inference_mode():
        for start in range(0,len(pairs),batch):
            block=pairs[start:start+batch]
            tokens=tokenizer([p for _,_,p,_ in block],[h for _,_,_,h in block],padding=True,
                             truncation=True,max_length=max_length,return_tensors="pt")
            prob=model(**tokens.to(device)).logits.float().softmax(-1)
            if not torch.isfinite(prob).all():
                raise ValueError("Nonfinite entailment scores")
            for (i,j,_,_),values in zip(block,prob.cpu().tolist(),strict=True):
                predictions[i].append((j,values))
    for i,indexed in predictions.items():
        p=[v for _,v in sorted(indexed)]
        if items[i].get("check_all"):
            for ev,values in zip(items[i]["evidence"],p,strict=True):
                ev.update(contradiction=round(values[0],5),entailment=round(values[1],5))
        items[i]["nli_score"]=rerank(items[i],p)
        items[i]["max_contradiction"]=round(max(v[0] for v in p),5)
        items[i]["max_entailment"]=round(max(v[1] for v in p),5)


def shortlist(rows,limit,*,neural=False):
    if type(limit) is not int or limit<0:
        raise ValueError("Specify a nonnegative review budget")
    def order(row):
        score=row.get("nli_score",row["score"]) if neural else row["score"]
        return -score,row["uid"]
    return sorted((r for r in rows if r["score"]>=1.3),key=order)[:limit]

# Separate asserted omissions from editorial requests and quotations of the paper.
DIRECT = re.compile(r"\b(?:not|never|n't|n’t|fail(?:ed|s)? to)\s+(?:(?:even|explicitly|clearly|really)\s+)?"
                    r"(?:mention|discuss|specify|describe|provide|explain|include|report|give|show|"
                    r"state|clarify|define|consider|evaluate|compare|test|address|indicate|say|see|find)\w*"
                    r"|\bno (?:mention|information|description|discussion|explanation|details?|comparison|analysis|results?|experiments?)"
                    r"|\b(?:is|are|was|were) (?:missing|absent|omitted|not (?:given|included|reported|described|mentioned|discussed|provided))\b",re.I)
UNCLEAR = re.compile(r"\b(?:unclear|not clear|cannot find|could not find|couldn't find|wonder (?:how|if)|"
                     r"not sure (?:how|what|whether|if)|not understand|hard to understand)\b",re.I)
ADVICE = re.compile(r"\b(?:should|would be|recommend|suggest|future work|please|typo|rephrase|"
                    r"needs? to|better to|consider adding|additional|clarification|grammar|more detail)\b",re.I)
ATTRIBUTED = re.compile(r"\b(?:authors?|they|paper|manuscript|study|work|article|model|method|approach)\b",re.I)


def focus_score(item,neural=False):
    """Prefer testable assertions over generic criticism or duplicated manuscript text."""
    text=item["premise"]
    if not item["evidence"]:
        return -10
    ev=item["evidence"][0]
    direct=bool(DIRECT.search(text))
    score=item["score"]*.45+2.3*direct+1.35*bool(UNCLEAR.search(text))
    score+=.8*bool(ATTRIBUTED.search(text))+.75*bool(FACT.search(text))
    score+=.45*bool(LIMIT.search(text))
    score-=1.1*bool(ADVICE.search(text))+.9*bool(re.search(r"\b(?:line|lines|l)\s*\.?\s*\d+",text,re.I))
    score-=1.6*bool(re.search(r'["“].{30,}["”]',text))
    score-=1.3*(text.casefold() in ev["quote"].casefold())
    if item["kind"]=="absence" and not direct:
        score-=.8
    if item["kind"]=="answer" and text.endswith("?"):
        score+=.65
    if neural:
        score+=item.get("nli_score",item["score"])-item["score"]
    return round(score,5)


def rank(items,limit,neural=False):
    if type(limit) is not int or limit<0:
        raise ValueError("Expected nonnegative review budget")
    ordered=sorted(((focus_score(r,neural),r) for r in items if r["evidence"]),
                   key=lambda pair:(-pair[0],pair[1]["uid"]))
    return [dict(row,risk=score) for score,row in ordered[:limit] if score>=1.3]


def balanced(items,limit,neural=False):
    """Proportionally apportion a common budget across documents by largest remainders."""
    if type(limit) is not int or limit<0:
        raise ValueError("Expected nonnegative review budget")
    papers=defaultdict(list)
    for row in items:
        papers[row["paper"]].append(row)
    slots=min(limit,len(items))
    quotas={k:divmod(slots*len(v),len(items)) for k,v in papers.items()}
    extra=slots-sum(v[0] for v in quotas.values())
    winners=set(sorted(quotas,key=lambda k:(-quotas[k][1],k))[:extra])
    picked=[]
    for key,group in sorted(papers.items()):
        picked.extend(rank(group,quotas[key][0]+int(key in winners),neural))
    return sorted(picked,key=lambda row:(-row["risk"],row["uid"]))


def evaluate(documents,limit,model_dir=None,device="cpu",strategy="balanced"):
    """Analyze a collection of local papers. Never inspect labels or reviewer identities."""
    from grounding import allocate,packet
    if strategy not in ("balanced","grounded","paired"):
        raise ValueError("Unknown verification strategy")
    if type(limit) is not int or limit<0:
        raise ValueError("Expected nonnegative review budget")
    rows=[]
    seen=set()
    papers=set()
    for doc in documents:
        if not isinstance(doc,dict) or not isinstance(doc.get("paper"),str) or not doc["paper"].strip():
            raise ValueError("Expected a paper identifier")
        if doc["paper"] in papers:
            raise ValueError("Use one document per paper identifier")
        papers.add(doc["paper"])
        lines=doc.get("lines")
        if not isinstance(lines,list) or not all(isinstance(x,str) for x in lines):
            raise ValueError("Expected a list of manuscript lines")
        comments=doc.get("comments")
        if not isinstance(comments,dict):
            raise ValueError("Expected a map of comment identifiers to text")
        if strategy=="paired":
            if not model_dir or len(lines)!=1 or not lines[0].strip():
                raise ValueError("Paired mode needs a local NLI model and one supplied evidence passage per record")
        else:
            index=Index(lines)
        for uid,text in comments.items():
            if not isinstance(uid,str) or not uid.strip() or uid in seen or not isinstance(text,str):
                raise ValueError("Expected unique nonempty comment IDs and string text")
            seen.add(uid)
            if strategy=="paired":
                if not text.strip():
                    raise ValueError("Expected a nonempty claim for paired mode")
                rows.append(dict(uid=uid,paper=doc["paper"],kind="paired",premise=text,score=0,
                                 check_all=True,evidence=[dict(line=1,quote=lines[0])]))
                continue
            if strategy=="grounded":
                rows.append(packet(index,uid,doc["paper"],text))
                continue
            items=index.check(text)
            if items:
                item=items[0]
            else:
                item=dict(score=-10,kind="none",premise="",evidence=[])
            rows.append(dict(uid=uid,paper=doc["paper"],**item))
    if strategy=="paired":
        if rows and limit:
            infer(rows,model_dir,device,batch=12,max_length=512)
        for row in rows:
            row.pop("check_all")
            row.pop("nli_score",None)
            row.pop("score")
            row["risk"]=row.get("max_contradiction",0)
        chosen=sorted(rows,key=lambda r:(-r["risk"],r["uid"]))[:limit]
        unmatched=0
    elif strategy=="grounded":
        items=[item for row in rows for item in row["packet"]]
        if model_dir and items and limit:
            infer(items,model_dir,device)
        chosen=allocate(rows,limit,bool(model_dir))
        unmatched=sum(not x["packet"] for x in rows)
    else:
        if model_dir and rows:
            infer(rows,model_dir,device)
        chosen=balanced(rows,limit,bool(model_dir))
        unmatched=sum(not x["evidence"] for x in rows)
    return dict(considered=len(rows),papers=len(papers),limit=limit,selected=chosen,
                deferred=len(rows)-len(chosen),unmatched=unmatched,strategy=strategy,
                mode="nli" if model_dir else "local",decision="manual verification required")


def commands(sub):
    from pathlib import Path
    for cmd in ("semantic","semantic_batch"):
        parser=sub.add_parser(cmd,help="Rank factual premises for verification, without assigning verdicts")
        parser.add_argument("--strategy",choices=("balanced","grounded","paired") if cmd=="semantic_batch" else ("balanced","grounded"),default="balanced",
                            help="Use grounded to compare multiple clauses and pool remaining checks")
        parser.add_argument("--limit",type=int,default=10)
        parser.add_argument("--model",type=Path,help="Optional local DeBERTa NLI directory")
        parser.add_argument("--device",choices=("cpu","cuda"),default="cpu")
        if cmd=="semantic_batch":
            parser.add_argument("--input",type=Path,required=True,help="Local JSONL, one paper per line")
