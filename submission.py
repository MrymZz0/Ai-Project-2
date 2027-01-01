"""Implement the TODO functions for Project 2 using the Python standard library.

Keep the public function names and signatures. See support/API.md for the
complete contract. Leave the instance and other input data unchanged.
"""
from __future__ import annotations

def _by_id(items):
    return {item['id']: item for item in items}

def _closed_slots(instance):
    closed = {}
    for record in instance['closures']:
        closed.setdefault(record['room_id'], set()).update(record['slots'])
    return closed

def _exam_domain(instance, exam, instructors, closed):
    duration = exam['duration']
    teacher_slots = set(instructors[exam['instructor']]['available_slots'])
    common = set(exam['allowed_slots']) & teacher_slots
    required = set(exam['required_features'])
    rooms = [r for r in instance['rooms']
             if r['capacity'] >= exam['students'] and required <= set(r['features'])]
    room_slots = {r['id']: (common & set(r['available_slots'])) - closed.get(r['id'], set())
                  for r in rooms}
    return [[start, room['id']]
            for start in range(1, instance['num_slots'] - duration + 2)
            for room in rooms
            if all(t in room_slots[room['id']] for t in range(start, start + duration))]
def build_domains(instance):
    """Return each exam's domain in the required format and order."""
    instructors = _by_id(instance['instructors'])
    closed = _closed_slots(instance)
    return {exam['id']: _exam_domain(instance, exam, instructors, closed)
            for exam in instance['exams']}

def _is_value(value, domain):
    return (isinstance(value, list) and len(value) == 2
            and type(value[0]) is int and isinstance(value[1], str)
            and value in domain)

def pair_conflicts(instance, a, va, b, vb):
    exams = _by_id(instance['exams'])
    exam_a, exam_b = exams[a], exams[b]
    start = {a: va[0], b: vb[0]}
    end = {a: va[0] + exam_a['duration'], b: vb[0] + exam_b['duration']}
    overlap = max(start[a], start[b]) < min(end[a], end[b])

    conflicts = []
    if overlap:
        if va[1] == vb[1]:
            conflicts.append('room')
        if exam_a['instructor'] == exam_b['instructor']:
            conflicts.append('instructor')
        if set(exam_a['groups']) & set(exam_b['groups']):
            conflicts.append('students')

    for rule in instance['min_gaps']:
        if {rule['a'], rule['b']} == {a, b}:
            gap = rule['free_slots']
            if not (end[a] + gap <= start[b] or end[b] + gap <= start[a]):
                conflicts.append('gap')
                break

    for rule in instance['precedence']:
        first, second = rule['before'], rule['after']
        if {first, second} == {a, b} and end[first] + rule['free_slots'] > start[second]:
            conflicts.append(f'precedence:{first}>{second}')
    return conflicts
def _check_assignment(assignment, domains):
    if not isinstance(assignment, dict) or set(assignment) != set(domains):
        raise ValueError('assignment must contain exactly all exams')
    for exam, value in assignment.items():
        if not _is_value(value, domains[exam]):
            raise ValueError(f'invalid value for exam {exam}: {value!r}')
def _metrics(instance, hard, changed):
    n = len(instance['exams'])
    return {'hard_violations': hard, 'changed_exams': changed,
            'cost': (n + 1) * hard + changed}
def _full_metrics(instance, assignment):
    ids = [e['id'] for e in instance['exams']]
    hard = sum(len(pair_conflicts(instance, a, assignment[a], b, assignment[b]))
               for i, a in enumerate(ids) for b in ids[i + 1:])
    changed = sum(assignment[e] != instance['original_schedule'][e] for e in ids)
    return _metrics(instance, hard, changed)
def evaluate(instance, assignment):
    _check_assignment(assignment, build_domains(instance))
    return _full_metrics(instance, assignment)

def _move_metrics(instance, state, exam, new_value, current):
    old_value = state[exam]
    if new_value == old_value:
        return dict(current)
    hard = current['hard_violations']
    for other in instance['exams']:
        v = other['id']
        if v != exam:
            hard -= len(pair_conflicts(instance, exam, old_value, v, state[v]))
            hard += len(pair_conflicts(instance, exam, new_value, v, state[v]))
    reference = instance['original_schedule'][exam]
    changed = current['changed_exams'] + (new_value != reference) - (old_value != reference)
    return _metrics(instance, hard, changed)

