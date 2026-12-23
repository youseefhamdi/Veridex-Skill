"""Local consistency audit. Each decision concerns the supplied evidence only."""
from decimal import Decimal
from unit_checks import SYMBOL, CONTINUATION, scaled, UNITS as SI_UNITS
from numeric_evidence import scan, locate, coverage, table_rate, wilson
import re
from heading_rules import normalize_tex
from semantic import CUT, Index, infer
from stat_verify import checks, interval_relation
from propositions import canonical, negatives, quantified, arithmetic, expand_contractions

NUM = r"[+−-]?(?:(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?|\.\d+)"
MEASURE = re.compile(r"(?<![\w.,+−-])("+NUM+r")\s*("+SYMBOL+
    r"|%|mmHg|observations?|participants?|patients?|samples?|cases?|subjects?|days?|ml|fold|times|×)(?!\w)",re.I)
SYMBOL_CASE = re.compile(r"(?<=\d)(\s*)([a-zA-ZµμΩ°]*[A-ZΩ][a-zA-ZµμΩ°]*)(?!\w)")


COMPOUND = re.compile(
    r"(?<=\d)(\s*)([a-zA-ZµμΩ°]+(?:\s*(?:[/·⋅*]|\bper\b)\s*(?:\d+(?:\.\d+)?\s*)?[a-zA-ZµμΩ°]+)+[⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺]*)")
NONEXACT = re.compile(
    r"\b(?:not|never|neither|nor|no|less|more|greater than|fewer|above|below|within|"
    r"a minimum of|a maximum of|at most|at least|exceeds?|exceeded|bounded|or (?:higher|lower|better|worse))\b"
    r"|n['’]t\b|(?:±|≠)",re.I)


# Keep unsupported dimensions case-sensitive even when only literal comparison is possible.
POWER_OR_PRODUCT = re.compile(
    rf"(?<=\d)(\s*)((?:{SYMBOL})(?:\s+{SYMBOL})+|"
    r"[a-zA-ZµμΩ°]+(?:[⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺]+|\^[-+]?\d+))")


def norm(text):
    # Protect case-sensitive quantity symbols before normalizing ordinary words.
    text=POWER_OR_PRODUCT.sub(lambda m: m[1]+"_product_"+m[2].encode().hex(),text)
    text=COMPOUND.sub(lambda m: m[1]+"_compound_"+m[2].encode().hex(),text)
    return canonical(SYMBOL_CASE.sub(lambda m: m[1]+"_unit_"+m[2].encode().hex(),text))


DIRECTION = re.compile(r"\b(increased?|decreased?|higher|lower|greater|smaller|rose|fell)\b",re.I)
HEDGE = re.compile(r"[<>≤≥~≈?]|\b(?:about|around|approximately|at least|at most|over|under|between|may|might|could|possibly|potentially|usually|probably|should|must|ought to|would|shall|required to|recommended|recommend|unless|if|nearly|roughly|up to|perhaps)\b",re.I)
HEADER = re.compile(r"^\s*#*\s*(?:(?:[IVX]+|\d+(?:\.\d+)*)\.?\s+)?(abstract|methods|results|discussion|conclusion[s]?|table (?:\d+|[ivx]+)|figure \d+)\s*:?\s*$",re.I)


_MEASURE_BREAK = re.compile(r"[;:,!?]|\.(?=\s|$)")


def _measure_qualified(text, match):
    """Bind hedge/inexact qualifiers to the clause adjoining the measurement."""
    before = _MEASURE_BREAK.split(text[:match.start()])[-1]
    window = " ".join(before.split()[-4:])
    if HEDGE.search(window) or NONEXACT.search(window):
        return True
    after = _MEASURE_BREAK.split(text[match.end():])[0]
    if re.match(r"\s*(?:±|≈|~|\?|[<>≤≥])", after):
        return True
    if re.match(r"\s*(?:or\s+(?:more|less|higher|lower|better|worse|greater|fewer|above|below)"
                r"|or\s+so|at\s+(?:least|most)|approximately|about)\b", after, re.I):
        return True
    return False


