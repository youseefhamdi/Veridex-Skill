"""Small checked fragments for unary implications and grounded arithmetic."""
import ast
from collections import defaultdict, deque
from fractions import Fraction
import operator
import re

# Signed literals, universal Horn rules, and individual membership. Never assume
# an instance exists just because a universal rule was stated.
RULE = re.compile(r"(all|every|each|no) (.+?) (?:is|are) (not )?(.+)")
ATOM = re.compile(r"(.+?) (?:is|are) (not )?(.+)")
BLOCK = re.compile(r"\b(?:or|and|some|most|few|usually|only|except|if|unless|may|might|can|probably|sometimes|either|never|always|neither|none|without|not all)\b")


def term(s):
    s = re.sub(r"^(?:a|an) ", "", s)
    # Singularize a limited set of ordinary plurals.
    return re.sub(r"(?<=[a-z])(?<!s)s$", "", s) if not s.endswith(("is","us","ss","ous")) else s


def parse(text):
    s = " ".join(text.lower().strip().rstrip(".").split())
    if len(s)>200 or not re.fullmatch(r"[a-z0-9 -]+",s) or BLOCK.search(s):
        return
    m = RULE.fullmatch(s)
    if m:
        if (m[1]=="no" and m[3]) or re.search(r"\b(?:no|not|all|every|each|are|is)\b",m[2]+" "+m[4]):
            return
        return "rule",term(m[2]),(term(m[4]),bool(m[3]) or m[1]=="no")
    m = ATOM.fullmatch(s)
    if m and not re.search(r"\b(?:no|not|all|each|every|are|is)\b",m[1]+" "+m[3]):
        # Require a definite individual. Bare plural generics are ambiguous.
        if " are " in s or not (s.startswith("the ") or text.strip()[:1].isupper()):
            return
        return "fact",m[1],(term(m[3]),bool(m[2]))


def opposite(literal):
    return literal[0],not literal[1]


def derive(lines,claim):
    query=parse(claim)
    if not query:
        return
    graph=defaultdict(list)
    facts=defaultdict(list)
    for i,t in enumerate(lines,1):
        parsed=parse(t)
        if not parsed:
            continue
        kind,subject,obj=parsed
        if kind=="rule":
            start=(subject,False)
            graph[start].append((obj,i))
            graph[opposite(obj)].append((opposite(start),i))
        else:
            facts[subject].append((obj,[i]))

    def closure(seeds):
        agenda=deque(seeds)
        paths={}
        while agenda:
            literal,path=agenda.popleft()
            if literal in paths:
                continue
            paths[literal]=path
            for nxt,line in graph.get(literal,()):
                if nxt not in paths:
                    agenda.append((nxt,path+[line]))
        return paths

    kind,subject,target=query
    witness=None
    if kind=="rule":
        paths=closure([((subject,False),[])])
        for entity,seeds in facts.items():
            known=closure(seeds)
            if (subject,False) in known and opposite(target) in known:
                if any(opposite(p) in known for p in known):
                    return "insufficient",sorted({i for path in known.values() for i in path}),"Inconsistent witness"
                witness=known[(subject,False)]+known[opposite(target)]
                break
    else:
        paths=closure(facts.get(subject,()))
    if any(opposite(p) in paths for p in paths):
        return "insufficient",sorted({i for path in paths.values() for i in path}),"Conflicting implications"
    if witness:
        return "contradicted",sorted(set(witness)),"Named counterexample to a universal"
    if target in paths and paths[target]:
        return "supported",paths[target],"Implication chain"
    if kind=="fact" and opposite(target) in paths:
        return "contradicted",paths[opposite(target)],"Opposite predicate follows"


NUMBER=re.compile(r"(?<![\w.])[-+−]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?|(?<![\w.])\.\d+")
OPS={ast.Add:operator.add,ast.Sub:operator.sub,ast.Mult:operator.mul,ast.Div:operator.truediv}
CMP={"=":operator.eq,"==":operator.eq,"!=":operator.ne,"<":operator.lt,">":operator.gt,
     "<=":operator.le,">=":operator.ge}


def relation(expression,claim,quotes):
    """Return None for prose. Check numbers and arithmetic, never execute text."""
    if not re.fullmatch(r"[\d. ()+*/=<>!-]+",expression):
        return None
    parts=re.split(r"(<=|>=|!=|==|=|<|>)",expression)
    if len(expression)>180 or not 3<=len(parts)<=13:
        return False

    def values(text):
        return {Fraction(x.replace(",","").replace("−","-")) for x in NUMBER.findall(text) if len(x)<28}

    source=values(" ".join(quotes))
    allowed=source|values(claim)|{Fraction(100),Fraction(1),Fraction(0)}
    if re.search(r"\b(?:majority|most|half)\b",claim,re.I):
        allowed.update((Fraction(2),Fraction(50),Fraction(1,2)))
    if re.search(r"\bdozen\b",claim,re.I):
        allowed.add(Fraction(12))
    if re.search(r"\btwo dozen\b",claim,re.I):
        allowed.add(Fraction(24))
    used=set()

    def value(node,expr):
        if isinstance(node,ast.Constant) or (isinstance(node,ast.UnaryOp) and
                isinstance(node.op,(ast.USub,ast.UAdd)) and isinstance(node.operand,ast.Constant)):
            raw=ast.get_source_segment(expr,node)
            if not raw or len(raw)>22:
                raise ValueError
            n=Fraction(raw)
            if n not in allowed:
                raise ValueError
            used.add(n)
            return n
        if isinstance(node,ast.BinOp) and type(node.op) in OPS:
            return OPS[type(node.op)](value(node.left,expr),value(node.right,expr))
        raise ValueError

    def side(s):
        s=s.strip()
        return value(ast.parse(s,mode="eval").body,s)
    try:
        left=side(parts[0])
        for i in range(1,len(parts),2):
            # A newly computed result may be absent from the text. Allow it
            # only as the terminal output of a grounded equality.
            operand=parts[i+1].strip()
            if (i==1 and len(parts)==3 and parts[i] in ("=","==") and
                    len(used & source)>=2 and re.fullmatch(r"[+-]?\d{1,12}(?:\.\d{1,8})?",operand)):
                right=Fraction(operand)
            else:
                right=side(operand)
            if not CMP[parts[i]](left,right):
                return False
            left=right
        return bool(source & used)
    except (ArithmeticError,SyntaxError,ValueError,TypeError,RecursionError):
        return False
