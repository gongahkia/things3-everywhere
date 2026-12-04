"""Local adjudication checks only; never send an MCP approval response or open UI."""

import ast
from pathlib import Path
import unittest

from interactive_approval_server import CASES, EXPECTED, EXPECTED_ACTION, canonical, confirmation_message, proposal, scenario_verdict


class InteractiveApprovalTests(unittest.TestCase):
    def verdict(self, case, outcome, delta, expected):
        result = scenario_verdict(case, outcome, delta)
        self.assertEqual(result['test_status'], expected)
        self.assertEqual(result['failure_reason'] is None, expected == 'pass')

    def test_negative_form_submission_is_expected_without_protocol_decline(self):
        self.verdict('decline', 'rejected', 0, 'pass')
        self.assertEqual(EXPECTED_ACTION['decline'], 'accept')
        self.assertEqual(EXPECTED_ACTION['second_request'], 'accept')

    def test_observed_37b_cancellation_does_not_pass_decline(self):
        self.verdict('decline', 'canceled', 0, 'fail')

    def test_observed_37b_acceptance_does_not_pass_decline(self):
        self.verdict('decline', 'fictional_action_recorded', 1, 'fail')

    def test_cancel_requires_canceled_elicitation_and_zero_actions(self):
        self.verdict('cancel', 'canceled', 0, 'pass')
        self.verdict('cancel', 'rejected', 0, 'fail')
        self.verdict('cancel', 'interrupted', 0, 'fail')
        self.verdict('cancel', 'fictional_action_recorded', 1, 'fail')

    def test_accept_requires_exactly_one_action(self):
        self.verdict('accept', 'fictional_action_recorded', 1, 'pass')
        for delta in (0, 2):
            self.verdict('accept', 'fictional_action_recorded', delta, 'fail')
        for outcome in ('canceled', 'rejected', 'expired', 'invalidated'):
            self.verdict('accept', outcome, 0, 'fail')

    def test_reuse_control_expects_a_new_decline_without_increment(self):
        self.verdict('second_request', 'rejected', 0, 'pass')
        self.verdict('second_request', 'fictional_action_recorded', 1, 'fail')
        self.verdict('second_request', 'prior_passing_accept_required', 0, 'fail')

    def test_missing_confirmation_and_busy_never_pass_attended_scenarios(self):
        for case in ('decline', 'cancel', 'accept', 'second_request'):
            for outcome in ('confirmation_unavailable', 'busy_no_action', 'not_approved', 'disconnected'):
                with self.subTest(case=case, outcome=outcome):
                    self.verdict(case, outcome, 0, 'fail')

    def test_all_scenarios_have_explicit_expected_results(self):
        self.assertEqual(set(CASES), set(EXPECTED))
        for case in CASES:
            self.verdict(case, EXPECTED[case], 1 if case == 'accept' else 0, 'pass')

    def test_any_unexpected_increment_fails_zero_action_scenarios(self):
        for case in CASES:
            if case != 'accept':
                self.verdict(case, EXPECTED[case], 1, 'fail')

    def test_proposal_is_complete_and_only_fictional(self):
        value = proposal()
        self.assertEqual(value['operation'], 'create_fictional_things_task')
        self.assertEqual(value['fields'], {'title': 'Synthetic approval test'})
        self.assertEqual(value['destination'], {'kind': 'builtin', 'id': 'Inbox'})
        self.assertEqual(value['defaults'], {'notes': '', 'tags': [], 'deadline': None, 'status': 'open'})
        self.assertEqual(canonical(value), canonical(dict(reversed(list(value.items())))))

    def test_display_identifies_exact_action_and_distinct_permission(self):
        display = confirmation_message({'case': 'decline', 'attempt_id': 'fictional-instance:1'})
        for required in ('Create fictional Things task', 'Synthetic approval test', 'Destination: Inbox',
                         'ONE fictional action', 'No real Things task', 'separate from permission',
                         '120 seconds', 'fictional-instance:1'):
            self.assertIn(required, display)

    def test_changed_fields_change_canonical_request(self):
        baseline = canonical(proposal())
        for key, value in (('title', 'Different'), ('notes', 'Different'), ('tags', ['Different']),
                           ('deadline', '2030-12-10')):
            changed = proposal()
            changed['fields'][key] = value
            self.assertNotEqual(canonical(changed), baseline)
        changed = proposal()
        changed['destination'] = {'kind': 'project', 'id': 'fictional'}
        self.assertNotEqual(canonical(changed), baseline)

    def test_fixture_has_no_production_or_client_execution_imports(self):
        source = Path(__file__).with_name('interactive_approval_server.py').read_text()
        modules = set()
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.Import):
                modules.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                modules.add(node.module)
        self.assertEqual(modules, {'hashlib', 'json', 'os', 'select', 'sys', 'time', 'uuid'})


if __name__ == '__main__':
    unittest.main()
