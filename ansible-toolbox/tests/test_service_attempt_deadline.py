"""Shared elapsed attempt budget with mocked dispatch; never calls systemctl."""
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from sasd_admin import service_apply as apply, service_model as model
from test_service_recovery import state, UNIT
from test_service_target import GRANT, BASE
from test_service_postcheck import Clock, healthy

OBS=model.decode(state(),UNIT)


class DeadlineTests(unittest.TestCase):
    def exercise(self, *, review_advance=0, dispatch_advance=0, post_read=None):
        clock=Clock()
        ledger=Mock()
        ledger.reserve.return_value="a"*32
        def review():
            clock.now+=review_advance
            return True
        def dispatch(unit):
            clock.now+=dispatch_advance
            return 0
        start=Mock(side_effect=dispatch)
        result=apply.execute_attempt(ledger,GRANT,clock=lambda:BASE,revalidate=lambda:None,
            review=review,observe=lambda:OBS,dispatch=start,elapsed_clock=clock,
            post_read=post_read,post_clock=clock,post_sleep=clock.sleep)
        return result,ledger,start

    def test_expired_before_reservation(self):
        r,ledger,start=self.exercise(review_advance=241)
        self.assertEqual(r["decision"],"blocked")
        ledger.reserve.assert_not_called()
        start.assert_not_called()

    def test_insufficient_budget_after_reservation(self):
        r,ledger,start=self.exercise(review_advance=111)
        self.assertEqual(r["decision"],"unknown")
        start.assert_not_called()
        ledger.finish.assert_called_once_with("a"*32,"unknown",BASE)

    def test_expired_after_dispatch(self):
        r,ledger,start=self.exercise(dispatch_advance=241)
        self.assertEqual(r["decision"],"unknown")
        self.assertIsNone(r["verification_passed"])
        start.assert_called_once()
        ledger.finish.assert_called_once_with("a"*32,"unknown",BASE)

    def test_insufficient_verification_window(self):
        read=Mock(return_value=healthy())
        r,ledger,start=self.exercise(dispatch_advance=215,post_read=read)
        self.assertEqual(r["decision"],"unknown")
        self.assertIsNone(r["verification_passed"])
        read.assert_called_once()
        ledger.finish.assert_called_once_with("a"*32,"unknown",BASE)


if __name__=="__main__":
    unittest.main()