def measure(text):
    text = normalize_tex(text)
    matches=list(MEASURE.finditer(text))
    if len(matches)!=1 or _measure_qualified(text,matches[0]):
        return None
    m=matches[0]
    if CONTINUATION.match(text,m.end()):
        return None
    if re.search(r"(?:\d\s*[-–—]|±|\d[.,])\s*$",text[:m.start()]):
        return None
    unit=m[2]
    if len(m[1])>20:
        return None
    value=Decimal(m[1].replace(",","").replace("−","-"))
    if unit in SI_UNITS:
        value,unit=scaled(value,unit)
    elif unit in ("ml","mL"):
        value,unit=scaled(value,"mL")
    else:
        unit=unit.casefold()
    before = _MEASURE_BREAK.split(text[:m.start()])[-1]
    after = _MEASURE_BREAK.split(text[m.end():])[0]
    if re.match(r"\s*with\b", after, re.I) and (HEDGE.search(after) or NONEXACT.search(after)):
        after = ""
    context=norm(before+" @ "+after)
    return context,unit,value


def differs(unit, a, b):
    if unit == "%" and a.as_tuple().exponent != b.as_tuple().exponent:
        # A coarser percentage can report the same observation.
        return abs(a-b) > Decimal(5).scaleb(max(a.as_tuple().exponent, b.as_tuple().exponent)-1)
    return a != b


def compare(a,b):
    """Only align the same outcome, population, time and comparator template."""
    x,y=measure(a),measure(b)
    if not x or not y or x[1]!=y[1]:
        return []
    if DIRECTION.sub("*",x[0])!=DIRECTION.sub("*",y[0]):
        return []
    return ["different value in "+x[1]] if differs(x[1],x[2],y[2]) else []


def literal(s):
    s=expand_contractions(norm(normalize_tex(s)))
    # Negate a single predicate only. Quantified and compound negation
    # cannot safely be reduced by deleting "not".
    if re.search(r"\b(?:and|or|all|every|any|only|never|none|unless|but)\b",s) or len(re.findall(r"\bnot\b",s))!=1:
        return s,False
    positive=negatives(s)
    return positive,positive!=s


QUESTION = re.compile(r"[?？؟]")


def statements(lines):
    """Filter questions sentence by sentence, preserving their original line IDs."""
    for i,line in enumerate(lines,1):
        for part in re.split(r"(?<=[.!?？؟])\s+",line):
            if part.strip() and not QUESTION.search(part):
                yield i,part


class FactIndex(dict):
    """Proof type remains independent of the number of physical source lines."""


def facts(lines):
    """Forward chain explicit propositional rules, retaining complete derivations."""
    lines = [normalize_tex(line) for line in lines]
    known=FactIndex()
    known.derived=set()
    parents={}
    measurements={}
    rules=[]
    for i,t in statements(lines):
        s=norm(t)
        m=re.fullmatch(r"if (.+?)(?:, then | then |, )(.+)",s)
        if m:
            if re.search(r"\b(?:unless|might|may|usually|probably|or|could)\b",s):
                continue
            inputs=[literal(x) for x in m[1].split(" and ")]
            out=literal(m[2])
            raw_rule=re.fullmatch(r"if (.+?)(?:, then | then |, )(.+)"," ".join(t.split()),re.I)
            if raw_rule:
                measurements[out]=measure(raw_rule[2])
            rules.append((inputs,out,i))
            if len(inputs)==1:
                key,neg=inputs[0]
                rules.append(([(out[0],not out[1])],(key,not neg),i))
        elif s and not HEDGE.search(t) and not HEADER.match(t):
            key=literal(t)
            measurements[key]=measure(t)
            known.setdefault(key,[i])
    for _ in range(len(rules)):
        changed=False
        for inputs,out,i in rules:
            if out not in known and all(x in known and (x[0],not x[1]) not in known for x in inputs):
                parents[out]=tuple(inputs)
                known.derived.add(out)
                known[out]=list(dict.fromkeys([j for x in inputs for j in known[x]]+[i]))
                changed=True
        if not changed:
            break
    # Do not use a conflicted premise as the basis for a derived conclusion.
    # A line can contain unrelated assertions. Track dependencies by proposition.
    conflicts={k for k in known if (k[0],not k[1]) in known}
    observations={}
    for key,reading in measurements.items():
        if key in known and reading is not None:
            observations.setdefault(reading[:2],[]).append((key,reading[2]))
    for (_,unit),entries in observations.items():
        values=[v for _,v in entries]
        if len(values)>1 and differs(unit,min(values),max(values)):
            conflicts.update(k for k,_ in entries)
    # Insertion order is topological since each premise must exist before use.
    for key,inputs in parents.items():
        if key in conflicts or conflicts.intersection(inputs):
            conflicts.add(key)
            del known[key]
            known.derived.remove(key)
    return known


