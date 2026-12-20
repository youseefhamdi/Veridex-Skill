"""Synthetic routing and evidence checks. No domain accuracy inference."""
import sys
from pathlib import Path
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"veridex"))
import arithmetic, constraints, triage

@pytest.mark.parametrize("claim,expected,unrelated",[
    ("The generator reached 10 kW", "engineering", "biology"),
    ("Solar cells generated 40 mW", "engineering", "biology"),
    ("Neural cells express the gene", "biology", "engineering"),
    ("The power transformer achieved 98% efficiency", "engineering", "ml"),
    ("The transformer classifier achieved 98% accuracy", "ml", "engineering"),
    ("The controller remained stable at saturation", "engineering", "biology"),
    ("The algorithm uses constant memory", "cs", "biology"),
    ("Peak throughput increased by 20%", "systems", "clinical"),
    ("The spectrum has a secondary peak at 532 nm", "science", "ml"),
    ("A 0.2 K temperature change exceeds propagated uncertainty", "science", "ml"),
])
def test_domains(claim,expected,unrelated):
    domains=triage.domains(claim)
    assert expected in domains and unrelated not in domains

@pytest.mark.parametrize("a,b,ok",[
    ("10 W","10 mW",False), ("10 mW","0.01 W",True),
    ("10 V","10 A",False), ("10 GB","10 MB",False), ("10 Gb","10 GB",False),
    ("10 MHz","10000 kHz",True), ("10 Pa","10 kPa",False),
    ("10 K","10 °C",False), ("10 m/s","10 m",False),
])
def test_grounded_units(a,b,ok):
    assert constraints.grounded(a,[b]) is ok

@pytest.mark.parametrize("out,ok",[("20 s",False),("20 ms",True),("0.02 s",True),("20 V",False)])
def test_result_units(out,ok):
    text="Latency: 100 ms - 80 ms = "+out+"."
    assert (not list(arithmetic.problems(text))) == ok
    assert constraints.grounded(text,["100 ms and 80 ms"]) == ok

def test_quoted_dispute():
    text="The paper incorrectly claims 2 + 2 = 5. The correct sum is 4."
    quotes=["Result: 2 + 2 = 5."]
    assert not list(arithmetic.problems(text,quotes=quotes))
    assert constraints.grounded(text,quotes)
    assert list(arithmetic.problems(text))
    assert list(arithmetic.problems(text.replace("is 4","is 6"),quotes=quotes))
    assert list(arithmetic.problems(text+" 4 + 2 = 8.",quotes=quotes))

@pytest.mark.parametrize("kind",["Power","Current","Voltage"])
def test_wrapped_transformers(kind):
    assert triage.domains(kind+"\n transformers achieve 98% efficiency")==["engineering"]

@pytest.mark.parametrize("left,right,ok",[
    ("10 W","10 W·h",False),("10 N·s","10 N",False),("10 N·m","10 N·m",True),
    ("10 watts","10 milliwatts",False),("10 mV","0.01 volts",True)])
def test_compound(left,right,ok):
    assert constraints.grounded(left,[right])==ok
    assert constraints.grounded(right,[left])==ok

@pytest.mark.parametrize("text",["2 A × 10 V = 20 W","100 W / 2 A = 50 V","10 W × 2 s = 20 J"])
def test_products(text):
    assert not list(arithmetic.problems(text))

@pytest.mark.parametrize("prefix",["Please verify whether ","Please verify whether, as expected, ","Could you check if ","Can the authors verify whether ","Check if ","Test whether ","Report if "])
def test_embedded_request(prefix):
    import paired_review as pr
    target="the latency is 20 ms"
    comment=prefix+target+"?"
    doc=dict(paper="p",lines=["The latency is 30 ms."],comments={"x":comment})
    raw=dict(label="F",clause=1,false_percent=98,lines=[1],premise=target,correction="The latency is 30 ms")
    answer=dict(label="F",target=comment[:-1],lines=[1],reason="The measurement is different here.")
    result=pr.decide([doc],[{"x":(answer,raw)}]*2,dict(sources=[],curve=[],description="test"))
    assert result["unscored_requests"]==result["pending_adjudication"]==["x"]
    assert result["claims"][0]["suggestion"]=="insufficient"

