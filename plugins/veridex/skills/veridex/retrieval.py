"""Paper-local retrieval. Retrieval scores never establish truth."""
import re
from collections import Counter, defaultdict
from math import log
from premise_search import Search
from semantic import ABSENT, CUT, words

GROUPS = [
    "uncertainty variance deviation bootstrapping bootstrap confidence stderr",
    "baseline comparator benchmark sota competing comparison",
    "runtime inference latency throughput efficiency timing",
    "ablation removal contribution dropping excluding",
    "cohort sample respondents participants recruitment subjects",
    "dataset corpus benchmark data",
    "limitations caveats weaknesses threats validity",
    "hyperparameter tuning optimizer optimisation epochs learning",
    "reproduction reproducibility seed repository implementation code",
    "significance statistical p-value hypothesis",
]
SYN = defaultdict(set)
for group in GROUPS:
    tokens = set(words(group))
    for token in tokens:
        SYN[token].update(tokens)
REF = re.compile(r"\b(table|fig(?:ure)?|appendix|section|eq(?:uation)?)\.?\s+([ivxlcdm]+|\d+(?:\.\d+)*[a-z]?|[a-z])\b", re.I)
BIB = re.compile(r"^\s*#*\s*(?:\d+\.?\s*)?(references|bibliography)\s*$", re.I)
HEADING = re.compile(r"^\s*(?:#+\s+|(?:[IVX]+|\d+(?:\.\d+)*)\.?\s+[A-Z]|(?:appendix|supplement|methods|results|discussion|limitations|conclusions?)\b)", re.I)
NUM = re.compile(r"(?<!\w)\d+(?:\.\d+)?%?")
SPLIT = re.compile(r"\s+(?:but|whereas|yet|although|and\s+(?=(?:the authors|they|it|there|the paper|we)\b))\s*",re.I)


CONCEPTS = {k:re.compile(pattern,re.I) for k,pattern in {
    "experiment":r"\b(?:experiment|trial|ablation|evaluation|validation)s?\b",
    "baseline":r"\b(?:baseline|comparator|control group)s?\b",
    "data":r"\b(?:dataset|corpus|cohort|benchmark)s?\b",
    "metric":r"\b(?:accuracy|precision|recall|F1|AUC|CER|WER|latency|sensitivity)\b",
    "uncertainty":r"\b(?:interval|CI|variance|bootstrap|uncertainty|standard error)\b",
    "limitation":r"\b(?:limitations?|caveats?|threats to validity)\b",
    "reproduction":r"\b(?:code|seeds?|reproduc\w+|hyperparameters?|repository)\b",
    "prior work":r"\b(?:prior|previous|related work|novel|first)\b"
}.items()}


def clauses(text):
    # Preserve literal spans. Don't manufacture the subject of a dependent clause.
    for part in CUT.split(text):
        for fragment in SPLIT.split(part):
            fragment = fragment.strip()
            if fragment:
                yield fragment


def refs(text):
    for m in REF.finditer(text):
        yield (m[1].lower()[:2], m[2].lower())