def audit(lines, layout=None):
    """Scan all section lines. A conflict cannot identify the incorrect side."""
    lines = [normalize_tex(line) for line in lines]
    for row in scan(lines, layout):
        yield row
        yield from wilson(row, lines, layout)
    section="body"
    seen={}
    columns=[]
    for i,t in enumerate(lines,1):
        header=HEADER.match(t)
        if header:
            section=header[1].casefold()
            columns=[]
            continue
        for row in checks(t):
            yield dict(row,line=i,section=section)
        inline=re.match(r"^\s*(abstract|results|discussion|table \d+|figure \d+)\s*[:—–]",t,re.I)
        if inline:
            section=inline[1].casefold()
            statements=[(sentence,t,None) for sentence in CUT.split(t[inline.end():].strip())]
        # Accept simple labelled Markdown tables only. Preserve the source row,
        # and expose the header that binds each cell to its comparator.
        if not inline:
            statements=[(sentence,sentence,None) for sentence in CUT.split(t)]
        if t.strip().startswith("|") and t.strip().endswith("|"):
            cells=[c.strip() for c in t.strip()[1:-1].split("|")]
            if i<len(lines) and re.fullmatch(r"[|: \-]+",lines[i]) and "---" in lines[i]:
                columns=cells
                header_line=i
            elif columns and len(cells)==len(columns) and cells[0]:
                yield from table_rate(columns,cells,header_line,i,t)
                statements=[]
                for label,value in zip(columns[1:],cells[1:]):
                    if label and MEASURE.fullmatch(value) and columns.count(label)==1:
                        statements.append((f"{cells[0]} for {label} was {value}",t,header_line))
        else:
            columns=[]
        for sentence,source,heading in statements:
            x=measure(sentence)
            if not x or not re.search(r"[^\W\d_]{3,}", x[0]):
                # Bare percentages from unrelated table rows have no shared scope.
                continue
            previous=seen.get(x[:2])
            if previous and previous["section"]!=section and differs(x[1],previous["value"],x[2]):
                yield dict(kind="cross-section",line=i,section=section,quote=source,header_line=heading,other_header_line=previous["heading"],
                           other_line=previous["line"],other_quote=previous["quote"],
                           other_section=previous["section"],verdict="contradicted",
                           reason="Same result template has incompatible values. Verify both scopes.")
            seen[x[:2]]=dict(line=i,section=section,quote=source,heading=heading,value=x[2])


def bound_rates(lines, findings):
    """Preserve the full subject and all modifiers. Strip only a terminal count."""
    lines = [normalize_tex(line) for line in lines]
    for row in findings:
        if row["kind"] != "rate" or row["binding"] != "parenthesized" or row["verdict"] != "supported":
            continue
        ids = row["lines"]
        span = "\n".join(lines[ids[0]-1:ids[-1]])
        if QUESTION.search(span):
            continue
        quote = normalize_tex(row["quote"])
        prefix, found, suffix = span.partition(quote)
        if not found or suffix.strip(" ."):
            continue
        # Replace either "rate (count)" or "count (rate)" with the reported rate.
        x = measure(prefix+row["reported"])
        if x and len(re.findall(r"[A-Za-z]{3,}",x[0])) >= 2:
            yield x, ids, row["reason"]


