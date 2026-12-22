"""Task-free descriptions of production contracts, not permission or health probes."""

from . import validation as v
from . import workspace as w
from .errors import BridgeError
from .tools import TOOL_DEFINITIONS


def operation_capabilities(policy, *, approved_creation=False):
    schemas = {tool['name']: tool['inputSchema']['properties'] for tool in TOOL_DEFINITIONS}
    tools = {name: [] for name in schemas}
    operations = {}
    try:
        policy.require('execute')
        write_blockers = []
    except BridgeError as error:
        write_blockers = [error.code]

    def add(tool, name, *, implementation='supported', authorization='read_only',
            acceptance='live_verified', evidence_scope, preview=False, blockers=(), **constraints):
        operations[name] = {
            'implementation': implementation, 'authorization': authorization,
            'acceptance': acceptance, 'evidence_scope': evidence_scope,
            'preview_supported': preview, 'execution_blockers': list(blockers),
            'constraints': constraints,
        }
        if tool:
            tools[tool].append(name)

    for name in ('today', 'inbox', 'search'):
        tool = 'things_' + name
        add(tool, 'read.' + name, evidence_scope='historical_public_reads',
            default_limit=schemas[tool]['limit']['default'],
            max_results=schemas[tool]['limit']['maximum'], cursor=False,
            notes_output_default=schemas[tool]['include_notes']['default'],
            notes_fetch='only_when_include_notes_true',
            matching='native_open_title_contains' if name == 'search' else 'actual_builtin_membership',
            history=False)
    add('things_permissions', 'permissions.session', authorization='trusted_host_form_per_request',
        evidence_scope='local_stdio_permission_controls', scope='one_connection_and_process',
        reduction='immediate_before_native_claim', grant='trusted_host_form_or_scoped_startup_configuration')
    add('things_get_task', 'read.task', evidence_scope='exact_id_ordinary_task_readbacks',
        identity='exact_stable_id_ordinary_task_only', notes='included_by_default_optional_source_projection',
        notes_output_default=schemas['things_get_task']['include_notes']['default'],
        notes_fetch='only_when_include_notes_true', duplicate_projected_records='reject_ambiguous',
        recurrence='unknown_not_edit_eligibility')
    add('things_get_task', 'read.task_parents', evidence_scope='direct_project_positive_only',
        opt_in='include_parent', parents='direct_ids_no_parent_notes',
        combined_notes_projection=True, task_read='same_call_as_parent_ids',
        positive_live_area=False)
    from . import batch as b
    add('things_get_tasks', 'read.tasks', acceptance='live_verified',
        evidence_scope='registered_tranche21_open_project_and_logbook_controls',
        identity='exact_stable_id_typed_ordinary_tasks_excluding_projects',
        max_tasks=b.MAX_TASKS, order='caller_supplied', duplicate_ids='rejected',
        notes_output_default=False, notes_fetch='only_when_include_notes_true',
        characters_per_note=b.NOTE_CHAR_CAP, aggregate_notes_utf8_bytes=b.NOTES_SEARCH_BYTES,
        request_bytes=b.REQUEST_BYTES, task_record_bytes=b.DETAIL_BYTES,
        aggregate_response_bytes=b.MAX_BYTES, mcp_result_bytes=b.RESULT_BYTES,
        apple_event_timeout_seconds=15, subprocess_timeout_seconds=20,
        parent_context='optional_direct_ids_same_operation_no_parent_notes',
        include_membership='application_logbook_top_level_trash',
        positive_live_direct_area=False,
        max_underlying_records=50, max_parent_reads=50,
        item_errors=list(b.ITEM_ERRORS),
        batch_errors='all_other_failures_no_partial_results',
        consistency='bounded_non_atomic', applescript_invocations=1,
        recurrence='unknown_not_edit_eligibility')
    add('things_get_task', 'read.activation_date', acceptance='live_verified',
        evidence_scope='registered24a_dated_missing_projections_and_historical_source_completed',
        opt_in='include_activation_date', default=False, property='activation date',
        semantics='observed_applescript_property_not_authoritative_ui_start_when',
        format='local_iso_datetime_with_numeric_offset', missing='null_with_missing_state',
        unrequested='omitted_at_source_and_output', unavailable='sanitized_error_no_partial_result',
        notes='independent_projection', recurrence_prerequisite=False,
        ui_start_equivalence=False, automatic_day_rollover_verified=False,
        reminders=False, filtering=False, mutations=False)
    tools['things_get_tasks'].append('read.activation_date')
    tools['things_query_tasks'].append('read.activation_date')
    for kind in ('task', 'project', 'area'):
        add('things_show_item', 'navigate.' + kind, authorization='explicit_user_action',
            acceptance='synthetically_tested_only', evidence_scope='dictionary_compile_synthetic_and_task_project_previews_no_live_show',
            preview=True, blockers=['EXPLICIT_USER_INTENT_REQUIRED'],
            identity='exact_typed_membership_no_title_fallback', ui_action=True,
            data_mutation=False, focus='may_activate_and_change_selection',
            dispatch='one_show_attempt_no_automatic_retry_or_url_fallback',
            write_opt_in_required=False, recurrence_prerequisite=False,
            preview_ui_action=False, notes_fetch=False, manual_handoff=False,
            logged_only_collections=False)
    add('things_get_selected_tasks', 'read.selected_tasks',
        acceptance='live_verified', evidence_scope='fresh_source_single_selected_task_registered_exact_id_and_notes_background_control',
        identity='tstk_tslt_exact_active_logbook_membership_excluding_projects',
        max_tasks=b.MAX_TASKS, min_tasks=0, duplicate_ids='rejected',
        ui_dependent=True, consistency='bounded_non_atomic', ui_action=False,
        notes_output_default=False, notes_fetch='only_when_include_notes_true',
        characters_per_note=b.NOTE_CHAR_CAP, aggregate_notes_utf8_bytes=b.NOTES_SEARCH_BYTES,
        task_record_bytes=b.DETAIL_BYTES, aggregate_response_bytes=b.MAX_BYTES,
        mcp_result_bytes=b.RESULT_BYTES, applescript_invocations=1,
        empty='no_selected_to_dos_not_evidence_about_selected_collections',
        failure='sanitized_error_never_empty_success', selection_monitoring=False,
        positive_live_multiple=False, live_navigation=False,
        recurrence='unknown_not_edit_eligibility')
    for kind in schemas['things_get_collection']['kind']['enum']:
        add('things_get_collection', 'read.' + kind,
            acceptance='live_verified' if kind == 'project' else 'implemented_live_unverified',
            evidence_scope='typed_project_control' if kind == 'project' else 'no_eligible_live_area',
            identity='exact_typed_application_collection', children=False,
            notes='explicit_opt_in' if kind == 'project' else 'unsupported',
            tag_provenance='observed_set_direct_inherited_unestablished')
    add('things_list_collections', 'discover.collections',
        evidence_scope='public_collections', kinds=list(w.KINDS),
        positive_live_area=False, logged_only_projects=False, notes=False,
        empty_result='valid_data_not_unsupported',
        project_open_counts={'opt_in': 'include_open_counts', 'kind': 'project',
                             'semantics': 'active_ordinary_tasks_status_open',
                             'projects': w.SCAN_CAP, 'aggregate_child_candidates': w.SCAN_CAP,
                             'notes': False, 'task_titles': False, 'task_tags': False,
                             'overflow': 'error_no_partial_counts', 'consistency': 'bounded_rescan_non_atomic',
                             'acceptance': 'fresh_registered_acceptance_required'},
        builtin_creation_destination='explicit_inbox_only_other_builtins_null')
    query = 'things_query_tasks'
    add(query, 'query.sort', acceptance='live_verified',
        evidence_scope='registered_tranche22_project_titles_and_same_day_completed',
        modes=list(w.SORT_MODES), default='stable_id_asc', tie_breaker='stable_id_ascending',
        titles='case_sensitive_unicode_code_points_no_normalization',
        date_precision='local_calendar_date', missing_dates='last_in_both_directions',
        lifecycle_scope='explicit_logbook_matching_status', lifecycle_output='existing_projection_only',
        stage='after_all_filters_before_pagination', cursor='request_bound_sort_and_lifecycle_digest',
        consistency='bounded_rescan_non_atomic', native_visual_order=False,
        deadline_positive_live=False, canceled_positive_live=False,
        cross_day_lifecycle_live=False)
    add(query, 'query.scoped', evidence_scope='builtin_and_project_controls_not_all_combinations',
        explicit_scope=True, scope_kinds=schemas[query]['scope']['properties']['kind']['enum'][:],
        builtins=list(w.BUILTINS), filters='AND', title_matching='case_sensitive_unicode_substring',
        project_area_membership='active_typed_tasks', area_membership='direct_tasks_only',
        positive_live_area=False, notes_output_default=False,
        consistency='sequential_non_atomic', localization='english_builtins_only_fail_closed')
    add(query, 'query.notes', evidence_scope='upcoming_positive_negative_and_page_projection',
        explicit_scope=True, matching='case_sensitive_unicode_substring',
        candidate_cap=w.NOTES_SEARCH_CAP, characters_per_note=w.NOTE_CHAR_CAP,
        utf8_byte_cap=w.NOTES_SEARCH_BYTES, stage='after_summary_filters_before_pagination',
        notes_output_default=False, continuation='all_candidate_note_digest',
        project_and_multipage_live_acceptance=False)
    add(query, 'query.tags', acceptance='synthetically_tested_only',
        evidence_scope='synthetic_tags',
        matching='all_exact_names_no_inheritance_expansion',
        max_names=schemas[query]['filters']['properties']['tags_all']['maxItems'])
    add(query, 'query.deadlines', acceptance='synthetically_tested_only',
        evidence_scope='positive_inclusive_deadline_filter_cases',
        bounds='inclusive_local_dates', missing='excluded', scheduling=False)
    add(query, 'query.logbook', evidence_scope='explicit_existing_logbook_reads',
        scope='explicit_logbook_only', unlogged_completions_included=False,
        dates='observed_current_properties_not_immutable_event_history')
    for status, field in w.LIFECYCLE.items():
        add(query, 'query.' + status + '_window',
            acceptance='live_verified',
            evidence_scope='stable_id_positive_negative_completion_windows' if status == 'completed'
                else 'exact_canceled_fixture_in_project_logbook_window',
            scope='explicit_logbook_only', required_status=status,
            paired_filters=[status + '_from', status + '_before'],
            bounds='start_inclusive_end_exclusive_local_calendar_dates',
            projection=field, include_lifecycle_dates=True,
            native_selection='before_candidate_cap', unlogged_completions_included=False)
    add(query, 'query.historical_parents',
        evidence_scope='exact_project_logbook_fixture_direct_area_synthetic', scope='explicit_logbook_only',
        filters=['project_id', 'direct_area_id'], mutually_exclusive=True,
        semantics='exact_observed_relationship_not_original_assignment', area='direct_only',
        native_project_selection='before_candidate_cap', direct_area_positive_live=False)
    add(query, 'query.lifecycle_projection', evidence_scope='completed_history_and_canceled_fixture',
        scope='explicit_logbook_only', opt_in='include_lifecycle_dates',
        fields=list(w.LIFECYCLE.values()), applicability='matching_status_only',
        missing_and_not_applicable='explicit', canceled_positive_live=True)
    for tool in (query, 'things_list_collections'):
        add(tool, 'pagination.' + tool.removeprefix('things_'),
            evidence_scope='bounded_workspace_and_completion_continuations',
            default_page_size=schemas[tool]['page_size']['default'], max_page_size=v.MAX_RESULTS,
            scan_cap=w.SCAN_CAP, summary_byte_cap=w.MAX_BYTES,
            active_walks=w.WorkspaceReads.CAPACITY, ttl_seconds=w.WorkspaceReads.TTL,
            order='stable_id_ascending', cursor='single_use_process_local_request_bound',
            continuation='bounded_rescan_rejects_detected_changes_not_atomic_snapshot',
            overflow='structured_error_no_partial_results')
        if tool == query:
            operations['pagination.query_tasks']['constraints'].update(
                sort_modes=list(w.SORT_MODES), default_sort='stable_id_asc',
                selected_order='selected_sort_with_stable_id_ascending_ties')

    fields = [name for name in schemas['things_create_task']['fields']['properties'] if name not in ('when', 'checklist')]
    for label, kind, supplied in (
            ('inbox', 'builtin', fields), ('project', 'project', fields),
            ('area_title', 'area', ['title']), ('area_optional', 'area', fields)):
        # support depends on supplied keys, never on task content or destination existence.
        destination = {'kind': kind}
        backend, blockers = v.creation_support(supplied, destination)
        add('things_create_task', 'create.' + label,
            implementation='preview_only' if blockers else 'supported',
            authorization='blocked_regardless_of_write_policy' if blockers else 'process_local_write_opt_in',
            acceptance='synthetically_tested_only' if blockers else 'live_verified',
            evidence_scope='optional_area_preview_only' if blockers else
                'tranche32_title_only' if kind == 'area' else
                'one_title_only_and_one_combined_fields_project_request' if kind == 'project' else
                'historical_inbox_creation',
            preview=True, blockers=write_blockers + blockers, backend=backend,
            required_fields=['title'], allowed_supplied_fields=supplied,
            combination='title_and_any_optional_field' if blockers else 'any_subset_with_title',
            notes_characters=v.creation_notes_limit(destination),
            existing_tags_only=True, deadline='date_only_no_clearing',
            execution='explicit_execute_and_separate_user_authorization',
            all_field_combinations_live_verified=False,
            destination_check='request_time_public_validation_not_probed_by_diagnostics',
            verification='callback_stable_id_content_and_direct_placement' if backend == 'things_url'
                else 'stable_id_content_and_inbox_placement',
            dispatch='single_attempt_never_retry_uncertain_write',
            execution_error='UNSUPPORTED_CREATION_COMBINATION' if blockers else None)

    # reuse the existing shared-contract representation to keep diagnostics bounded.
    base = operations['create.inbox']['constraints']
    project_base = operations['create.project']['constraints']
    for name in ('project', 'area_title', 'area_optional'):
        current = operations['create.' + name]['constraints']
        parent = base if name == 'project' else project_base
        operations['create.' + name]['constraints'] = {
            'shared_contract': 'create.inbox' if name == 'project' else 'create.project',
            **{key: value for key, value in current.items() if parent.get(key) != value}}

    from .approved_creation import DISPLAY_BYTES, TTL
    for label, kind, allowed in (('inbox', 'builtin', fields), ('project', 'project', fields),
                                 ('area_title', 'area', ['title'])):
        add('things_create_task_approved', 'approved_create.' + label,
            authorization='trusted_host_form_per_request', acceptance='synthetically_tested_only',
            evidence_scope='source_gate',
            blockers=[] if approved_creation else ['APPROVAL_INTEGRATION_DISABLED'],
            backend='applescript' if kind == 'builtin' else 'things_url',
            fields=allowed, ttl_seconds=TTL, display_bytes=DISPLAY_BYTES,
            approval='accept/confirm=true', dispatch='one_exact_native_call')
    base = operations['approved_create.inbox']['constraints']
    for name in ('project', 'area_title'):
        current = operations['approved_create.' + name]['constraints']
        operations['approved_create.' + name]['constraints'] = {'shared_contract': 'approved_create.inbox',
            **{key: value for key, value in current.items() if base.get(key) != value}}

    add('things_create_task', 'create.scheduled', authorization='process_local_write_opt_in',
        evidence_scope='native_fixture_json_link',
        preview=True, blockers=write_blockers, backend='things_json',
        field='fields.when', values=['today', 'evening', 'anytime', 'someday', 'YYYY-MM-DD_from_today'],
        checklist='fields.checklist_1_to_100_titles', independent_start_reader=True, live_execution=True)

    manual_operations = schemas['things_prepare_manual_change']['operation']['enum'][:]
    mutation_fields = {'rename': 'title', 'replace_notes': 'notes', 'change_deadline': 'deadline',
                       'clear_deadline': 'deadline', 'complete': 'status', 'cancel': 'status',
                       'reopen': 'status', 'schedule': 'when', 'move': 'project_id_or_destination',
                       'replace_tags': 'tags'}
    for operation, field in mutation_fields.items():
        tool = 'things_complete_task' if operation == 'complete' else 'things_update_task'
        common = {'eligibility_blocker_is_conditional': True, 'one_field_per_request': True,
                  'preview_notes_fetch': False, 'target': 'exact_ordinary_task_and_project', 'build': '32401504',
                  'verification': 'exact_id_fields_and_placement', 'consistency': 'sequential_non_atomic'}
        add(tool, 'existing.' + operation, authorization='process_local_write_opt_in',
            evidence_scope='native_fixture_stdio',
            preview=True, blockers=write_blockers + ['RECURRENCE_UNSAFE'], field=field,
            manual_fallback=operation in manual_operations,
            **(common if operation == 'rename' else {'shared_contract': 'existing.rename'}),
            **({'destination': 'open_ordinary_project_or_inbox'} if operation == 'move' else {}))
    for step in ('prepare', 'reveal', 'verify'):
        add('things_' + step + '_manual_change', 'manual.' + step,
            authorization='explicit_user_action' if step == 'reveal' else 'read_only',
            evidence_scope='history_live_move_mocked',
            operations=manual_operations[:], workflow=['prepare', 'approved_reveal', 'human_edit', 'verify'],
            automatic_edit=False, requires_human_edit=True,
            ui_action=step == 'reveal', approval='separate_reveal_approval' if step == 'reveal' else None,
            verification='exact_id_no_actor_or_recurrence_proof',
            manual_tags='deferred', state='local_expiring_one_attempt')
    operations['manual.prepare']['constraints']['move'] = 'project_only_mocked_non_atomic_tag_changes_inconclusive'
    add('things_server_info', 'diagnostics.server_info', evidence_scope='registered_stable_identity_and_task_free_reads',
        task_reads=False, ui_actions=False, private_database_access=False, mutation_dispatch=False,
        disk_evidence='not_loaded_code_identity', compact_omits='capabilities')
    from . import batch_creation as bc
    for operation in ('preview', 'sequential'):
        add('things_create_tasks', 'create.batch_' + operation,
            authorization='read_only' if operation == 'preview' else 'process_local_write_opt_in',
            acceptance='live_verified', evidence_scope='one_two_project_batch',
            preview=True, blockers=[] if operation == 'preview' else write_blockers,
            minimum_tasks=1, maximum_tasks=bc.MAX_TASKS, default_execution='preview',
            destinations=['Inbox', 'project_id'], fields=['title', 'notes', 'tags', 'deadline'],
            combination_blockers=['SCHEDULING_UNVERIFIED', 'BATCH_AREA_UNVERIFIED'],
            duplicate_titles='reject_exact_unicode', order='caller_supplied_sequential',
            preflight='all_items_before_any_dispatch_then_recheck_each_item_not_a_reservation',
            authorization_requirement='separate_exact_batch_approval_process_local_opt_in_explicit_execute',
            partial_success=True, stop='first_nonverified_result', retry=False, rollback=False,
            recovery='private_individual_receipts_exact_ids_human_inspection_no_automatic_restart',
            verification='existing_singular_exact_id_content_and_destination',
            request_bytes=bc.REQUEST_BYTES, aggregate_notes_characters=bc.NOTES_CHARACTERS,
            aggregate_notes_utf8_bytes=bc.NOTES_BYTES, preview_bytes=bc.PREVIEW_BYTES,
            receipt_bytes=bc.RECEIPT_BYTES, response_bytes=bc.RESPONSE_BYTES, mcp_result_bytes=bc.RESULT_BYTES,
            lifetime_seconds=bc.EXECUTION_SECONDS, item_admission_reserve_seconds=bc.ITEM_RESERVE_SECONDS,
            callback_seconds=60, concurrent_process_batches=1,
            write_lock='held_across_preflight_and_execution_same_service_no_interleaving',
            semantics='non_atomic_no_cross_process_lock_or_global_exactly_once',
            backend_availability='local_prerequisites_only_no_callback_bind_in_preview')
    from . import project_creation as pc
    operations['create.batch_sequential']['constraints'] = {'shared_contract': 'create.batch_preview'}
    add('things_create_project', 'create.project_container_title',
        authorization='process_local_write_opt_in', acceptance='live_verified',
        evidence_scope='tranche31_live', preview=True, blockers=write_blockers,
        backend=pc.BACKEND, validated_fields=['title', 'notes', 'tags', 'deadline'],
        executable='title_optional_unfiled', notes_characters=10000, tags=25,
        children='rejected_zero_children_verified', scheduling='rejected',
        duplicate_title='exact_active_logbook_ambiguous_blocks', duplicate_scan_cap=500, duplicate_title_utf8_bytes=2000000,
        preflight='rechecked_non_atomic',
        authorization_requirement='separate_exact_approval',
        verification='typed_exact_id_content_area_zero_children', retry=False, fallback=False, compensation=False,
        recovery='private_exact_id',
        request_bytes=pc.REQUEST_BYTES, receipt_bytes=pc.RECEIPT_BYTES, response_bytes=pc.RESPONSE_BYTES,
        callback_bytes=8192, callback_seconds=60, lifetime_seconds=pc.EXECUTION_SECONDS,
        admission_seconds=pc.ADMISSION_SECONDS, concurrent_process_attempts=1,
        write_lock='shared_service',
        semantics='non_atomic_no_cross_process_exactly_once',
        unfiled='observed_no_area_required')
    add('things_create_project', 'create.project_container_fields',
        authorization='process_local_write_opt_in', acceptance='live_verified',
        evidence_scope='tranche31_live', preview=True, blockers=write_blockers,
        shared_contract='create.project_container_title')
    add('things_create_project', 'create.project_container_area',
        authorization='process_local_write_opt_in',
        acceptance='live_verified', evidence_scope='tranche32_title_only',
        preview=True, blockers=write_blockers,
        fields=['title'], optional_fields_blocker='PROJECT_AREA_UNVERIFIED')
    from . import area_creation as ac
    add('things_create_area', 'create.area', authorization='process_local_write_opt_in',
        acceptance='live_verified', evidence_scope='tranche32_empty_area',
        preview=True, blockers=write_blockers, backend=ac.BACKEND)
    from . import tag_creation as tc
    add('things_create_tag', 'create.tag', authorization='process_local_write_opt_in',
        acceptance='live_verified', evidence_scope='tranche33_top_level',
        preview=True, blockers=write_blockers, backend=tc.BACKEND, top_level=True,
        organization='unsupported')
    operations['discover.collections']['constraints']['tag_hierarchy'] = 'checked;live_roots'
    add('things_tag_usage', 'read.tag_usage', acceptance='live_verified',
        evidence_scope='registered_empty_inbox_and_project_zero_matches',
        identity='exact_unique_tstg_current_name', scope='one_explicit_builtin_project_or_direct_area',
        candidates=w.SCAN_CAP, summary_bytes=w.MAX_BYTES, response_bytes=w.MAX_BYTES,
        notes=False, items='opt_in_id_status_pages', matching='observed_names_no_inheritance_expansion',
        provenance='direct_inherited_unestablished', consistency='bounded_rescan_non_atomic',
        cursor='shared_workspace_tag_hierarchy_and_scope_digest', global_complete=False)
    for kind in ('task', 'project'):
        add('things_delete_' + kind, 'delete.' + kind, authorization='process_local_write_opt_in',
            acceptance='synthetically_tested_only', evidence_scope='offline_and_native_trash_marker',
            preview=True, blockers=write_blockers + ['RECURRENCE_UNSAFE'], build='32401504',
            effect='move_to_things_trash_recoverable_with_put_back', empty_trash=False,
            target='exact_ordinary_' + kind, contents='trashed_with_project' if kind == 'project' else None,
            verification='native_trashed_marker_same_identity_and_placement', retry=False)
    for kind in ('task', 'project'):
        add('things_restore_' + kind, 'restore.' + kind, authorization='process_local_write_opt_in',
            acceptance='synthetically_tested_only', evidence_scope='native_trash_marker_and_applescript_move',
            preview=True, blockers=write_blockers, build='32401504',
            effect='put_back_from_trash_to_original_place', mechanism='move_to_original_list_or_schedule_original_date',
            destinations=['Inbox', 'Anytime', 'Today', 'Someday', 'original_date', 'original_project_heading_or_area']
            if kind == 'task' else ['Anytime', 'Today', 'Someday', 'original_date', 'original_area'],
            unsupported=['reminder', 'completed', 'canceled', 'repeating', 'this_evening_becomes_today'],
            verification='native_untrashed_same_identity_and_placement', retry=False)
    add('things_update_project', 'update.project', authorization='process_local_write_opt_in',
        acceptance='synthetically_tested_only', evidence_scope='native_store_and_applescript_readback',
        preview=True, blockers=write_blockers + ['RECURRENCE_UNSAFE'], build='32401504',
        fields=['title', 'notes', 'tags', 'deadline', 'when', 'status'], one_field_per_execution=True,
        status_effect='complete_or_cancel_closes_open_tasks_reopen_does_not_reopen_them',
        verification='applescript_readback_and_native_status_dates_and_open_task_count', retry=False)
    add('things_update_area', 'update.area', authorization='process_local_write_opt_in',
        acceptance='synthetically_tested_only', evidence_scope='native_store_and_applescript_readback',
        preview=True, blockers=write_blockers, build='32401504', fields=['title', 'tags'],
        one_field_per_execution=True, unique_names='checked_casefold_against_local_areas', retry=False)
    add('things_update_tag', 'update.tag', authorization='process_local_write_opt_in',
        acceptance='synthetically_tested_only', evidence_scope='native_store_tag_rows',
        preview=True, blockers=write_blockers, build='32401504', fields=['title', 'parent_id'],
        one_field_per_execution=True, unique_names='checked_casefold_against_local_tags',
        remove_from_parent='unsupported_by_things_scripting', retry=False)
    add('things_create_task_under_heading', 'create.task_under_heading', authorization='process_local_write_opt_in',
        acceptance='synthetically_tested_only', evidence_scope='things_url_heading_id_and_native_heading_link',
        preview=True, blockers=write_blockers + ['RECURRENCE_UNSAFE'], build='32401504',
        backend='things_url_add_or_json_with_heading_id', fields=['title', 'notes', 'tags', 'deadline', 'when', 'checklist'],
        verification='applescript_readback_and_native_heading_link_start_and_checklist', retry=False)
    add('things_create_project_with_headings', 'create.project_with_headings', authorization='process_local_write_opt_in',
        acceptance='synthetically_tested_only', evidence_scope='things_json_link_and_native_outline_readback',
        preview=True, blockers=write_blockers + ['PROJECT_NAME_EXISTS'], build='32401504',
        backend='things_url_json', headings_cap=20, tasks_cap=100, tags='existing_exact_names',
        verification='native_project_headings_and_tasks_by_exact_id', retry=False)
    add('things_get_headings', 'read.headings', acceptance='synthetically_tested_only',
        evidence_scope='native_store_read_only', build='32401504', items_cap=100, writable=False)
    add('things_get_checklist', 'read.checklist', acceptance='synthetically_tested_only',
        evidence_scope='native_store_read_only', build='32401504', items_cap=100, writable=False)
    for operation in ('delete_areas_tags', 'checklist_writes', 'headings', 'recurrence_rules', 'append_notes', 'manual_tags'):
        add(None, 'unsupported.' + operation, implementation='unsupported',
            authorization='blocked_regardless_of_write_policy', acceptance='not_implemented',
            evidence_scope='not_implemented_in_production_mcp', blockers=['UNSUPPORTED_OPERATION'])
    add(None, 'experimental.recurrence_inspector', implementation='experimental_not_installed',
        authorization='blocked_regardless_of_write_policy', acceptance='synthetically_tested_only',
        evidence_scope='historical_isolated_tranche14_3_tests_only_not_retested_here',
        blockers=['NOT_INSTALLED'], installed=False, enabled_by_default=False,
        live_database_validated=False, wal_compatibility='unresolved', edit_authorization=False)
    return {'version': 1, 'permission_semantics': 'descriptive_only_never_grants_authorization',
            'backend_probe': 'not_performed_app_detection_is_not_operation_health',
            'unlisted_operations': 'unsupported', 'tools': tools, 'operations': operations}
