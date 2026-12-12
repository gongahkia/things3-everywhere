"""Exact normalization of the authorized manual-schema extensions."""
from copy import deepcopy


def resolved_constraints(operations, name):
    value = dict(operations[name]['constraints'])
    parent = value.pop('shared_contract', None)
    return {**resolved_constraints(operations, parent), **value} if parent else value


def before_ux(definitions):
    definitions = deepcopy(definitions)
    approved = [d for d in definitions if d['name'] == 'things_create_task_approved']
    evidence_updates = {
        'things_create_project': (
            'Historical Mac checks verified unfiled projects and title-only Area placement.',
            'Area-project execution is synthetically tested; live acceptance remains pending. Historical unfiled live acceptance is preserved.'),
        'things_create_area': (
            'Historical Mac checks verified empty Area creation.',
            'Execution is synthetically tested; live area creation remains unverified.'),
        'things_create_tag': (
            'Historical Mac checks verified top-level tag creation.',
            'Execution is synthetically tested; live tag creation remains unverified.'),
    }
    # some older baselines compose multiple normalization steps.
    for tool in definitions if approved else ():
        if tool['name'] == 'things_server_info':
            assert tool['inputSchema']['properties'].pop('compact') == {
                'type': 'boolean', 'default': False, 'description': 'Omit the capability catalog.'}
            suffix = ' Use compact=true for routine checks.'
            assert tool['description'].endswith(suffix)
            tool['description'] = tool['description'].removesuffix(suffix)
        if tool['name'] in evidence_updates:
            current, previous = evidence_updates[tool['name']]
            assert tool['description'].count(current) == 1
            tool['description'] = tool['description'].replace(current, previous)
        if tool['name'] == 'things_reveal_manual_change':
            assert tool['annotations']['readOnlyHint'] is False
            tool['annotations']['readOnlyHint'] = True
    if approved:
        assert len(approved) == 1
        assert set(approved[0]['inputSchema']['properties']) == {'fields', 'destination'}
        assert approved[0]['annotations']['readOnlyHint'] is False
        definitions.remove(approved[0])
    for tool in definitions:
        if tool['name'] == 'things_get_tasks' and 'include_membership' in tool['inputSchema']['properties']:
            assert tool['inputSchema']['properties'].pop('include_membership') == {
                'type': 'boolean', 'default': False,
                'description': 'Observe exact IDs in application, Logbook and top-level Trash to-do collections.'}
            before, extension = tool['description'].split(' Optional include_membership', 1)
            assert 'including for a missed ID' in extension
            tool['description'] = before
        if tool['name'] == 'things_list_collections' and 'include_open_counts' in tool['inputSchema']['properties']:
            assert tool['inputSchema']['properties'].pop('include_open_counts') == {
                'type': 'boolean', 'default': False,
                'description': 'Project discovery only: complete bounded open ordinary-task counts without task contents. Repeat on continuation.'}
            assert 'include_open_counts=true' in tool['description']
            tool['description'] = 'Discover one bounded kind: builtin, project, area or tag. Projects use the application projects collection, excluding logged-only projects. Stable-ID order; repeat original arguments with next_cursor. English built-in names only; no Trash. Cursors expire in five minutes and reject detected changes.'
        elif tool['name'] == 'things_create_task' and 'Simplest Inbox preview:' in tool['description']:
            prefix, rest = tool['description'].split(' Execute supports', 1)
            assert 'omitted destination defaults to Inbox' in prefix and 'TMInboxListSource is invalid here' in prefix
            tool['description'] = 'Preview one task by stable destination ID. Execute supports' + rest
    return definitions


