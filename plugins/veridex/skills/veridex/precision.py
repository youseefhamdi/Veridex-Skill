"""Sentence routing. Keep the broad evidence pool separate from claim predictions."""
import re
from triage import METHOD, MODAL, RELATION, MEASURE, GENERAL, appendix_heading
from heading_rules import bibliography_heading

INTERPRET = re.compile(
    r"\b(?:suggest\w*|demonstrat\w*|indicat\w*|imply|implies|reveal\w*|highlight\w*|"
    r"confirm\w*|support\w* (?:the|a)|conclude\w*|establish\w*|provide\w* (?:a|new|evidence)|"
    r"explain\w*|outperform\w*|superior|beneficial|advantage\w*|effective\w*|"
    r"we (?:show|prove|propose|present|introduce|report|find|found)|"
    r"these (?:results|findings|observations|data)|our (?:results|findings|study|work)|"
    r"therefore|thus|consequently|taken together|collectively|in conclusion|in summary)\b", re.I)
PROTOCOL = re.compile(
    r"\b(?:aim(?:ed|s)? to|objective|purpose of|we (?:used|measured|tested|evaluated|investigated|"
    r"analy[sz]ed|examined|performed|collected|conducted)|to (?:determine|assess|evaluate|investigate)|"
    r"randomly assigned|according to the|was defined as|as described|were divided)\b",re.I)
DISPLAY = re.compile(r"\b(?:fig(?:ure)?|table|eq(?:uation)?)\.?\s*\d",re.I)
STRONG = re.compile(r"\b(?:essential|critical|important|novel|first|necessary|sufficient|"
                    r"responsible|predict\w*|caus\w*|promote\w*|associate\w* with|"
                    r"enable\w*|depend\w* on|allows?|facilitates?|prevents?|limits?|"
                    r"contributes?|tends? to|plays? a|can be used|is known|is likely)\b",re.I)
PAST = re.compile(r"\b(?:was|were|had|did|found|observed|showed|reported|measured)\b",re.I)


def features(sentence, i, n):
    pos = (i+1)/n
    return [pos, pos**2, i==0, i==n-1, i==n-2, i==n-3, min(n,16)/16,
            min(50,len(sentence.split()))/50, *[bool(p.search(sentence)) for p in
            (INTERPRET, PROTOCOL, METHOD, DISPLAY, MEASURE, RELATION, GENERAL, MODAL, STRONG, PAST)],
            bool(re.search(r"\d",sentence)),bool(re.search(r"\b(?:we|our|here)\b",sentence,re.I)),
            bool(re.search(r"\b(?:that|potential|might|may|could)\b",sentence,re.I))]


def abstract_penalty(sentence):
    """Keep mixed method/result statements eligible for full-context reading."""
    mixed = re.search(r"\b(?:but|however|whereas|although|yet|and found|survived|improved|increased|decreased)\b|;", sentence, re.I)
    procedure = PROTOCOL.search(sentence) and not (INTERPRET.search(sentence) or STRONG.search(sentence) or mixed)
    return int(sentence.strip().endswith("?") or bool(procedure))


def abstract_score(sentence, i, n):
    """Validation-selected ranking score, not a probability of truth."""
    from discourse_weights import BIAS, WEIGHTS
    values = features(sentence, i, n)
    score = BIAS + sum(x*w for x,w in zip(values, WEIGHTS, strict=True))
    position = sum(x*w for x,w in zip(values[:6], WEIGHTS[:6]))
    return score - .25 * position - abstract_penalty(sentence)


CONTRIBUTION = re.compile(
    r"\b(?:we (?:develop\w*|describe|address|introduce|extend|derive|achieve|obtain|"
    r"demonstrate|propose|provide|solve|formulate|designed|contribute|prove|observe|argue|believe)|"
    r"our (?:approach|method|algorithm|system|model|framework|technique|solution|contribution)|"
    r"in contrast|unlike|outperforms?|enables?|permits?|capable of|fails? to|suffers? from|"
    r"performs? (?:well|better|worse)|requires? (?:only|no)|more (?:accurate|efficient|stable)|"
    r"works? well|cannot|unable to|provides? (?:better|more)|compared (?:to|with))\b",re.I)


def body_claim(text, previously_flagged):
    # Questions never enter the claim queue, even when they mention a method.
    if text.rstrip().endswith(("?","؟","？")):
        return False
    # Preserve evidence links even for procedural text, but move it out of the claim queue.
    if INTERPRET.search(text) or CONTRIBUTION.search(text):
        return True
    if METHOD.search(text) or PROTOCOL.search(text):
        return False
    if DISPLAY.search(text) and not (RELATION.search(text) or MODAL.search(text) or STRONG.search(text)):
        return False
    if MEASURE.search(text) and PAST.search(text) and not (STRONG.search(text) or MODAL.search(text)):
        return False
    return previously_flagged or bool(STRONG.search(text) or
        (MEASURE.search(text) and (MODAL.search(text) or RELATION.search(text))))

