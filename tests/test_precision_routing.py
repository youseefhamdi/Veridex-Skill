import json
from test_review_skill import session
import precision


def test_backup_and_profile(session,tmp_path):
    root,run=session
    paper=tmp_path/"source.md"
    paper.write_text("Accuracy was measured on 500 cases.\nOur results suggest that exposure predicts risk.")
    run(f"init {paper} --force --contracts")
    first=json.loads(run("screen"))
    assert first["secondary"][0]["line"]==1
    assert first["candidates"][0]["line"]==2
    assert first["unanchored_lines"]==[1,2]
    run("screen_exclude "+first["secondary"][0]["id"]+" --reason procedure")
    assert json.loads(run("screen"))["unanchored_lines"]==[2]
    run("profile --domain biology --abstract")
    current=json.loads(run("screen"))
    assert current==json.loads(run("host_plan"))["tasks"]["synthesis"]["input"]["screening"]
    assert current["candidates"][-1]["line"]==2


def test_disputed_absence(session,tmp_path):
    root,run=session
    paper=tmp_path/"source.md"
    paper.write_text("The evaluation reports latency.\nRobustness checks are reported for validation.")
    run(f"init {paper} --force")
    run("profile --domain ml")
    run('add_claim --text "The evaluation reports latency" --section Results --claim_type empirical')
    run('outline --section weaknesses --content "The evaluation does not include robustness checks for deployment" --claims C1')
    command=('verify W1 C1 --line 1 --quote "The evaluation reports latency." '
             '--verdict supported --challenge "Validation only" --rationale "No deployment data"')
    run(command,"Review possible counterevidence")
    passage=json.loads(run("challenge W1"))[0][0]
    run(command+f' --counter-line 2 --counter-quote "{passage["quote"]}"')
    plan=json.loads(run("host_plan"))
    answers={key:dict(status="supported",finding="Checked manuscript",spans=[]) for key in plan["tasks"]}
    path=root/"answers.json"
    def submit(error=None):
        path.write_text(json.dumps(dict(host="fixture",plan=plan["plan"],budget=12,answers=answers)))
        run(f"host_review --answers {path}",error)
    submit("strongest rebuttal")
    response=dict(outcome="sustained",alternative="Reported for validation",resolution="Different population",line=2,quote="invented")
    answers["W1/C1"]["rebuttal"]=response
    submit("competing passage exactly")
    response["quote"]=passage["quote"]
    submit()


def test_unrelated_terms():
    assert not precision.challenges("No clear improvement.",["We measured an improvement."])
    assert not precision.challenges("Authors did not include robustness checks.",["References","Robustness checks."])
    assert not precision.challenges("Authors did not include robustness checks.",["No robustness checks."])