@pytest.mark.parametrize("verb",["=","equals"])
@pytest.mark.parametrize("unit",["V","W","ms",""])
def test_dimensionless_result(verb,unit):
    text=f"10 / 2 {verb} 5 {unit}"
    assert bool(list(arithmetic.problems(text)))==bool(unit)
    assert constraints.grounded(text,["10 and 2"])== (not unit)

def test_factual_exclusions(tmp_path):
    import astra_review, calibration, json
    assert astra_review.request_only("Can the authors verify whether the latency is 20 ms?")
    assert astra_review.request_only("Could you report the latency?")
    assert not astra_review.request_only("Test accuracy is 80%.")
    assert not astra_review.request_only("Please report latency because the table lacks it.")
    labels,report=tmp_path/"labels",tmp_path/"report"
    labels.write_text(json.dumps(dict(paper="p",uid="x",label=0)))
    report.write_text(json.dumps(dict(mode="cloud-host",confidential=False,claims=[
        dict(paper="p",uid="x",uncalibrated_error_score=.5,suggestion="insufficient",
             gate="question",unscored_request=True)])))
    result=calibration.benchmark(labels,cloud_report=report)
    assert result["unscored_requests"]==1 and result["factual_suggestions"] is None
    assert result["suggestions"]["n"]==1

@pytest.mark.parametrize("out,ok",[("20 ps",False),("20000000000 ps",True),("20 ms",True),
                                   ("20 sec",False),("20 hrs",False),("20 xyz",False),
                                   ("20000000000000 fs",True),("0.02 sec",True)])
def test_short_time_units(out,ok):
    text="100 ms - 80 ms = "+out
    assert (not list(arithmetic.problems(text))) == ok
    assert constraints.grounded(text,["100 ms and 80 ms"]) == ok

@pytest.mark.parametrize("field",["ml","biology","systems"])
def test_explicit_mixed_field(field):
    tasks=triage.domains("The classifier uses constant memory under calibration uncertainty",field)
    assert {field,"cs","engineering","science","ml"} <= set(tasks)

@pytest.mark.parametrize("text,quotes,valid",[
    ("100 ms - 80 ms = 20 ms / V",["100 ms and 80 ms"],False),
    ("100 ms - 80 ms = 20 ms",["100 ms and 80 ms"],True),
    ("10 W / 20 W = 50% V",["10 W and 20 W"],False),
    ("10 W / 20 W = 50%",["10 W and 20 W"],True)])
def test_compound_result(text,quotes,valid):
    assert constraints.grounded(text,quotes)==valid
    assert (not list(arithmetic.problems(text)))==valid

def test_adjacent_correction():
    import paired_review as pr
    lines=["A uses CPU.","B uses GPU."]
    assert pr.cited_span("A uses CPU. B uses GPU.",lines,{1,2})
    assert not pr.cited_span("A uses CPU. B uses GPU.",lines,{1})
    assert not pr.cited_span("A uses CPU. B uses GPU.",[lines[0],"Except when",lines[1]],{1,3})
    assert not pr.cited_span("B uses GPU. A uses CPU.",lines,{1,2})

@pytest.mark.parametrize("text,quotes,valid",[
    ("10 W / 20 W = 50%/s",["10 W and 20 W"],False),
    ("10 W / 20 W = 50% / V",["10 W and 20 W"],False),
    ("100 ms - 80 ms = 20 ms⁻¹",["100 ms and 80 ms"],False),
    ("10 / 20 = 50 percent",["10 and 20"],True),
    ("10 / 20 = 0.5 percent",["10 and 20"],False),
    ("10 / 20 = 50%",["10 and 20"],True),
    ("10 / 20 = 0.5%",["10 and 20"],False)])