def before_tag_creation(definitions):
    definitions = before_ux(definitions)
    usage = [d for d in definitions if d['name'] == 'things_tag_usage']
    if usage:
        assert len(usage) == 1 and usage[0]['annotations']['readOnlyHint'] is True
        assert usage[0]['inputSchema']['required'] == ['tag_id', 'scope']
        definitions.remove(usage[0])
    additions = [d for d in definitions if d['name'] == 'things_create_tag']
    if additions:
        assert len(additions) == 1
        assert additions[0]['inputSchema']['properties']['fields']['properties']['title']['maxLength'] == 80
    return [d for d in definitions if d['name'] != 'things_create_tag']


def before_tag_capabilities(capabilities):
    capabilities = deepcopy(capabilities)
    operations = capabilities['operations']
    assert operations['diagnostics.server_info']['constraints'].pop('compact_omits') == 'capabilities'
    membership = operations['read.tasks']['constraints'].pop('include_membership')
    assert membership == 'application_logbook_top_level_trash'
    for key in ('create.area_title', 'create.project_container_area'):
        assert operations[key]['acceptance'] == 'live_verified'
        assert operations[key]['evidence_scope'] == 'tranche32_title_only'
    operations['create.area_title'].update(acceptance='implemented_live_unverified', evidence_scope='no_eligible_live_area')
    operations['create.project_container_area'].update(acceptance='synthetically_tested_only', evidence_scope='offline')
    if 'things_create_task_approved' in capabilities['tools']:
        assert capabilities['tools'].pop('things_create_task_approved') == [
            'approved_create.inbox', 'approved_create.project', 'approved_create.area_title']
        for key in ('inbox', 'project', 'area_title'):
            value = capabilities['operations'].pop('approved_create.' + key)
            assert value['authorization'] == 'trusted_host_form_per_request'
        for key in ('project', 'area_title', 'area_optional'):
            value = capabilities['operations']['create.' + key]['constraints']
            parent = 'create.inbox' if key == 'project' else 'create.project'
            assert value.pop('shared_contract') == parent
            capabilities['operations']['create.' + key]['constraints'] = {
                **capabilities['operations'][parent]['constraints'], **value}
    discovery = capabilities['operations']['discover.collections']['constraints']
    if 'project_open_counts' in discovery:
        assert discovery.pop('project_open_counts')['opt_in'] == 'include_open_counts'
        assert discovery.pop('builtin_creation_destination') == 'explicit_inbox_only_other_builtins_null'
    if 'things_tag_usage' in capabilities['tools']:
        assert capabilities['tools'].pop('things_tag_usage') == ['read.tag_usage']
        usage = capabilities['operations'].pop('read.tag_usage')
        assert usage['authorization'] == 'read_only' and usage['constraints']['notes'] is False
        sequential = capabilities['operations']['create.batch_sequential']
        assert sequential['constraints'] == {'shared_contract': 'create.batch_preview'}
        sequential['constraints'] = deepcopy(capabilities['operations']['create.batch_preview']['constraints'])
    if 'things_create_tag' in capabilities['tools']:
        assert capabilities['tools'].pop('things_create_tag') == ['create.tag']
        capabilities['operations'].pop('create.tag')
        discovery = capabilities['operations']['discover.collections']
        assert discovery['constraints'].pop('tag_hierarchy') == 'checked;live_roots'
        assert discovery['evidence_scope'] == 'public_collections'
        discovery['evidence_scope'] = 'builtin_project_tag_and_empty_area_reads'
        assert capabilities['operations']['query.tags']['evidence_scope'] == 'synthetic_tags'
        capabilities['operations']['query.tags']['evidence_scope'] = 'exact_observed_tag_filter_positive_cases'
        capabilities['operations']['unsupported.create_tag'] = {
            'implementation': 'unsupported', 'authorization': 'blocked_regardless_of_write_policy',
            'acceptance': 'not_implemented', 'evidence_scope': 'not_implemented_in_production_mcp',
            'preview_supported': False, 'execution_blockers': ['UNSUPPORTED_OPERATION'], 'constraints': {}}
    return capabilities