def resolve(claim,lines,known,rates=()):
    claim = normalize_tex(claim)
    lines = [normalize_tex(line) for line in lines]
    edges=[]
    if QUESTION.search(claim):
        return edges
    # Retain source numbering, but no question can witness a proposition.
    assertions = list(statements(lines))
    def edge(kind,verdict,ids,reason):
        edges.append(dict(kind=kind,verdict=verdict,lines=ids,reason=reason))
    for row in checks(claim):
        edges.append(dict(row,lines=[]))
    for row in scan([claim]) if not lines else ():
        if row["verdict"] == "contradicted" and not re.search(
                r"\b(?:wrong|incorrect|misreport\w*|inconsistent|not|error|dispute\w*)\b",claim,re.I):
            edges.append(dict(row,lines=[]))
    if not HEDGE.search(claim) and norm(claim) and len(claim)<4000:
        for i,t in assertions:
            s,u=norm(claim),norm(t)
            relation=interval_relation(s,u)
            if relation:
                edge("interval",relation[0],[i],relation[1])
            counter=quantified(s,u)
            if counter:
                edge("counterexample","contradicted",[i],counter)
            for ok,reason in arithmetic(s,u):
                edge("arithmetic","supported" if ok else "contradicted",[i],reason)
            if not norm(t).startswith("if ") or not any(x in norm(t) for x in (" then ",", ")):
                continue
            parts=re.split(r", then | then |, ",norm(t)[3:],maxsplit=1)
            if len(parts)==2 and literal(parts[0])==literal(claim) and literal(parts[1]) in known and literal(claim) not in known:
                edge("affirming consequent","insufficient",[i]+known[literal(parts[1])],
                     "The converse does not follow from the supplied implication.")

        key,neg=literal(claim)
        for sign,v in [(neg,"supported"),(not neg,"contradicted")]:
            path=known.get((key,sign))
            if path:
                derived=(key,sign) in getattr(known,"derived",()) or len(path)>1
                edge("inference" if derived else "literal",v,path,"Matched proposition and polarity." if sign==neg else "Opposite polarity.")
        x=measure(claim)
        if x:
            for result, ids, reason in rates:
                if result[:2] == x[:2]:
                    verdict = "contradicted" if differs(x[1],x[2],result[2]) else (
                        "supported" if x[2]==result[2] else "insufficient")
                    edge("bound rate",verdict,ids,reason)
            for i,t in assertions:
                y=measure(t)
                if y and x[1]==y[1] and DIRECTION.sub("*",x[0])==DIRECTION.sub("*",y[0]):
                    dx,dy=DIRECTION.findall(x[0]),DIRECTION.findall(y[0])
                    if len(dx)==len(dy)==1 and {dx[0],dy[0]} in ({"increased","decreased"},{"increase","decrease"},{"rose","fell"},{"higher","lower"},{"greater","smaller"}):
                        edge("direction","contradicted",[i],"Opposite directions for the same measured outcome.")
                if y and x[:2]==y[:2] and x[0]!="@":
                    verdict = "supported" if x[2]==y[2] else (
                        "contradicted" if differs(x[1],x[2],y[2]) else "insufficient")
                    edge("measurement",verdict,[i],
                         f"Aligned {x[1]} values: {x[2]} versus {y[2]}.")
        if re.search(r"\b(?:causes?|caused|causal effect|proves? causation)\b",claim,re.I):
            for i,t in assertions:
                if re.search(r"\b(?:observational|correlat\w*|association)\b",t,re.I):
                    edge("causal gap","insufficient",[i],"Check confounding and identification assumptions.")
    return edges


def decide(row):
    edges=row["edges"]
    decisive={e["verdict"] for e in edges if e["verdict"]!="insufficient"}
    # A consistent calculation alone does not establish an external assertion.
    external=any(e["lines"] for e in edges)
    if any(e["verdict"]=="contradicted" and not e["lines"] for e in edges):
        return "contradicted"
    if len(decisive)==1 and not any(e["verdict"]=="insufficient" for e in edges):
        if external or not row["has_source"]:
            return next(iter(decisive))
    return "insufficient"