def test_percent_result(text,quotes,valid):
    assert constraints.grounded(text,quotes)==valid
    assert (not list(arithmetic.problems(text)))==valid

def test_percent_dimensions():
    assert not constraints.grounded("50%/s",["50%"])
    assert constraints.grounded("50 percent",["50%"])

def test_citation_pair():
    import cloud_review
    task={"citation_links":[dict(line=1,number="1",status="linked",excerpt="A"),dict(line=1,number="2",status="linked")]}
    for number,quote in [("1","B [2]"),("2","B [2]"),("1","A [1]. B [2]")]:
        with pytest.raises(ValueError):
            cloud_review.citation_support(task,[dict(label="F",evidence=[dict(line=1,number=number,quote=quote)])],[quote])
    cloud_review.citation_support(task,[dict(label="F",evidence=[dict(line=1,number="1",quote="A [1]")])],["A [1]. B [2]."])

def test_paired_instruction_binding(monkeypatch):
    import paired_review as pr
    doc=dict(paper="a",lines=["A claim."],comments={"x":"A claim."})
    old=pr.packets([doc])
    monkeypatch.setattr(pr,"SPAN_RULE","changed")
    for k,view in pr.packets([doc]).items():
        assert view["packets"][0]["batch"]!=old[k]["packets"][0]["batch"]

@pytest.mark.parametrize("mark",["[2-4]","[2–4]","[2,4]","[2]"])
def test_mixed_marker(mark):
    import cloud_review
    task={"citation_links":[dict(line=1,number="1",status="linked",excerpt="A")]}
    with pytest.raises(ValueError):
        cloud_review.citation_support(task,[dict(label="T",evidence=[dict(line=1,number="1",quote="A [1] and B "+mark)])],["A [1] and B "+mark])

@pytest.mark.parametrize("text",["10 W / 20 W = 50 percent per second","10 W / 20 W = 50% per second",
                                "100 ms - 80 ms = 20 ms per volt"])
def test_rate_tail(text):
    assert list(arithmetic.problems(text))
    assert not constraints.grounded(text,["10 W and 20 W. 100 ms and 80 ms"])
    assert not constraints.grounded("50 percent per second",["50%"])

def test_omission_request():
    from astra_review import request_only
    assert request_only("Why did the authors omit the control?")

def test_no_duplicate_failure():
    for unit in ("%", " percent"):
        assert len(list(arithmetic.problems("1/4 = 35"+unit)))==1

@pytest.mark.parametrize("end",["50%/s","50 percent per second","50% V","50%","50 percent"])
def test_parentheses(end):
    valid=end in {"50%","50 percent"}
    for lhs in ("(10 / 20)","10 / 20"):
        text=lhs+" = "+end
        assert (not list(arithmetic.problems(text)))==valid
        assert constraints.grounded(text,["10 and 20"])==valid

@pytest.mark.parametrize("join",["–","-",", "," to "," "," and "," or "," & "])
def test_cropped_marker(join):
    from cloud_review import standalone_marker
    line="A [1]"+join+"[4]."
    assert not standalone_marker(line,"A [1]","1")
    assert not standalone_marker(line,"[4]","4")
    assert standalone_marker("A [1]. B [4].","A [1]","1")

@pytest.mark.parametrize("lhs",["10 W / 20 W","(10 W / 20 W)","((10 W / 20 W))"])
@pytest.mark.parametrize("value",["50%","50%/s","55%"])
def test_parenthesized_dimensions(lhs,value):
    text=lhs+" = "+value
    assert (not list(arithmetic.problems(text)))==(value=="50%")
    for suffix in (""," and "+value):
        assert constraints.grounded(text,["10 W and 20 W"+suffix])==(value=="50%")

