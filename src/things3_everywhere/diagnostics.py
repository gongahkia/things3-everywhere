"""Task-free runtime evidence. Disk hashes are never claims about loaded code."""
from datetime import datetime, timezone
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
import os
import platform
import plistlib
import subprocess
import sys
from time import monotonic

from .errors import BridgeError
from .capabilities import operation_capabilities
from . import validation as v, workspace as w
from .transport import find_app

SCHEMA_VERSION = 'tranche39.2'
PACKAGE_VERSION = version('things3-everywhere')


def source_hash():
    try:
        root = Path(__file__).parent
        digest = sha256()
        for path in sorted([*root.glob('*.py'), *root.glob('*.applescript')]):
            digest.update(path.name.encode())
            digest.update(path.read_bytes())
        return digest.hexdigest()
    except OSError:
        return None


def revision():
    root = Path(__file__).resolve().parents[2]
    try:
        if not (root / 'pyproject.toml').is_file():
            return None
        head = subprocess.run(['git', '-C', str(root), 'rev-parse', 'HEAD'],
                              capture_output=True, text=True, timeout=2, check=True).stdout.strip()
        dirty = subprocess.run(['git', '-C', str(root), 'status', '--porcelain'],
                               capture_output=True, text=True, timeout=2, check=True).stdout
        if len(head) != 40 or any(c not in '0123456789abcdef' for c in head):
            return None
        return {'commit': head, 'dirty_at_start': bool(dirty)}
    except (OSError, subprocess.SubprocessError):
        return None


