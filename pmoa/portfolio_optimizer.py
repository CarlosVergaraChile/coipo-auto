"""Deterministic portfolio assignment; no model calls or dispatch side effects."""
from ortools.sat.python import cp_model

def optimize(tasks, agents, completed=(), blocked=()):
    model = cp_model.CpModel()
    done, unavailable = set(completed), set(blocked)
    choices = {}
    for t in tasks:
        if t["id"] in done or not set(t.get("depends", [])) <= done:
            continue
        for a in agents:
            if a["id"] in unavailable or not a.get("verified_free", False):
                continue
            if t["capability"] in a["capabilities"]:
                choices[t["id"], a["id"]] = model.NewBoolVar(f'{t["id"]}:{a["id"]}')
    for t in tasks:
        model.Add(sum(v for (tid, aid), v in choices.items() if tid == t["id"]) <= 1)
    for a in agents:
        model.Add(sum(v for (tid, aid), v in choices.items() if aid == a["id"]) <= a["capacity"])
    weights = {t["id"]: int(t["value"]) for t in tasks}
    model.Maximize(sum(weights[tid]*v for (tid, aid), v in choices.items()))
    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = 1
    solver.parameters.max_time_in_seconds = 5
    status = solver.Solve(model)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return []
    return sorted((tid, aid) for (tid, aid), v in choices.items() if solver.Value(v))
