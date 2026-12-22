"""Plan → approve → apply for command-line assistants. See docs/command-line-assistants.md."""

from . import changes
from .errors import BridgeError
from .local_approval import Approvals, iso
from .permissions import SessionPolicy, mutation_capability
from .tools import dispatch, validate_call


WRITE_TOOLS = ('things_create_task', 'things_create_tasks', 'things_update_task', 'things_complete_task',
               'things_create_project', 'things_create_area', 'things_create_tag',
               'things_delete_task', 'things_delete_project', 'things_restore_task', 'things_restore_project',
               'things_update_project', 'things_update_area', 'things_update_tag', 'things_create_task_under_heading',
               'things_create_project_with_headings')
# blockers that only say "not approved yet"; approval is what apply adds.
PERMISSION_BLOCKERS = frozenset({'READ_ONLY', 'APPROVAL_REQUIRED', 'APPROVAL_UNAVAILABLE', 'PERMISSION_SCOPE',
                                 'PERMISSION_EXPIRED', 'PERMISSION_REVOKED'})
MAX_STEPS = 25
TITLE_CHARS = 80


def _quote(text):
    text = str(text).replace('\n', ' ')
    return '"' + (text if len(text) <= TITLE_CHARS else text[:TITLE_CHARS - 1] + '…') + '"'


def _where(preview, destination, fields=None):
    resolved = preview.get('destination') if isinstance(preview.get('destination'), dict) else None
    if destination in (None, {'kind': 'builtin', 'id': 'Inbox'}):
        return '' if (fields or {}).get('when') else ' in Inbox'
    name = (resolved or {}).get('name')
    return f" in {destination['kind']} {_quote(name)}" if name else f" in {destination['kind']} {destination['id']}"


def _count(n, noun):
    return f"{n} {noun}" + ("" if n == 1 else "s")


def _extras(fields):
    parts = []
    if fields.get('deadline'):
        parts.append('deadline ' + fields['deadline'])
    if fields.get('when'):
        lists = {'today': 'in Today', 'evening': 'in This Evening', 'anytime': 'in Anytime', 'someday': 'in Someday'}
        parts.append(lists.get(fields['when'], 'starts ' + fields['when']))
    if fields.get('tags'):
        parts.append('tags ' + ', '.join(fields['tags']))
    if fields.get('checklist'):
        parts.append(_count(len(fields['checklist']), 'checklist item'))
    if fields.get('notes'):
        parts.append('with notes')
    return f" ({'; '.join(parts)})" if parts else ''


def _task_title(service, task_id):
    body, failed = dispatch(service, 'things_get_task', {'id': task_id, 'include_notes': False})
    return _quote(body['task']['title']) if not failed else task_id


def _when_phrase(value):
    lists = {'today': 'move to Today', 'anytime': 'move to Anytime', 'someday': 'move to Someday',
             'evening': 'put in This Evening'}
    return lists.get(value, 'schedule ' + str(value))


def _collection_name(service, kind, id):
    try:
        body, failed = dispatch(service, 'things_get_collection', {'kind': kind, 'id': id})
        return _quote(body['collection']['name']) if not failed else id
    except Exception:
        return id


def _area_name(service, area_id):
    return _collection_name(service, 'area', area_id)