def before_project_area(definitions):
    definitions = before_tag_creation(definitions)
    for tool in definitions:
        if tool['name'] != 'things_create_project':
            continue
        if ('Exact area_id remains preview-only.' in tool['description']
                or 'Optional fields and exact area_id remain preview-only.' in tool['description']):
            continue
        changes = {
            'supported in every unfiled subset. Exact area_id supports title-only execution; supplied optional area fields remain preview-only under PROJECT_AREA_UNVERIFIED.':
                'supported in every subset. Execution supports unfiled projects with no children. Exact area_id remains preview-only.',
            'exact direct area or unfiled absence': 'direct area absence',
            ' Area placement also requires unique tsaa identity and one matching project in a bounded reverse membership scan.': '',
            'Area-project execution is synthetically tested; live acceptance remains pending. Historical unfiled live acceptance is preserved.':
                'Optional project fields are tested offline; historical title-only live acceptance is preserved.'}
        for current, previous in changes.items():
            assert current in tool['description']
            tool['description'] = tool['description'].replace(current, previous)
    return definitions


def before_area_creation(definitions):
    definitions = before_project_area(definitions)
    additions = [d for d in definitions if d['name'] == 'things_create_area']
    assert len(additions) == 1
    assert additions[0]['inputSchema']['properties']['fields'] == {
        'type': 'object', 'properties': {'title': {'type': 'string', 'minLength': 1, 'maxLength': 500}},
        'required': ['title'], 'additionalProperties': False}
    return [d for d in definitions if d['name'] != 'things_create_area']


def before_area_capabilities(capabilities):
    capabilities = before_tag_capabilities(capabilities)
    operations = capabilities['operations']
    title = operations['create.project_container_area']
    assert title['implementation'] == 'supported'
    assert title['constraints']['fields'] == ['title']
    assert title['constraints']['optional_fields_blocker'] == 'PROJECT_AREA_UNVERIFIED'
    operations['create.project_container_area'] = {**title, 'implementation': 'preview_only',
        'authorization': 'blocked_regardless_of_write_policy',
        'execution_blockers': title['execution_blockers'] + ['PROJECT_AREA_UNVERIFIED'],
        'constraints': {'shared_contract': 'create.project_container_title'}}
    for name in ('create.project_container_title', 'create.project_container_fields'):
        descriptor = capabilities['operations'][name]
        assert descriptor['acceptance'] == 'live_verified'
        assert descriptor['evidence_scope'] == 'tranche31_live'
        descriptor.update(acceptance='synthetically_tested_only', evidence_scope='offline')
    assert capabilities['tools'].pop('things_create_area') == ['create.area']
    for name in ('create.area',):
        assert name in capabilities['operations']
        capabilities['operations'].pop(name)
    capabilities['operations']['unsupported.create_area'] = {
        'implementation': 'unsupported', 'authorization': 'blocked_regardless_of_write_policy',
        'acceptance': 'not_implemented', 'evidence_scope': 'not_implemented_in_production_mcp',
        'preview_supported': False, 'execution_blockers': ['UNSUPPORTED_OPERATION'], 'constraints': {}}
    return capabilities


def before_project_fields(definitions):
    definitions = before_project_area(definitions)
    tool = next(d for d in definitions if d['name'] == 'things_create_project')
    changes = {
        'supported in every subset. Execution supports unfiled projects with no children. Exact area_id remains preview-only.':
            'validate in preview. Initial execution supports supplied title only, unfiled, with no children. Optional fields and exact area_id remain preview-only.',
        'Optional project fields are tested offline; historical title-only live acceptance is preserved.':
            'Live project creation is unverified.'}
    for current, previous in changes.items():
        assert current in tool['description']
        tool['description'] = tool['description'].replace(current, previous)
    return definitions


