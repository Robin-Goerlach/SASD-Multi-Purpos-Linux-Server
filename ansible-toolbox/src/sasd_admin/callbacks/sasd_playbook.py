"""Bounded stdout callback for the reviewed four-task diagnostic template."""
import json
import os
from ansible.plugins.callback import CallbackBase

MAX_TEXT = 65536
MAX_REPORT = 512 * 1024
TASKS = (
    "Require exactly one inventory target",
    "Run bounded read-only probes",
    "Report each probe and return code",
    "Fail if a required probe did not complete",
)

class CallbackModule(CallbackBase):
    CALLBACK_VERSION = 2.0
    CALLBACK_TYPE = "stdout"
    CALLBACK_NAME = "sasd_playbook"

    def __init__(self):
        super().__init__()
        self.events = []
        self.probes = []
        self.plays = 0
        self.invalid = False

    def v2_playbook_on_play_start(self, play):
        self.plays += 1
        if self.plays != 1:
            self.invalid = True

    def event(self, result, state):
        try:
            raw = result._result
            name = result._task.get_name()
            host = result._host.get_name()
            if (host != "sasd_target" or name not in TASKS or len(self.events) >= 4
                    or raw.get("_ansible_no_log") or "censored" in raw):
                self.invalid = True
                return
            self.events.append({"task": name, "state": state})
            if name != TASKS[1] or state != "ok":
                return
            items = raw.get("results")
            if not isinstance(items, list) or not 1 <= len(items) <= 16:
                self.invalid = True
                return
            for item in items:
                if (not isinstance(item, dict) or item.get("_ansible_no_log")
                        or "censored" in item or item.get("skipped") or item.get("changed")):
                    self.invalid = True
                    return
                meta = item.get("item")
                rc = item.get("rc")
                stdout = item.get("stdout", "")
                stderr = item.get("stderr", "")
                if (not isinstance(meta, dict) or not isinstance(meta.get("label"), str)
                        or len(meta["label"]) > 512 or type(meta.get("required")) is not bool
                        or type(rc) is not int or not isinstance(stdout, str)
                        or not isinstance(stderr, str)
                        or len(stdout.encode("utf-8")) > MAX_TEXT
                        or len(stderr.encode("utf-8")) > MAX_TEXT):
                    self.invalid = True
                    return
                self.probes.append({"label":meta["label"], "required":meta["required"],
                                    "rc":rc, "stdout":stdout if rc == 0 else None,
                                    "stderr_present":bool(stderr.strip())})
                if len(json.dumps(self.probes, ensure_ascii=True).encode("utf-8")) > MAX_REPORT:
                    self.invalid = True
                    return
        except (AttributeError, TypeError, ValueError, UnicodeError):
            self.invalid = True

    def v2_runner_on_ok(self, result):
        self.event(result, "ok")

    def v2_runner_on_failed(self, result, ignore_errors=False):
        self.event(result, "failed")
        if ignore_errors:
            self.invalid = True

    def v2_runner_on_unreachable(self, result):
        self.event(result, "unreachable")

    def v2_runner_on_skipped(self, result):
        self.event(result, "skipped")

    def v2_playbook_on_stats(self, stats):
        hosts = sorted(stats.processed)
        if hosts != ["sasd_target"]:
            self.invalid = True
        recap = stats.summarize("sasd_target") if not self.invalid else {}
        report = {"plays":self.plays,"valid":not self.invalid,
                  "hosts":hosts if not self.invalid else [],
                  "events":self.events if not self.invalid else [],
                  "probes":self.probes if not self.invalid else [],"recap":recap}
        content = json.dumps(report, ensure_ascii=True).encode("utf-8")
        if len(content) > MAX_REPORT:
            content = b'{"valid":false}'
        fd = os.open(os.environ["SASD_RESULT_FILE"],
                     os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd,"wb") as stream:
            stream.write(content)