class Graph:
    def __init__(self, lines, encoder=None):
        self.lines = lines
        self.index = Search(lines)
        self.cache = {}
        self.fuzzy = {}
        self.edges = defaultdict(dict)
        self.references = defaultdict(list)
        self.sections = {}
        self.bags = {}
        self.postings = defaultdict(list)
        self.citations = []
        self.entities = defaultdict(list)
        self.encoder = encoder
        header = None
        bibliography = False
        entries = {}
        mentions = []
        targets = defaultdict(list)
        for i, line in enumerate(lines,1):
            if BIB.match(line):
                bibliography = True
            if re.match(r"^\s*#*\s*(appendix|supplement)",line,re.I):
                bibliography = False
            if bibliography:
                m = re.match(r"^\s*(?:\[(\d+)\]|(\d+)\.)\s+",line)
                if m:
                    entries.setdefault(m[1] or m[2],[]).append(i)
                continue
            if len(line)<100 and HEADING.match(line):
                header = i
            if header:
                self.sections[i] = header
            for m in re.finditer(r"\[(\d{1,4}(?:,\s*\d{1,4})*)\]",line):
                mentions.extend((i,k.strip()) for k in m[1].split(","))
            for ref in refs(line):
                self.references[ref].append(i)
                if REF.match(line.strip().lstrip("# ")):
                    targets[ref].append(i)
            for kind,pattern in CONCEPTS.items():
                if pattern.search(line):
                    self.entities[kind].append(i)
            bag = Counter(words(line))
            self.bags[i] = bag
            for w in bag:
                self.postings[w].append(i)
        for ref, ids in self.references.items():
            for i in ids:
                for target in targets[ref][:4]:
                    if target!=i:
                        self.edges[i][target] = "reference"
                        self.edges[target][i] = "mention"
                if i in targets[ref] and ref[0] in ("ta","fi"):
                    for j in range(i+1,min(len(lines)+1,i+7)):
                        if not lines[j-1].strip() or REF.match(lines[j-1]) or j not in self.bags:
                            break
                        self.edges[i][j] = "caption context"
                        self.edges[j][i] = "caption"
        for i,key in mentions:
            matched = entries.get(key,[])
            self.citations.append(dict(line=i,number=key,entries=matched,
                status="linked" if len(matched)==1 else "check reference"))
            if len(matched)==1:
                self.edges[i][matched[0]] = "bibliography"
        self.avg = sum(sum(b.values()) for b in self.bags.values())/max(1,len(self.bags)) or 1
        self.ids = [i for i in self.bags if lines[i-1].strip()]
        if encoder and self.ids:
            self.matrix = encoder.embed([lines[i-1] for i in self.ids])

    def rank(self, text, expand=False):
        terms = set(words(text))
        extra = set().union(*(SYN[w] for w in terms if w in SYN)) - terms if expand else set()
        scores = Counter()
        for term in sorted(terms | extra):
            hits = self.postings.get(term,())
            weight = log((len(self.bags)+1)/(len(hits)+.5))*(.55 if term in extra else 1)
            for i in hits:
                bag = self.bags[i]
                f = bag[term]
                scores[i] += weight*2.2*f/(f+1.2*(.25+.75*sum(bag.values())/self.avg))
        return [i for i,_ in scores.most_common(40)]

    def find(self, text, limit=10, recovery=False, rerank=None):
        key = (text,limit,recovery,id(rerank))
        if key in self.cache:
            return self.cache[key]
        if not recovery and not (rerank or self.encoder):
            ids = self.index.find(text,limit)
            self.cache[key] = ids
            return ids
        parts = list(clauses(text))[:12] or [text]
        streams = [self.rank(p) for p in parts]
        streams.append(self.rank(text,True))
        if text in self.fuzzy:
            streams.append([i for i in self.fuzzy[text] if i in self.bags])
        named = [i for r in refs(text) for i in self.references.get(r,())]
        if named:
            streams.append(named)
        if self.encoder and self.ids:
            scores = self.matrix @ self.encoder.embed([text])[0]
            streams.append([self.ids[i] for i in (-scores).argsort()[:40]])
        fused = Counter()
        for stream in streams:
            for rank,i in enumerate(dict.fromkeys(stream)):
                fused[i] += 1/(30+rank)
        for i,v in fused.most_common(15):
            for j,kind in self.edges[i].items():
                if kind != "bibliography":
                    fused[j] += .45*v
            if recovery:
                for j in (i-1,i+1,self.sections.get(i)):
                    if j in self.bags and self.bags[j]:
                        fused[j] += .3*v
        pool = [i for i,_ in fused.most_common(40)]
        if rerank and pool:
            logits = rerank.score([(text,self.lines[i-1]) for i in pool])
            pool = sorted(pool,key=dict(zip(pool,logits)).get,reverse=True)
        if recovery:
            first = set(self.find(text,limit,False,rerank))
            baseline = [i for i in self.index.find(text,limit*2) if i in self.bags and i not in first]
            alternate = [i for i in pool if i not in first]
            pool = list(dict.fromkeys((alternate+baseline) if rerank or self.encoder or self.fuzzy else (baseline+alternate)))
            limit += 5
        elif not rerank:
            pool = list(dict.fromkeys(named[:2]+[s[0] for s in streams[:len(parts)] if s]+pool))
        self.cache[key] = pool[:limit]
        return self.cache[key]

    def trace(self, text, ids):
        terms = set(words(text))
        nums = set(NUM.findall(text))
        missing = bool(ABSENT.search(text))
        findings = []
        for i in ids:
            source = self.lines[i-1]
            overlap = sorted(terms.intersection(self.bags.get(i,{})))
            if not overlap:
                continue
            flags = []
            if missing and not ABSENT.search(source) and not re.search(r"\b(no|not|never|future work)\b",source,re.I):
                flags.append("check overlooked evidence")
            if nums and NUM.search(source) and not nums.intersection(NUM.findall(source)):
                flags.append("compare measurement scope")
            if re.search(r"\b(causes?|causal|proves?)\b",text,re.I) and re.search(r"correlat|observational|associat",source,re.I):
                flags.append("check causal interpretation")
            if flags:
                findings.append(dict(line=i,shared=overlap,checks=flags))
        return findings