def describe(service, name, args, preview):
    """A one-line, human-readable statement of what the step will change."""
    fields = args.get('fields', {})
    if name == 'things_create_task':
        return f"Create task {_quote(fields['title'])}{_where(preview, args.get('destination'), fields)}{_extras(fields)}"
    if name == 'things_create_tasks':
        items = [f"{_quote(t['fields']['title'])}{_extras(t['fields'])}" for t in args['tasks']]
        return f"Create {len(items)} tasks: " + '; '.join(items)
    if name == 'things_complete_task':
        return f"Complete task {_task_title(service, args['id'])}"
    if name == 'things_delete_task':
        return f"Delete task {_quote(preview['task']['title'])} (moves to Things' Trash)"
    if name in ('things_restore_task', 'things_restore_project'):
        kind = 'task' if name == 'things_restore_task' else 'project'
        item = preview[kind]
        return (f"Put back {kind} {_quote(item.get('title') or item.get('name'))} from Trash "
                f"to {preview['restored_to']}" + (' (was in This Evening)' if preview.get('not_restored') else ''))
    if name == 'things_delete_project':
        contents = preview.get('contents') or {}
        def count(n, noun):
            return f"{n} {noun}" + ("" if n == 1 else "s")
        parts = [count(contents.get('tasks', 0), 'task')]
        if contents.get('headings'):
            parts.append(count(contents['headings'], 'heading'))
        inside = (", with " + " and ".join(parts) + " inside") if contents.get('total') else ', empty'
        return f"Delete project {_quote(preview['project']['name'])}{inside} (moves to Things' Trash)"
    if name == 'things_create_project_with_headings':
        project = preview['project']
        tags = {tag for item in (project, *preview.get('items', ())) for tag in item.get('tags', ())}
        tagged = ', using ' + _count(len(tags), 'tag') if tags else ''
        where = ' in ' + _area_name(service, preview['area_id']) if preview.get('area_id') else ''
        start = ' ' + _when_phrase(project['when']).replace('move to', 'in') if project.get('when') else ''
        return (f"Create project {_quote(project['title'])}{where}{start} with {_count(preview['headings'], 'heading')} "
                f"and {_count(preview['tasks'], 'task')}{tagged}")
    if name == 'things_create_task_under_heading':
        return (f"Create task {_quote(fields['title'])} under heading {_quote(preview['destination']['title'])}"
                f"{_extras(fields)}")
    if name == 'things_update_area':
        title = _quote(preview['area']['name'])
        if 'title' in fields:
            return f"Rename area {title} to {_quote(fields['title'])}"
        return f"Set tags of area {title} to " + (', '.join(fields['tags']) if fields['tags'] else 'none')
    if name == 'things_update_tag':
        title = _quote(preview['tag']['name'])
        if 'title' in fields:
            used = preview['used_by']
            return (f"Rename tag {title} to {_quote(fields['title'])} "
                    f"(on {_count(used['tasks'], 'task')} and {_count(used['projects'], 'project')})")
        return f"Put tag {title} under tag {_quote(preview['new_parent']['name'])} (only Things itself can undo this)"
    if name == 'things_update_project':
        title = _quote(preview['project']['name'])
        open_tasks = (preview.get('contents') or {}).get('open_tasks', 0)
        if 'status' in fields:
            verb = {'completed': 'Complete', 'canceled': 'Cancel', 'open': 'Reopen'}[fields['status']]
            tail = ''
            if fields['status'] != 'open' and open_tasks:
                tail = f" and its {open_tasks} open task" + ('' if open_tasks == 1 else 's')
            return f"{verb} project {title}{tail}"
        changes = []
        for key, value in fields.items():
            if key == 'title':
                changes.append('rename to ' + _quote(value))
            elif key == 'notes':
                changes.append('replace notes' if value else 'clear notes')
            elif key == 'tags':
                changes.append('set tags to ' + (', '.join(value) if value else 'none'))
            elif key == 'deadline':
                changes.append('set deadline ' + value if value else 'clear deadline')
            elif key == 'when':
                changes.append(_when_phrase(value))
            elif key == 'area_id':
                changes.append('move into area ' + _area_name(service, value) if value else 'take out of its area')
        return f"Update project {title}: " + ', '.join(changes)
    if name == 'things_update_task':
        title = _task_title(service, args['id'])
        if 'status' in fields:
            return f"Mark task {title} {fields['status']}"
        changes = []
        for key, value in fields.items():
            if key == 'title':
                changes.append('rename to ' + _quote(value))
            elif key == 'notes':
                changes.append('replace notes' if value else 'clear notes')
            elif key == 'tags':
                changes.append('set tags to ' + (', '.join(value) if value else 'none'))
            elif key == 'deadline':
                changes.append('set deadline ' + value if value else 'clear deadline')
            elif key == 'when':
                changes.append(_when_phrase(value) if value else 'clear schedule')
            elif key == 'project_id':
                changes.append('move to project ' + _collection_name(service, 'project', value))
            elif key == 'destination':
                changes.append('move to ' + str(value.get('id')))
            elif key == 'area_id':
                changes.append('move into area ' + _area_name(service, value) if value else 'take out of its area')
        return f"Update task {title}: " + ', '.join(changes)
    if name == 'things_create_project':
        place = f" in area {args['area_id']}" if args.get('area_id') else ''
        return f"Create project {_quote(fields['title'])}{place}"
    if name == 'things_create_area':
        return f"Create area {_quote(fields['title'])}"
    return f"Create tag {_quote(fields['title'])}"


