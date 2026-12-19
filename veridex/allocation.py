"""Deterministic 0/1 knapsack for extra checks. Required coverage stays outside this budget."""
import re
from collections import Counter
from math import ceil, log


def select(tasks, budget):
    if type(budget) is not int or not 0 <= budget <= 10000:
        raise ValueError("Use an integer review budget in 0..10000")
    best = [(0, ()) for _ in range(budget+1)]
    for name, cost, utility in sorted(tasks):
        if type(cost) is not int or cost < 1 or type(utility) is not int or utility < 0:
            raise ValueError("Expected positive integer cost and nonnegative integer utility")
        for cap in range(budget, cost-1, -1):
            score, picks = best[cap-cost]
            if score+utility > best[cap][0]:
                best[cap] = (score+utility, picks+(name,))
    return best[budget]


def prioritize(pages, query, budget):
    def terms(text):
        return set(re.findall(r"[^\W_]{4,}|\d+(?:\.\d+)?", text.casefold()))
    target = terms(query) - set("that from this their with have were when than under these which".split())
    vocab = [terms(text) for text in pages]
    freq = Counter(t for row in vocab for t in target & row)
    tasks = []
    for i, (text, words) in enumerate(zip(pages,vocab),1):
        relevance = sum(round(10*log((len(pages)+1)/freq[t])) for t in target & words)
        markers = sum(bool(words & group) for group in [
            {"theorem","proof","lemma"}, {"confidence","variance","significance"},
            {"table","figure","appendix"}, {"limitations","assumptions","ablation"}])
        cost = max(1,ceil(len(text)/2000))
        tasks.append((i,cost, relevance + 3*markers))
    utility, selected = select(tasks,budget)
    return dict(extra_pages=list(selected), estimated_cost=sum(c for i,c,_ in tasks if i in selected),
                budget=budget, heuristic_utility=utility, required_pages=len(pages))


def cover(tasks, budget, *, required=()):
    """Exact grouped knapsack. Maximize distinct weaknesses, points, then utility.

    Each tuple has (task_id, cost, utility, point_id). For each exact cost keep
    separate states for no selection and a nonempty selection in the current
    group. Future groups only need the best completed state at that cost.
    """
    if type(budget) is not int or not 0 <= budget <= 500:
        raise ValueError("Expected integer budget in 0..500")
    required = set(required)
    groups, seen = {}, set()
    for name, cost, value, point in tasks:
        if name in seen or type(cost) is not int or cost < 1 or type(value) is not int or value < 0:
            raise ValueError("Expected unique challenges with positive cost and nonnegative utility")
        seen.add(name)
        groups.setdefault(point, []).append((name, cost, value))
    if not required <= seen:
        raise ValueError("Required challenge missing from candidate set")
    # Objective vector followed by the deterministic selection for reconstruction.
    forced = [(name,cost,value,point) for point,group in groups.items()
              for name,cost,value in group if name in required]
    cost_floor = sum(t[1] for t in forced)
    if cost_floor > budget:
        raise ValueError(f"Disputed challenges require a budget of at least {cost_floor}")
    covered = {t[3] for t in forced}
    base = (sum(p.startswith("W") for p in covered), len(covered), sum(t[2] for t in forced))
    best = {cost_floor: (base, tuple(sorted(required)))}
    for point, group in sorted(groups.items()):
        used = {}
        for name, cost, value in sorted(group):
            if name in required:
                continue
            for spent in range(budget-cost, cost_floor-1, -1):
                for table, first in ((best, int(point not in covered)), (used, 0)):
                    if spent not in table:
                        continue
                    (weak, distinct, score), ids = table[spent]
                    objective = (weak + first*point.startswith("W"), distinct+first, score+value)
                    target = spent+cost
                    if target not in used or objective > used[target][0]:
                        used[target] = objective, ids+(name,)
        for spent, candidate in used.items():
            if spent not in best or candidate[0] > best[spent][0]:
                best[spent] = candidate
    return best[max(best, key=lambda spent: (best[spent][0], -spent))]


def coverage_floor(tasks, required=()):
    """Exact budget thresholds for hitting each eligible group at least once."""
    forced = set(required)
    fixed = sum(cost for key,cost,_,_ in tasks if key in forced)
    covered = {point for key,_,_,point in tasks if key in forced}
    cheapest = {}
    for _,cost,_,point in tasks:
        if point not in covered:
            cheapest[point] = min(cost, cheapest.get(point, cost))
    return dict(disputes=fixed, weaknesses=fixed+sum(c for p,c in cheapest.items() if p.startswith("W")),
                points=fixed+sum(cheapest.values()))


def risk(assertion):
    """Additional loss weights for quantitative, causal and universal assertions."""
    quantities = len(re.findall(r"\d+(?:\.\d+)?", assertion))
    scope = re.search(r"\b(always|never|all|causes?|guarantees?|significant(?:ly)?|optimal)\b", assertion, re.I)
    return min(quantities,3)*2 + 4*bool(scope)