def evaluate_move(instance, state, exam, new_value, current_metrics):
    exams = _by_id(instance['exams'])
    if exam not in exams:
        raise ValueError(f'unknown exam: {exam!r}')
    domain = _exam_domain(instance, exams[exam], _by_id(instance['instructors']),
                          _closed_slots(instance))
    if not _is_value(new_value, domain):
        raise ValueError(f'invalid value for exam {exam}: {new_value!r}')
    return _move_metrics(instance, state, exam, new_value, current_metrics)

def _compatible(instance, a, va, b, vb, stats=None):
    if stats is not None:
        stats['constraint_checks'] += 1
    return not pair_conflicts(instance, a, va, b, vb)

def _consistent(instance, exam, value, assignment, stats=None):
    return all(_compatible(instance, exam, value, other, other_value, stats)
               for other, other_value in assignment.items() if other != exam)

def _select_mrv(instance, assignment, domains, stats=None):
    best_exam, best_count = None, None
    for exam in instance['exams']:          # input order breaks ties
        name = exam['id']
        if name in assignment:
            continue
        count = sum(_consistent(instance, name, value, assignment, stats)
                    for value in domains[name])
        if best_count is None or count < best_count:
            best_exam, best_count = name, count
    return best_exam

def select_mrv(instance, assignment, domains):

    return _select_mrv(instance, assignment, domains)



def _forward_check(instance, assignment, domains, assigned_exam, stats=None):
    """Return a new domain map; the parent's lists are never modified."""
    value = assignment[assigned_exam]
    result = copy.deepcopy(domains)
    result[assigned_exam] = [list(value)]
    for exam in instance['exams']:
        name = exam['id']
        if name in assignment:
            continue
        kept = [other for other in result[name]
                if _compatible(instance, assigned_exam, value, name, other, stats)]
        if stats is not None:
            stats['pruned_values'] += len(result[name]) - len(kept)
        if not kept:
            return None
        result[name] = kept
    return result


def forward_check(instance, assignment, domains, assigned_exam):
    """Return pruned domains, or None if a domain is empty."""
    return _forward_check(instance, assignment, domains, assigned_exam)

def ac3(instance, domains):

    result = copy.deepcopy(domains)
    ids = [e['id'] for e in instance['exams']]
    if any(not result[x] for x in ids):
        return None
    queue = [(x, y) for x in ids for y in ids if x != y]
    queued = set(queue)
    head = 0
    while head < len(queue):
        x, y = queue[head]
        head += 1
        queued.discard((x, y))
        kept = [vx for vx in result[x]
                if any(_compatible(instance, x, vx, y, vy) for vy in result[y])]
        if len(kept) == len(result[x]):
            continue
        if not kept:
            return None
        result[x] = kept
        for z in ids:                       # re-check arcs pointing at x
            if z != x and z != y and (z, x) not in queued:
                queue.append((z, x))
                queued.add((z, x))
    return result


class _NodeBudget(Exception):
    pass


def _result(status, assignment, reason, metrics, stats, trace):
    return {'status': status, 'assignment': assignment, 'reason': reason,
            'metrics': metrics, 'stats': stats, 'trace': trace}


