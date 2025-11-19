# fraud_monitor.py
import threading
import time
from collections import deque, defaultdict
from datetime import datetime, time as dtime

# Configurable thresholds
MAX_WITHDRAWALS_IN_WINDOW = 10
WITHDRAWAL_WINDOW_SEC = 2.0
LARGE_TRANSACTION_LIMIT = 50000.0  # ₹50,000
FAILED_LOGIN_LIMIT = 3
LOCKOUT_DURATION_SEC = 10 * 60  # 10 minutes
NIGHT_START = dtime(0,0,0)  # 00:00
NIGHT_END   = dtime(4,0,0)  # 04:00
MONITOR_SLEEP = 0.5  # seconds between scans

class FraudMonitor(threading.Thread):
    def __init__(self, bank, stop_event=None):
        super().__init__(daemon=True)
        self.bank = bank  # reference to bank object/module
        self.stop_event = stop_event or threading.Event()
        # per-account recent withdrawals timestamps
        self.recent_withdrawals = defaultdict(lambda: deque())
        # per-account failed login timestamps / count
        self.failed_logins = defaultdict(lambda: deque())
        # store pending OTP verifications: account -> (otp, expiry_ts, action_details)
        self.pending_otps = {}
        # simple stats
        self.alerts = []  # (ts, account_id, reason, details)

    def add_withdraw_event(self, account_id, ts):
        dq = self.recent_withdrawals[account_id]
        dq.append(ts)
        # pop old
        cutoff = ts - WITHDRAWAL_WINDOW_SEC
        while dq and dq[0] < cutoff:
            dq.popleft()

    def add_failed_login(self, account_id, ts):
        dq = self.failed_logins[account_id]
        dq.append(ts)
        # keep only recent window (say 1 hour)
        cutoff = ts - 3600
        while dq and dq[0] < cutoff:
            dq.popleft()

    def check_withdrawal_rule(self, account_id):
        dq = self.recent_withdrawals[account_id]
        if len(dq) > MAX_WITHDRAWALS_IN_WINDOW:
            # freeze account
            if not self.bank.is_account_frozen(account_id):
                self.bank.freeze_account(account_id, reason="Rapid withdrawals")
                self._log_alert(account_id, "Rapid withdrawals", f"{len(dq)} within {WITHDRAWAL_WINDOW_SEC}s")
                return True
        return False

    def check_failed_login_rule(self, account_id):
        dq = self.failed_logins[account_id]
        if len(dq) > FAILED_LOGIN_LIMIT:
            # lock account login (but might still allow other ops depending on design)
            self.bank.lock_login(account_id, LOCKOUT_DURATION_SEC)
            self._log_alert(account_id, "Brute-force login", f"{len(dq)} failed")
            return True
        return False

    def check_time_of_day_rule(self, account_id, ts):
        # if transaction timestamp in night range flag it
        t = datetime.fromtimestamp(ts).time()
        in_night = False
        if NIGHT_START <= NIGHT_END:
            in_night = (t >= NIGHT_START and t < NIGHT_END)
        else:
            # range crossing midnight
            in_night = (t >= NIGHT_START or t < NIGHT_END)
        if in_night:
            self._log_alert(account_id, "Night activity", f"Transaction at {t}")
            # optionally freeze or just flag
            return True
        return False

    def check_large_transaction(self, account_id, amount, action_details):
        if amount >= LARGE_TRANSACTION_LIMIT:
            # create OTP and require verification before applying final transfer
            otp = self.bank.generate_otp(account_id)
            expiry = time.time() + 5*60  # 5 minutes validity
            self.pending_otps[account_id] = (otp, expiry, action_details)
            self._log_alert(account_id, "Large transaction - OTP required", f"Amount: {amount}")
            return True
        return False

    def verify_otp(self, account_id, otp_code):
        rec = self.pending_otps.get(account_id)
        if not rec:
            return False, "No OTP pending"
        otp, expiry, action_details = rec
        if time.time() > expiry:
            del self.pending_otps[account_id]
            return False, "OTP expired"
        if str(otp) == str(otp_code):
            # perform delayed action (action_details could be a callable or dict)
            # bank.perform_deferred(action_details)
            if callable(action_details):
                action_details()  # careful: ensure action_details is safe callable
            del self.pending_otps[account_id]
            return True, "OTP verified"
        else:
            return False, "Invalid OTP"

    def _log_alert(self, account_id, reason, details):
        ts = time.time()
        rec = (ts, account_id, reason, details)
        self.alerts.append(rec)
        # also register to bank-level log so it's persisted
        try:
            self.bank.log_fraud_alert(account_id, reason, details)
        except Exception:
            pass

    def run(self):
        # continuous monitor; note: real-time checks are also invoked directly when transactions happen
        while not self.stop_event.is_set():
            try:
                # scan recent events (withdrawals) for thresholds
                # copying keys to avoid mutation issues
                for acc in list(self.recent_withdrawals.keys()):
                    self.check_withdrawal_rule(acc)
                for acc in list(self.failed_logins.keys()):
                    self.check_failed_login_rule(acc)
                # cleanup expired pending otps
                now = time.time()
                expired = [acc for acc,(otp,exp,_) in self.pending_otps.items() if exp < now]
                for acc in expired:
                    del self.pending_otps[acc]
                time.sleep(MONITOR_SLEEP)
            except Exception as e:
                # don't die — log and continue
                try:
                    self._log_alert("SYSTEM", "MonitorException", str(e))
                except Exception:
                    pass
                time.sleep(1)