def test_separate_citations():
    from cloud_review import standalone_marker
    assert standalone_marker("A [1] and B [4].","A [1]","1")
    assert standalone_marker("A [1] and B [4].","B [4]","4")

@pytest.mark.parametrize("unit",["N m","W h","W s"])
def test_implicit_unit_product(unit):
    base=unit[0]
    text=f"10 {base} - 2 {base} = 8 "
    quotes=[f"10 {base} and 2 {base}"]
    assert list(arithmetic.problems(text+unit))
    assert not constraints.grounded(text+unit,quotes)
    assert not list(arithmetic.problems(text+base+" under load."))

@pytest.mark.parametrize("inquiry",["Investigate whether","Examine if","Find out whether"])
def test_inquiry(inquiry):
    import astra_review
    text=inquiry+" the baseline is missing."
    assert astra_review.request_only(text,"the baseline is missing")
    assert not astra_review.request_only(text+" The table lacks seeds.","The table lacks seeds.")

@pytest.mark.parametrize("mark",["?", "？", "؟", "."])
def test_source_interrogatives(mark):
    import reasoning
    lines=["One participant failed to respond"+mark,
           "If treatment is effective, then mortality falls"+mark,"Treatment is effective."]
    result=reasoning.evaluate([dict(paper="p",lines=lines,comments={"a":"All participants responded.","b":"Mortality falls."})])
    expected=["contradicted","supported"] if mark=="." else ["insufficient"]*2
    assert [r["verdict"] for r in result["claims"]]==expected

def test_change_derivation():
    assert not constraints.grounded("Latency fell by 10% from 100 to 80.",["100 and 80"])
    assert constraints.grounded("Latency fell by 20% from 100 to 80.",["100 and 80"])

@pytest.mark.parametrize("source",["Why? Accuracy was 80%.","Accuracy was 80%. Why?","Accuracy was 80%?"])
def test_independent_question_sentence(source):
    import reasoning
    lines=["Heading",source]
    edges=reasoning.resolve("Accuracy was 90%.",lines,reasoning.facts(lines))
    if source=="Accuracy was 80%?":
        assert not edges
    else:
        assert any(e["verdict"]=="contradicted" and e["lines"]==[2] for e in edges)

@pytest.mark.parametrize("sep",["%"," percent"])
def test_rate_scale(sep):
    expr="10 W / 20 W = 50"+sep
    for word in ("per","at"):
        text=expr+" "+word+" 100 ms"
        assert bool(list(arithmetic.problems(text)))==(word=="per")
        assert constraints.grounded(text,["10 W and 20 W at 100 ms"])==(word=="at")

def test_numeric_locations():
    lines=["Power was 5 W.","Power was 5 W."]
    first=dict(line=1,quote="Power was 5 W.")
    for i in (1,2):
        quotes=constraints.located_quotes(lines,[first,dict(line=i,quote="5 W")])
        assert constraints.grounded("5 W + 5 W = 10 W",quotes,located=True)==(i==2)
    quotes=constraints.located_quotes(lines,[first,dict(first,line=2)])
    assert constraints.grounded("5 W + 5 W = 10 W",quotes,located=True)

@pytest.mark.parametrize("hedge",["might be","may be","could be","was"])
def test_modal_measurements(hedge):
    import reasoning
    lines=[f"Latency {hedge} 20 ms."]
    edges=reasoning.resolve(f"Latency {hedge} 10 ms.",lines,reasoning.facts(lines))
    assert any(e["verdict"]=="contradicted" for e in edges)==(hedge=="was")

@pytest.mark.parametrize("reading,expected",[("1 mHz","contradicted"),("1000000000 mHz","supported")])
def test_frequency_case(reading,expected):
    import reasoning
    source="The frequency was 1 MHz."
    claim="The frequency was "+reading+"."
    result=reasoning.evaluate([dict(paper="p",lines=[source],comments={"r":claim})])
    assert result["claims"][0]["verdict"]==expected
    assert bool(list(reasoning.audit(["Abstract",source,"Results",claim])))==(expected=="contradicted")