def _steps(request):
    if isinstance(request, dict) and set(request) == {'steps'} and changes.is_change(request['steps']):
        # the general step format of things_change.
        validate_call('things_change', request)
        return request['steps']
    if not isinstance(request, dict) or set(request) != {'steps'} or not isinstance(request['steps'], list):
        raise BridgeError('INVALID_INPUT', 'Provide {"steps": [{"tool": ..., "arguments": {...}}, ...]}.')
    if not 1 <= len(request['steps']) <= MAX_STEPS:
        raise BridgeError('INVALID_INPUT', f'A plan has 1-{MAX_STEPS} steps.')
    steps = []
    for index, step in enumerate(request['steps']):
        if (not isinstance(step, dict) or set(step) - {'tool', 'arguments'} or step.get('tool') not in WRITE_TOOLS
                or not isinstance(step.get('arguments'), dict)):
            raise BridgeError('INVALID_INPUT', f'Step {index + 1}: use a write tool ({", ".join(WRITE_TOOLS)}) with an arguments object.')
        arguments = dict(step['arguments'])
        if arguments.pop('execution', 'preview') != 'preview':
            raise BridgeError('INVALID_INPUT', f'Step {index + 1}: omit execution; apply executes the plan.')
        steps.append({'tool': step['tool'], 'arguments': arguments})
    return steps


def review(service, steps):
    """Validate and preview every step against live Things. Reads only."""
    reviewed = []
    for index, step in enumerate(steps, 1):
        name, arguments = step['tool'], {**step['arguments'], 'execution': 'preview'}
        try:
            validate_call(name, arguments)
        except BridgeError as error:
            raise BridgeError(error.code, f'Step {index}: {error.message}') from None
        preview, failed = dispatch(service, name, arguments)
        if failed:
            error = preview.get('error', {})
            raise BridgeError(error.get('code', 'PLAN_INVALID'), f"Step {index}: {error.get('message', 'preview failed')}")
        blockers = sorted(set(preview.get('execution_blockers', [])) - PERMISSION_BLOCKERS)
        if blockers:
            raise BridgeError('PLAN_BLOCKED', f"Step {index} cannot be executed: {', '.join(blockers)}.")
        reviewed.append({'tool': name, 'arguments': step['arguments'],
                         'capability': mutation_capability(name, arguments),
                         'summary': describe(service, name, step['arguments'], preview), 'preview': preview})
    return reviewed


def _require_writable(service):
    policy = service.policy
    if not isinstance(policy, SessionPolicy):
        raise BridgeError('APPROVAL_UNAVAILABLE', 'Approved execution needs the permission-managed service.')
    if policy.startup_profile == 'read-only':
        raise BridgeError('READ_ONLY', 'This environment locks Things to read-only (THINGS_PERMISSION_PROFILE or '
                          'THINGS_ALLOW_WRITES=false). Approvals cannot lift that lock.')


def plan(service, request, approvals=None):
    approvals = approvals or Approvals()
    steps = _steps(request)
    if changes.is_change(steps):
        prepared = changes.prepare(service, steps)
        preview, capabilities = changes.public_preview(prepared), changes.capabilities(prepared)
        saved = approvals.save_plan(steps)
        return {'outcome': 'planned', 'plan_id': saved['id'], 'expires_at': iso(saved['expires_at']), 'mutated': False,
                'capabilities': capabilities,
                'approval': 'not_needed' if not capabilities else 'covered_by_session' if approvals.session_covers(capabilities) else 'touch_id_on_apply',
                'changes': [step['change'] for step in preview['changes']], 'previews': preview['changes'],
                'next': f"things3-everywhere apply {saved['id']}"}
    reviewed = review(service, steps)
    capabilities = sorted({step['capability'] for step in reviewed})
    saved = approvals.save_plan(steps)
    return {'outcome': 'planned', 'plan_id': saved['id'], 'expires_at': iso(saved['expires_at']),
            'mutated': False, 'capabilities': capabilities,
            'approval': 'covered_by_session' if approvals.session_covers(capabilities) else 'touch_id_on_apply',
            'changes': [step['summary'] for step in reviewed],
            'previews': [step['preview'] for step in reviewed],
            'next': f"things3-everywhere apply {saved['id']}"}


