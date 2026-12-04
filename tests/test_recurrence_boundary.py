"""Synthetic limits of the supported record, not a recurrence classifier."""

from dataclasses import replace
import unittest
from unittest.mock import Mock

from things3_everywhere.adapter import ThingsAppleScriptAdapter, parse_task
from things3_everywhere.errors import BridgeError
from things3_everywhere.safety import WritePolicy
from things3_everywhere.service import ThingsService
from things3_everywhere.tools import dispatch


ROW = ['synthetic-task', 'Synthetic', '', 'open', [], None]


class RecurrenceBoundaryTests(unittest.TestCase):
    def test_different_ground_truth_cannot_be_recovered_from_same_projection(self):
        # labels are fixture ground truth, never evidence delivered by Things.
        categories = ('ordinary', 'template', 'generated_copy', 'ordinary_project_child',
                      'repeating_project_child', 'unknown')
        for category in categories:
            for status in ('open', 'completed', 'canceled'):
                with self.subTest(category=category, status=status):
                    row = [*ROW[:3], status, *ROW[4:]]
                    transport = Mock()
                    transport.call.return_value = {'row': row}
                    adapter = ThingsAppleScriptAdapter(WritePolicy(True), transport=transport)
                    service = ThingsService(adapter, WritePolicy(True))
                    task = adapter.get_task(ROW[0])
                    self.assertEqual(task.recurrence, 'unknown')
                    for operation in (
                            lambda: service.update_task(ROW[0], {'notes': 'New'}, 'execute'),
                            lambda: service.complete_task(ROW[0], 'execute')):
                        transport.reset_mock()
                        with self.assertRaises(BridgeError) as caught:
                            operation()
                        self.assertEqual(caught.exception.code, 'RECURRENCE_UNSAFE')
                        transport.call.assert_called_once_with('get', {'id': ROW[0]})

    def test_empty_or_claimed_rule_cannot_extend_supported_record(self):
        for extra in (None, '', False, 'weekly', {'repetition rule': ''},
                      {'template_id': None}, {'repeating_member': False}):
            with self.subTest(extra=extra), self.assertRaises(BridgeError) as caught:
                parse_task([*ROW, extra])
            self.assertEqual(caught.exception.code, 'INVALID_RESPONSE')

    def test_unverified_signals_are_not_public_eligibility_inputs(self):
        # neither positive claims nor missing/ambiguous UI evidence are a contract.
        signals = [{'nonrepeating': True}, {'repetition_rule': ''}, {'repeating_member': False},
                   {'accessibility': 'no_icon'}, {'template_id': None},
                   {'recurrence': 'none'}, {'ui_association': 'ambiguous'}, {'ui_state': 'stale'},
                   {'nonrepeating': True, 'repetition_rule': 'weekly', 'repeating_member': True}]
        adapter = Mock()
        service = ThingsService(adapter, WritePolicy(True))
        for signal in signals:
            for tool, base in (
                    ('things_update_task', {'id': ROW[0], 'fields': {'notes': 'New'}}),
                    ('things_complete_task', {'id': ROW[0]})):
                with self.subTest(tool=tool, signal=signal):
                    result, failed = dispatch(service, tool, {**base, 'execution': 'execute', **signal})
                    self.assertTrue(failed)
                    self.assertEqual(result['error']['code'], 'INVALID_INPUT')
        self.assertEqual(adapter.mock_calls, [])

    def test_read_failures_and_interruption_cannot_reach_mutation(self):
        for error in (BridgeError('PERMISSION_DENIED', 'Denied'),
                      BridgeError('TIMEOUT', 'Interrupted read'), KeyboardInterrupt()):
            for operation in ('update', 'complete'):
                with self.subTest(error=type(error).__name__, operation=operation):
                    transport = Mock()
                    transport.call.side_effect = error
                    adapter = ThingsAppleScriptAdapter(WritePolicy(True), transport=transport)
                    service = ThingsService(adapter, WritePolicy(True))
                    with self.assertRaises(type(error)):
                        if operation == 'update':
                            service.update_task(ROW[0], {'notes': 'New'}, 'execute')
                        else:
                            service.complete_task(ROW[0], 'execute')
                    transport.call.assert_called_once_with('get', {'id': ROW[0]})

    def test_hypothetical_verified_signal_still_cannot_enable_production_writes(self):
        transport = Mock()
        adapter = ThingsAppleScriptAdapter(WritePolicy(True), transport=transport)
        # even an internal synthetic future classifier must not bypass the adapter.
        adapter.get_task = Mock(return_value=replace(parse_task(ROW), recurrence='none'))
        service = ThingsService(adapter, WritePolicy(True))
        for operation in (
                lambda: service.update_task(ROW[0], {'notes': 'New'}, 'execute'),
                lambda: service.complete_task(ROW[0], 'execute')):
            with self.assertRaises(BridgeError) as caught:
                operation()
            self.assertEqual(caught.exception.code, 'RECURRENCE_UNSAFE')
        transport.call.assert_not_called()
