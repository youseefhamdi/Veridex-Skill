"""Build checked host replies for the synthetic matched timing fixtures only."""
import json


def check_timing_report(root, run, prefix=None):
    prefix = prefix or str(root)
    run(f"proofread --output {prefix}/timing-proof.json")
    plan = json.loads((root/"timing-proof.json").read_text())
    assert "100 ms" in str(plan["anchors"])
    checks = {}
    for key, item in plan["dependencies"].items():
        check = dict(supported=True, references=item["references"],
                     reason="The matched 100 and 80 ms measurements establish the timing comparison.",
                     countercheck="Matched input conditions exclude a different batch size.")
        if key.startswith("summary/"):
            check["support"] = {ref:dict(anchor=plan["anchors"][ref],
                                        inference="The quoted baseline is the comparison timing.")
                                for ref in item["references"]}
        checks[key] = check
    (root/"timing-checked.json").write_text(json.dumps(dict(plan=plan, checks=checks)))
    run(f"proofread --reply {prefix}/timing-checked.json")
