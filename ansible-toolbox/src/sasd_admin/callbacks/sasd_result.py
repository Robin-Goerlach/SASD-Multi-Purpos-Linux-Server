"""Small stdout callback for a single fixed ad-hoc task."""
import json
import os
from pathlib import Path
from ansible.plugins.callback import CallbackBase

class CallbackModule(CallbackBase):
    CALLBACK_VERSION = 2.0
    CALLBACK_TYPE = "stdout"
    CALLBACK_NAME = "sasd_result"

    def _emit(self, result, status):
        raw = result._result
        # Restrict output to known module fields, never invocation/arguments.
        fields = ("ping", "ansible_facts", "stdout", "stderr", "rc", "msg",
                  "failed", "unreachable", "skipped")
        data = {field: raw[field] for field in fields if field in raw}
        value = {"host": result._host.get_name(), "status": status, "data": data}
        path = Path(os.environ["SASD_RESULT_FILE"])
        content = json.dumps(value, ensure_ascii=True)
        if len(content.encode("utf-8")) > 1024 * 1024:
            raise ValueError("SASD result too large")
        # A second event is not expected for one task/host.
        with path.open("x", encoding="utf-8") as stream:
            stream.write(content)

    def v2_runner_on_ok(self, result):
        self._emit(result, "ok")

    def v2_runner_on_failed(self, result, ignore_errors=False):
        self._emit(result, "failed")

    def v2_runner_on_unreachable(self, result):
        self._emit(result, "unreachable")

    def v2_runner_on_skipped(self, result):
        self._emit(result, "skipped")