def _execute(service, step):
    policy = service.policy
    name, arguments = step['tool'], {**step['arguments'], 'execution': 'execute'}
    count = len(arguments['tasks']) if name == 'things_create_tasks' else 1
    permit, _ = policy.plan(step['capability'], count)
    with policy.use(permit):
        return dispatch(service, name, arguments)


def apply(service, plan_id, approvals=None):
    approvals = approvals or Approvals()
    _require_writable(service)
    with approvals.exclusive():
        saved = approvals.load_plan(plan_id)
        # never trust the stored file's descriptions: re-review the exact steps now.
        if changes.is_change(saved['steps']):
            return _apply_changes(service, plan_id, _steps({'steps': saved['steps']}), approvals)
        reviewed = review(service, _steps({'steps': saved['steps']}))
        capabilities = sorted({step['capability'] for step in reviewed})
        policy = service.policy
        policy.request_scope(capabilities)
        if approvals.session_covers(capabilities):
            approval = 'session'
        else:
            approvals.approve_plan(plan_id, saved['steps'], [step['summary'] for step in reviewed],
                                   [step['capability'] for step in reviewed])
            approval = 'touch_id'
        approvals.consume(plan_id)
        policy.grant(policy.generation, capabilities, None)
        results, stopped = [], False
        for index, step in enumerate(reviewed, 1):
            entry = {'step': index, 'tool': step['tool'], 'change': step['summary']}
            if stopped:
                entry['outcome'] = 'not_attempted'
            elif approval == 'session' and not approvals.session_covers([step['capability']]):
                entry.update(outcome='not_attempted', reason='The session ended or expired before this step.')
                stopped = True
            else:
                body, failed = _execute(service, step)
                entry['outcome'] = 'failed' if failed else body.get('outcome', 'done')
                entry['result'] = body
                stopped = failed
            results.append(entry)
        policy.reduce('read-only')
    return {'plan_id': plan_id, 'approval': approval,
            'outcome': 'stopped' if stopped else 'completed', 'results': results,
            'note': 'Steps run in order and stop at the first failure. Never retry an uncertain step automatically.'}


def _apply_changes(service, plan_id, steps, approvals):
    prepared = changes.prepare(service, steps)
    capabilities, policy = changes.capabilities(prepared), service.policy
    if not capabilities:
        approvals.consume(plan_id)
        return {'plan_id': plan_id, 'approval': 'not_needed', **changes.execute(service, prepared, None)}
    policy.request_scope(capabilities)
    in_session = approvals.session_covers(capabilities)
    if not in_session:
        approvals.approve_plan(plan_id, steps, *changes.to_approve(prepared))
    approvals.consume(plan_id)
    policy.grant(policy.generation, capabilities, None)

    def permit_for(capability):
        if in_session and not approvals.session_covers([capability]):
            raise BridgeError('PERMISSION_EXPIRED', 'The session ended or expired before this change.')
        return policy.plan(capability, 1)[0]
    try:
        result = changes.execute(service, prepared, permit_for)
    finally:
        policy.reduce('read-only')
    return {'plan_id': plan_id, 'approval': 'session' if in_session else 'touch_id',
            'note': 'Steps run in order and stop at the first failure. Never retry an uncertain step automatically.', **result}


def execute_call(service, name, arguments, approvals=None):
    """A single `call ... execute` is allowed only inside an active Touch ID session."""
    approvals = approvals or Approvals()
    _require_writable(service)
    validate_call(name, arguments)
    capability = mutation_capability(name, arguments)
    with approvals.exclusive():
        if not approvals.session_covers([capability]):
            raise BridgeError('APPROVAL_REQUIRED',
                              'Writes need Touch ID. Put the change in a plan (things3-everywhere plan), then '
                              'apply it (things3-everywhere apply PLAN_ID), or ask the person to start a session.')
        policy = service.policy
        policy.grant(policy.request_scope([capability]), [capability], None)
        try:
            return _execute(service, {'tool': name, 'arguments': {k: v for k, v in arguments.items() if k != 'execution'},
                                      'capability': capability})
        finally:
            policy.reduce('read-only')
