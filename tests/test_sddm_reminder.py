import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'tools'))
import adws_sddm_reminder as reminder


class Reminders(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.enterContext(patch.dict(os.environ, XDG_STATE_HOME=folder.name))
        self.state = {'sync_matches_session': False, 'synced_layout_digest': 'base',
                      'session_layout_digest': 'current'}
        self.inspect = self.enterContext(patch('adws_sddm_display.inspect', return_value=self.state))
        self.notify = Mock()

    def test_only_after_opt_in_and_once_per_stable_layout(self):
        self.assertFalse(reminder.check(self.notify))
        self.inspect.assert_not_called()
        reminder.mark_synced()
        self.assertTrue(reminder.check(self.notify))
        self.assertTrue(reminder.check(self.notify))
        self.notify.assert_called_once()
        self.state['session_layout_digest'] = 'another'
        self.assertTrue(reminder.check(self.notify))
        self.assertEqual(self.notify.call_count, 2)
        self.state['sync_matches_session'] = True
        self.assertFalse(reminder.check(self.notify))
        self.state['sync_matches_session'] = False
        self.assertTrue(reminder.check(self.notify))
        self.assertEqual(self.notify.call_count, 3)

    def test_unavailable_and_failed_notifications_can_retry(self):
        reminder.mark_synced()
        self.state['sync_matches_session'] = None
        self.assertFalse(reminder.check(self.notify))
        self.notify.assert_not_called()
        self.state['sync_matches_session'] = False
        self.notify.side_effect = OSError('unavailable')
        self.assertTrue(reminder.check(self.notify))
        self.notify.side_effect = None
        self.assertTrue(reminder.check(self.notify))
        self.assertEqual(self.notify.call_count, 2)