def evaluate(documents,model=None,device="cpu"):
    rows=[]
    audits=[]
    summaries={}
    neural=[]
    seen=set()
    for doc in documents:
        lines=doc.get("lines")
        comments=doc.get("comments")
        paper=doc.get("paper")
        if not isinstance(paper,str) or not paper.strip() or not isinstance(lines,list) or not all(isinstance(t,str) for t in lines) or not isinstance(comments,dict):
            raise ValueError("Expected paper, lines and comments")
        lines=[normalize_tex(t) for t in lines]
        known=facts(lines)
        index=Index(lines)
        layout=doc.get("_layout")
        findings=[locate(dict(a,paper=paper), layout or {}) for a in audit(lines,layout)]
        summaries[paper]=coverage(findings,lines,layout)
        audits.extend(findings)
        rates=list(bound_rates(lines,findings))
        for uid,text in comments.items():
            if not uid or uid in seen or not isinstance(text,str) or not text.strip():
                raise ValueError("Expected unique IDs and nonempty claims")
            seen.add(uid)
            edges=resolve(text,lines,known,rates)
            evidence=index.lookup(text)
            for i in sorted({j for e in edges for j in e["lines"]}):
                if not any(e["line"]==i and e["quote"]==lines[i-1] for e in evidence):
                    evidence.append(dict(line=i,quote=lines[i-1]))
            row=dict(uid=uid,paper=paper,premise=text,edges=edges,evidence=evidence,
                     has_source=bool(lines),clauses=[s for s in CUT.split(text) if s.strip()])
            if len(row["clauses"])>1 and not any(
                    e["kind"]=="test" and ";" in e["quote"] and
                    len(row["clauses"])==2 and text.count(";")==1 for e in edges):
                row["parts"]=[]
                for clause in row["clauses"]:
                    part=dict(premise=clause,edges=resolve(clause,lines,known,rates),has_source=bool(lines))
                    part["verdict"]=decide(part)
                    part["evidence"]=[dict(line=j,quote=lines[j-1]) for j in sorted({j for e in part["edges"] for j in e["lines"]})]
                    row["parts"].append(part)
            rows.append(row)
            if model and lines:
                # Separate a section-level hypothesis from its local counterevidence.
                context="\n".join(lines)
                if len(context)>1800:
                    context="\n".join(lines[i-1] for i in sorted({j for e in evidence[:2]
                        for j in range(max(1,e["line"]-1),min(len(lines),e["line"]+1)+1)}))
                if context.strip():
                    row["context"]=dict(quote=context)
                    neural.append(dict(premise=text,check_all=True,score=0,evidence=[row["context"]]+evidence[:2]))
    if neural:
        infer(neural,model,device,batch=8,max_length=512)
    for row in rows:
        row["verdict"]=decide(row)
        if row.get("parts"):
            # A compound review may quote a refuted statement. Keep the individual
            # checks and require the host to adjudicate the review as a whole.
            row["verdict"]="insufficient"
        ctx=row.get("context",{})
        c=ctx.get("contradiction",0)
        s=ctx.get("entailment",0)
        local=max((e.get("contradiction",0) for e in row["evidence"]),default=0)
        row["risk"]=round(.75*c+.25*local-.25*s,6)
        if row["verdict"]=="contradicted":
            row["risk"]=2
        elif row["verdict"]=="supported":
            row["risk"]=-1
        # Neural hypotheses remain advisory, especially if local evidence disagrees.
        row["suggestion"]=row["verdict"]
        if not row["edges"] and not row.get("parts") and ctx and not row["premise"].rstrip().endswith("?"):
            if c>=.9 and not any(e.get("entailment",0)>=.8 for e in row["evidence"]):
                row["suggestion"]="contradicted"
            elif s>=.9 and local<.8:
                row["suggestion"]="supported"
    return dict(claims=rows,audits=audits,coverage=summaries,decision="Manual verification required")