# Do not treat "not significant", "no improvement" or a limitation as a missing artifact.
MISSING = re.compile(
    r"\b(?:no(?:\s+(?:details?|information|discussion|mention|evidence)\s+(?:of|on|about))?|"
    r"lack(?:s|ing)?(?: of)?|missing|absence of|omits?|omitted|without|"
    r"(?:(?:do|does|did|is|are|was|were) not|never|fails? to|doesn['’]t|didn['’]t|don['’]t)"
    r"\s+(?:(?:explicitly|clearly|ever)\s+)?(?:report|show|provide|include|give|discuss|"
    r"mention|specify|compare|consider|explain|describe|release|evaluate|perform|test|use)\w*)\b"
    r"|لم يذكر|لا توجد|未报告",re.I)
POST = re.compile(r"\b(?:is|are|was|were)\s+(?:absent|missing|omitted|not (?:given|shown|included|reported|specified|provided|discussed|mentioned))\b",re.I)
NOISE = set("the for that this these those any their which with from about paper authors author work study they when there what only also such other been would could have should how lack missing show shows results method model models experiments experiment details discussion information not are was were and but than more some data provide provided report reported".split())


def keywords(text):
    return {w.removesuffix("s") for w in re.findall(r"\b[a-z][a-z0-9-]{2,}\b",text.lower()) if w not in NOISE}


def targets(assertion):
    from triage import topics
    for clause in re.split(r"[.!?;\n]|\b(?:but|although|however)\b",assertion,flags=re.I):
        for match in MISSING.finditer(clause):
            phrase = " ".join(clause[match.end():].strip().split()[:10])
            if phrase and not re.match(r"(?:significant|clear improvement|better|worse|longer|difference|effect|impact|need|doubt|evidence that)\b",phrase,re.I):
                yield topics(phrase),keywords(phrase)
        for match in POST.finditer(clause):
            phrase = " ".join(clause[:match.start()].split()[-8:])
            yield topics(phrase),keywords(phrase)


def specific(assertion,lines):
    from triage import topics, ABSENCE
    wanted=list(targets(assertion))
    if not wanted:
        return []
    ranked=[]
    bib=False
    for i,line in enumerate(lines,1):
        if bibliography_heading(line):
            bib=True
        if appendix_heading(line):
            bib=False
        if bib:
            continue
        for sentence in re.split(r"(?<=[.!?])\s+",line):
            if not sentence.strip() or ABSENCE.search(sentence) or POST.search(sentence):
                continue
            words=keywords(sentence)
            labels=topics(sentence)
            for types,terms in wanted:
                common=labels & types
                overlap=terms & words
                if not common and (len(overlap)<2 or len(overlap)*2<len(terms)):
                    continue
                score=4*bool(common)+len(overlap)+bool(re.search(r"\d|https?://",sentence))
                ranked.append((-score,i,sentence[:400],sorted(common),sorted(overlap)))
                break
    return [dict(line=i,quote=q,topics=t,terms=w) for _,i,q,t,w in sorted(ranked)[:5]]


def challenges(assertion,lines):
    """Keep every existing alert. Require a direct missing object for new alerts."""
    from triage import counters
    prior = counters(assertion,lines)
    if prior:
        return prior
    if not re.search(r"\b(?:not|never|missing|omitted|absent|lack\w*|no)\b",assertion,re.I):
        return []
    # Restrict the extra check to a named object or a multiword phrase in context.
    phrases = re.findall(
        r"\b(?:not|never|fails? to)\s+(?:mention|include|report|provide|discuss|evaluate|"
        r"consider|compare|use|describe|specify|show)\w*\s+(?:(?:the|any|a|an|on|to|with)\s+)*"
        r"([A-Za-z][\w-]*(?:\s+[A-Za-z][\w-]*){0,3})",assertion,re.I)
    if not phrases:
        return []
    hits=[]
    for row in specific(assertion,lines):
        for phrase in phrases:
            tokens=phrase.split()
            if len(tokens)>=2 and len(keywords(" ".join(tokens[:2])))>=2 and re.search(
                    r"\b"+re.escape(" ".join(tokens[:2]))+r"\b",row["quote"],re.I):
                hits.append(row)
                break
    return hits