class RuntimeInfo:
    def __init__(self, handoffs, policy):
        self.handoffs, self.policy = handoffs, policy
        self.started = datetime.now(timezone.utc).isoformat()
        self.clock_start = monotonic()
        self.startup_source_hash = source_hash()
        self.startup_revision = revision()

    def read(self, *, approved_creation=False, compact=False):
        v.boolean(compact, 'compact')
        try:
            app = find_app(os.environ.get("THINGS_APP_PATH"))
            detection = {'detected': True, 'error_code': None}
            try:
                from . import native_observer
                with (app / "Contents/Info.plist").open('rb') as stream:
                    build = plistlib.load(stream).get('CFBundleVersion')
                if isinstance(build, str) and build.isascii() and build.isdigit():
                    detection.update(build=build, existing_task_build_reviewed=build in native_observer.REVIEWED_BUILDS)
            except (TypeError, OSError, plistlib.InvalidFileException):
                pass
        except BridgeError as error:
            detection = {'detected': False, 'error_code': error.code}
        except Exception:
            detection = {'detected': False, 'error_code': 'INTERNAL_ERROR'}
        current = source_hash()
        with self.handoffs._lock:
            active = sum(session['expires'] > self.handoffs.clock()
                         for session in self.handoffs._sessions.values())
        result = {
            'package_version': PACKAGE_VERSION, 'schema_version': SCHEMA_VERSION,
            'python_version': platform.python_version(), 'platform': sys.platform,
            'instance_id': self.handoffs.instance_id, 'started_at': self.started,
            'uptime_seconds': max(0, int(monotonic() - self.clock_start)),
            'writes_enabled': self.policy.enabled, 'approved_creation': {'enabled': approved_creation},
            'things': detection,
            'source': {'revision_at_start': self.startup_revision,
                       'disk_hash_at_start': self.startup_source_hash,
                       'disk_changed_since_start': (current != self.startup_source_hash)
                       if current and self.startup_source_hash else None,
                       'evidence': 'startup_disk_only_not_loaded_code'},
            'handoffs': {'active_sessions': active, 'ttl_seconds': self.handoffs.TTL,
                         'capacity': self.handoffs.CAPACITY,
                         'tombstone_capacity': self.handoffs.TOMBSTONE_CAPACITY},
        }
        if compact:
            return result
        operations = operation_capabilities(self.policy, approved_creation=approved_creation)
        return {
            **result,
            'capabilities': {'typed_details': {'collections': ['project', 'area'], 'collection_notes': 'explicit_opt_in_project_only', 'task_parent': 'optional_direct_ids', 'membership': 'application_typed_collections', 'consistency': 'sequential_non_atomic'}, 'reads': ['today', 'inbox', 'title_search', 'stable_id'],
                             'workspace_reads': {'backend_availability': 'not_probed_by_server_info', 'collections': ['builtin', 'project', 'area', 'tag'],
                                                 'task_scopes': ['builtin', 'project', 'area'],
                                                 'builtin_scopes': ['Inbox', 'Today', 'Anytime', 'Upcoming', 'Someday', 'Logbook'],
                                                 'localization': 'english_names_only_fail_closed',
                                                 'notes': 'page_only_explicit_opt_in',
                                                 'activation_date': 'optional_observed_local_datetime_not_authoritative_ui_start_when',
                                                 'sorting': {'modes': list(w.SORT_MODES), 'default': 'stable_id_asc',
                                                             'tie_breaker': 'stable_id_ascending',
                                                             'titles': 'case_sensitive_unicode_code_points_no_normalization',
                                                             'missing_dates': 'last_in_both_directions',
                                                             'lifecycle': 'explicit_logbook_matching_status_local_dates',
                                                             'stage': 'after_filters_before_pagination',
                                                             'consistency': 'bounded_rescan_non_atomic'},
                                                 'lifecycle_dates': {'scope': 'explicit_logbook_only',
                                                                     'windows': ['completed_from/completed_before', 'canceled_from/canceled_before'],
                                                                     'bounds': 'paired_local_dates_half_open_matching_status_required',
                                                                     'projection': 'include_lifecycle_dates_or_filtered_date',
                                                                     'native_selection': 'before_500_candidate_cap',
                                                                     'coverage': 'excludes_unlogged_completed',
                                                                     'parents': 'exact_observed_project_or_direct_area_not_original_assignment'},
                                                 'notes_search': {'filter': 'notes_contains', 'matching': 'case_sensitive_unicode_substring',
                                                                  'candidate_cap': w.NOTES_SEARCH_CAP, 'characters_per_note': w.NOTE_CHAR_CAP,
                                                                  'utf8_byte_cap': w.NOTES_SEARCH_BYTES, 'before_pagination': True,
                                                                  'note_digest_continuation': True},
                                                 'area_membership': 'direct_tasks_only',
                                                 'tags': 'observed_no_inheritance_expansion',
                                                 'unsupported': ['start_dates', 'reminders', 'headings', 'checklists', 'recurrence']},
                             'pagination': {'default_page_size': 25, 'max_page_size': v.MAX_RESULTS, 'scan_cap': w.SCAN_CAP,
                                            'summary_byte_cap': w.MAX_BYTES, 'active_walks': w.WorkspaceReads.CAPACITY, 'ttl_seconds': w.WorkspaceReads.TTL,
                                            'state': 'process_local_request_digest_offset_no_task_records',
                                            'consistency': 'bounded_rescan_non_atomic',
                                            'restart': 'cursors_unavailable', 'overflow': 'structured_error_no_partial_results'},
                             'creation': 'explicit_opt_in_single_dispatch',
                             'creation_destinations': ['Inbox', 'project_id', 'direct_area_id'],
                             'creation_routing': {'Inbox': 'applescript', 'project': 'things_url', 'area': 'things_url_title_only'},
                             'project_optional_fields': 'combined_fields_live_pass',
                             'area_optional_fields': 'preview_only_unverified',
                             'creation_notes_limits': {name: v.creation_notes_limit({'kind': kind})
                                                       for name, kind in (('Inbox', 'builtin'), ('project', 'project'), ('area', 'area'))},
                             'creation_fields': ['title', 'notes', 'tags', 'deadline', 'when', 'checklist'],
                             'creation_preview_only_fields': [],
                             'creation_tag_verification': 'exact_observed_set_no_provenance',
                             'creation_acceptance': {'Inbox': 'historical_acceptance_preserved',
                                                     'project_title_only': 'integrated_live_pass_after_readonly_reconciliation',
                                                     'project_combined_fields': 'integrated_live_pass',
                                                     'area': operations['operations']['create.area_title']['evidence_scope']},
                             'url_callbacks': {'host': '127.0.0.1', 'port': 'dynamic', 'ttl_seconds': 60, 'request_byte_cap': 8192},
                             'creation_verification': 'exact_id_content_and_direct_placement',
                             'existing_update_completion': 'ordinary_exact_id_on_reviewed_build_with_explicit_opt_in',
                             'ui': {'navigation': 'explicit_user_intent_one_show_attempt',
                                    'data_mutation': False, 'write_opt_in_required': False,
                                    'selection': 'on_demand_typed_ordinary_tasks_max_25',
                                    'selection_notes': 'explicit_opt_in',
                                    'navigation_acceptance': 'no_live_show_control'},
                             'manual_handoff': True, 'verification_scopes': ['active', 'logbook'],
                             'operation_capabilities': operations},
        }