def test_shared_line_fact_provenance():
    import reasoning
    lines=["If the flag is set, then the lamp is on. The flag is set."]
    edges=reasoning.resolve("The lamp is on.",lines,reasoning.facts(lines))
    assert edges[0]["kind"]=="inference" and edges[0]["lines"]==[1]
    for suffix in (""," Why?"):
        lines=["Accuracy was 80%. Latency was 20 ms."+suffix]
        assert reasoning.resolve("Latency was 10 ms.",lines,reasoning.facts(lines))[0]["verdict"]=="contradicted"

def test_separate_proposition_dependencies():
    from reasoning import facts, resolve
    lines=["Accuracy was 80%. Latency was 20 ms.","Accuracy was not 80%.",
           "If latency was 20 ms, then response was fast."]
    edges=resolve("Response was fast.",lines,facts(lines))
    assert edges[0]["kind"]=="inference" and edges[0]["lines"]==[1,3]
    lines.append("Latency was not 20 ms.")
    assert not resolve("Response was fast.",lines,facts(lines))

@pytest.mark.parametrize("template",["less than {} ms","not {} ms","{} ms or less","below {} ms","{} ms or higher","at least {} ms"])
def test_compatible_measurements(template):
    from reasoning import facts,resolve,audit
    line="Latency was "+template+"."
    assert not resolve(line.format(20),[line.format(10)],facts([line.format(10)]))
    assert not list(audit(["Abstract",line.format(20),"Results",line.format(10)]))

@pytest.mark.parametrize("join",[" / ","/"," per "])
def test_compound_context_case(join):
    from reasoning import facts,resolve,audit
    a="Output was 1 W"+join+"mA."
    b="Output was 1 W"+join+"MA."
    assert not resolve(a,[b],facts([b]))
    assert not list(audit(["Abstract",a,"Results",b.replace("1 W","1000000000 W")]))

def test_concrete_extreme():
    from reasoning import resolve,facts
    lines=["Maximum latency was 20 ms."]
    assert resolve("Maximum latency was 10 ms.",lines,facts(lines))[0]["verdict"]=="contradicted"

@pytest.mark.parametrize("modal",["should","would","must","shall","ought to"])
def test_recommendations_are_not_measurements(modal):
    from reasoning import resolve,facts,audit
    line=f"Latency {modal} be 20 ms."
    assert not resolve(line.replace("20","10"),[line],facts([line]))
    assert not list(audit(["Abstract",line,"Results",line.replace("20","10")]))
    mixed=[line+" Accuracy was 80%."]
    assert resolve("Accuracy was 90%.",mixed,facts(mixed))[0]["verdict"]=="contradicted"

@pytest.mark.parametrize("unit",["MA²","V MA","MA^2"])
def test_composite_literal_case(unit):
    from reasoning import evaluate
    line="Output was 1 "+unit+"."
    row=evaluate([dict(paper="p",lines=[line],comments={"a":line,"b":line.replace("MA","mA")})])
    assert [r["verdict"] for r in row["claims"]]==["supported","insufficient"]

def test_conflicting_dependency():
    from reasoning import resolve,facts
    lines=["Latency was 20 ms. The flag is set.","Latency was 10 ms.",
           "If latency was 20 ms, then response was fast.",
           "If response was fast, then the limit is met.",
           "If the flag is set, then logging is active."]
    known=facts(lines)
    assert not resolve("The limit is met.",lines,known)
    assert not resolve("Response was fast.",lines,known)
    assert resolve("Logging is active.",lines,known)[0]["verdict"]=="supported"
    lines[1]="Latency was 0.02 seconds."
    assert resolve("The limit is met.",lines,facts(lines))[0]["verdict"]=="supported"