def _solve_csp(instance, method, cfg):
    stats = dict.fromkeys(STAT_NAMES, 0)
    trace = []
    use_mrv = 'mrv' in method
    use_fc = 'fc' in method
    ids = [e['id'] for e in instance['exams']]
    domains = build_domains(instance)

    def record(event, **data):
        if cfg['trace']:
            trace.append(copy.deepcopy({'event': event, **data}))

    def failed(status, reason):
        return _result(status, None, reason, None, stats, trace)

    if any(not domains[x] for x in ids):
        return failed('UNSAT', 'empty_domain')

    if method == 'bt_mrv_fc_ac3':
        refined = ac3(instance, domains)
        record('ac3', before=domains, after=refined)
        if refined is None:
            return failed('UNSAT', 'ac3_inconsistent')
        stats['ac3_pruned_values'] = sum(len(domains[x]) - len(refined[x]) for x in ids)
        domains = refined

    assignment = {}

    def backtrack(current):
        if stats['nodes'] >= cfg['max_nodes']:
            raise _NodeBudget
        stats['nodes'] += 1
        if len(assignment) == len(ids):
            return True

        if use_mrv:
            exam = _select_mrv(instance, assignment, current, stats)
        else:
            exam = next(x for x in ids if x not in assignment)
        record('select', assignment=assignment, domains=current, exam=exam)

        for value in current[exam]:
            # With forward checking every remaining value is already consistent.
            if not use_fc and not _consistent(instance, exam, value, assignment, stats):
                continue
            assignment[exam] = list(value)
            record('assign', exam=exam, value=value)
            child = current
            if use_fc:
                child = _forward_check(instance, assignment, current, exam, stats)
                record('forward_check', exam=exam, assignment=assignment,
                       before=current, after=child)
            if child is not None and backtrack(child):
                return True
            del assignment[exam]            # `current` is intact: domains restored
            record('undo', exam=exam)

        stats['backtracks'] += 1
        return False

    try:
        found = backtrack(domains)
    except _NodeBudget:
        return failed('STOPPED', 'node_budget')
    if not found:
        return failed('UNSAT', 'exhausted')
    solution = {x: assignment[x] for x in ids}
    return _result('SOLVED', solution, 'feasible', _full_metrics(instance, solution),
                   stats, trace)



def hill_step(instance, state):
    """Return the best strictly improving neighbor, or None if there is none."""
    # TODO: Implement this function.
    raise NotImplementedError('تابع hill_step را در submission.py تکمیل کنید.')


def _neighbor_count(state, domains):
    return sum(len(domain) - (state[exam] in domain) for exam, domain in domains.items())


def _neighbors(state, domains):
    """Yield (exam, value) moves in exam order, then domain order."""
    for exam, domain in domains.items():
        for value in domain:
            if value != state[exam]:
                yield exam, value


def _moved(state, exam, value):
    result = copy.deepcopy(state)
    result[exam] = list(value)
    return result



def _best_move(instance, state, domains, current):

    best = None
    for exam, value in _neighbors(state, domains):
        metrics = _move_metrics(instance, state, exam, value, current)
        if best is None or metrics['cost'] < best[2]['cost']:
            best = (exam, value, metrics)
    return best


def _random_move(state, domains, rng):

    total = _neighbor_count(state, domains)
    if total == 0:
        return None
    index = rng.randrange(total)
    for exam, domain in domains.items():
        size = len(domain) - (state[exam] in domain)
        if index < size:
            return exam, [v for v in domain if v != state[exam]][index]
        index -= size
    raise AssertionError('unreachable')


def hill_step(instance, state):

    domains = build_domains(instance)
    _check_assignment(state, domains)
    current = _full_metrics(instance, state)
    best = _best_move(instance, state, domains, current)
    if best is None or best[2]['cost'] >= current['cost']:
        return None
    return _moved(state, best[0], best[1])

def accept_move(delta, temperature, u):
    """Return a bool. Use a positive, finite temperature and u in [0, 1)."""
    # TODO: Implement this function.
    raise NotImplementedError('تابع accept_move را در submission.py تکمیل کنید.')


def solve(instance, method, config=None):
    """Run one of the methods defined in support/API.md.

    Required: bt, bt_mrv, bt_fc, bt_mrv_fc, hill_climbing, simulated_annealing.
    Bonus: bt_mrv_fc_ac3. See the API for budgets, result fields, and trace events.
    """
    # TODO: Implement this function.
    raise NotImplementedError('تابع solve را در submission.py تکمیل کنید.')


def ac3(instance, domains):
    """Bonus: Return arc-consistent domains or None if a domain becomes empty."""
    # TODO (optional): Implement AC-3.
    raise NotImplementedError('تابع ac3 را در submission.py تکمیل کنید.')


def repair_sequence(instance, closure_batches, config=None):
    """Repair the initial closure and then each additional batch in order.

    Call solve for each stage. Use the last successful timetable as the
    reference for counting changes in the next stage.
    """
    # TODO: Implement this function.
    raise NotImplementedError('تابع repair_sequence را در submission.py تکمیل کنید.')