def before_project_fields_capabilities(capabilities):
    capabilities = deepcopy(capabilities)
    operations = capabilities['operations']
    constraints = operations['create.project_container_title']['constraints']
    assert constraints['executable'] == 'title_optional_unfiled'
    constraints['executable'] = 'title_only_unfiled'
    descriptor = operations['create.project_container_fields']
    assert descriptor['implementation'] == 'supported'
    assert descriptor['authorization'] == 'process_local_write_opt_in'
    assert descriptor['execution_blockers'] == ['READ_ONLY']
    descriptor.update(implementation='preview_only', authorization='blocked_regardless_of_write_policy',
                      execution_blockers=['READ_ONLY', 'PROJECT_FIELDS_UNVERIFIED'])
    return capabilities


def before_manual_move(definitions):
    definitions = deepcopy(definitions)
    if any(d['name'] == 'things_create_area' for d in definitions):
        definitions = before_area_creation(definitions)
    tool = next(d for d in definitions if d['name'] == 'things_prepare_manual_change')
    suffix = ' Move requires a typed open-project destination and omitted value; task, parent and membership are revalidated non-atomically. Changed observed tags block complete verification. No movement dispatch.'
    assert tool['description'].endswith(suffix)
    tool['description'] = tool['description'][:-len(suffix)]
    manual = tool['inputSchema']
    assert manual['allOf'].pop() == {
        'if': {'properties': {'operation': {'const': 'move'}}},
        'then': {'required': ['destination'], 'not': {'required': ['value']}},
        'else': {'not': {'required': ['destination']}}}
    assert manual['properties'].pop('destination') == {
        'type': 'object', 'properties': {'kind': {'const': 'project'}, 'id': {
            'type': 'string', 'pattern': '^[A-Za-z0-9._-]{1,128}$',
            'description': 'Stable Things ID from a read tool; never a title.'}},
        'required': ['kind', 'id'], 'additionalProperties': False}
    assert manual['properties']['operation']['enum'].pop() == 'move'
    return definitions


def before_move_capabilities(capabilities):
    capabilities = deepcopy(capabilities)
    operations = capabilities['operations']
    assert operations['manual.prepare']['constraints'].pop('move') == 'project_only_mocked_non_atomic_tag_changes_inconclusive'
    assert operations['unsupported.move']['constraints'].pop('scope') == 'automatic_only'
    for step in ('prepare', 'reveal', 'verify'):
        descriptor = operations['manual.' + step]
        assert descriptor['evidence_scope'] == 'history_live_move_mocked'
        descriptor['evidence_scope'] = 'history_clear_cancel_mocked'
        constraints = descriptor['constraints']
        assert constraints['operations'].pop() == 'move'
        assert constraints['verification'] == 'exact_id_no_actor_or_recurrence_proof'
        constraints['verification'] = 'exact_id_comparison_not_proof_of_actor_or_recurrence'
        assert constraints['state'] == 'local_expiring_one_attempt'
        constraints['state'] = 'bounded_expiring_process_local_single_attempt'
    return capabilities


def before_manual_cancel(definitions):
    definitions = before_manual_move(definitions)
    manual = next(d for d in definitions if d['name'] == 'things_prepare_manual_change')['inputSchema']
    assert manual['allOf'].pop() == {
        'if': {'properties': {'operation': {'const': 'cancel'}}},
        'then': {'not': {'required': ['value']}}}
    operations = manual['properties']['operation']['enum']
    assert operations == ['rename', 'replace_notes', 'change_deadline', 'complete', 'clear_deadline', 'cancel']
    operations.remove('cancel')
    return definitions


def before_manual_clear(definitions):
    definitions = before_manual_cancel(definitions)
    manual = next(d for d in definitions if d['name'] == 'things_prepare_manual_change')['inputSchema']
    assert manual.pop('allOf') == [
        {'if': {'properties': {'operation': {'const': 'clear_deadline'}}},
         'then': {'not': {'required': ['value']}}}]
    operations = manual['properties']['operation']['enum']
    assert operations == ['rename', 'replace_notes', 'change_deadline', 'complete', 'clear_deadline']
    operations.remove('clear_deadline')
    return definitions
