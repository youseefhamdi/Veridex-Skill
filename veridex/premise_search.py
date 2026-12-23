"""Diversify evidence across clauses and reserve links to named tables/figures."""
from collections import Counter,defaultdict
from math import log
import re
from semantic import CUT,LOC,words
from triage import bibliography_heading, appendix_heading

class Search:
    def __init__(self,lines):
        self.lines=lines
        self.posts=defaultdict(list)
        self.refs=defaultdict(list)
        bibliography=False
        for i,t in enumerate(lines,1):
            if bibliography_heading(t):
                bibliography=True
            if appendix_heading(t):
                bibliography=False
            if bibliography:
                continue
            bag=Counter(words(t))
            for w,f in bag.items():
                self.posts[w].append((i,f,sum(bag.values())))
            for m in LOC.finditer(t):
                self.refs[self.loc(m)].append(i)

    @staticmethod
    def loc(m):
        return m.group()[0].lower(),m[1].lower()

    def find(self,claim,limit=5):
        if limit<=0:return []
        candidates=[]
        for clause in [claim]+[c for c in CUT.split(claim) if len(c.split())>=4][:8]:
            scores=Counter()
            for w in sorted(set(words(clause))):
                hits=self.posts.get(w,())
                weight=log(1+(len(self.lines)-len(hits)+.5)/(len(hits)+.5))
                for i,f,n in hits:
                    scores[i]+=weight*f*2.2/(f+1.2*(.25+.75*n/48))
            for m in LOC.finditer(clause):
                for i in self.refs.get(self.loc(m),()):
                    scores[i]+=6
            candidates.append([i for i,v in scores.most_common(limit)])
        result=[]
        for rank in range(limit):
            for group in candidates:
                if rank<len(group) and group[rank] not in result:
                    result.append(group[rank])
                    if len(result)==limit:
                        return result
        return result
