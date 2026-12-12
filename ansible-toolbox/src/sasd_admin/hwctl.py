"""Read-only hardware diagnostics; unavailable observations are not zero."""
import json
import re
import sys

from .cli_common import run_cli
from .remote import RemoteError, ansible_probe

DESCRIPTIONS = {
    "info": "Selected model, vendor, architecture and visible logical CPUs",
    "temperature": "Thermal zone temperatures and raw hwmon temperature inputs",
    "thermal-zones": "Thermal zones and exposed trip points",
    "fans": "Exposed fan tachometer readings",
    "power": "Visible power supply status and measurements",
    "throttling": "Raspberry Pi current and historical firmware throttle flags",
    "ecc": "Visible EDAC memory-controller error counters",
    "watchdog": "Watchdog sysfs metadata only; never opens device",
    "firmware": "Selected DMI and Raspberry Pi firmware information",
    "virtualization": "Reuse filtered Ansible virtualization facts",
    "battery": "Visible battery capacity, energy, charge and cycle counters",
}
BITS = {0: "undervoltage_now", 1: "frequency_capped_now",
        2: "throttled_now", 3: "soft_temperature_limit_now",
        16: "undervoltage_occurred", 17: "frequency_cap_occurred",
        18: "throttling_occurred", 19: "soft_temperature_limit_occurred"}

# Exact row schemas, not arbitrary fields from the remote host.
THERMAL = {"id", "type", "temperature_millicelsius"}
HWMON = {"id", "driver", "label"}
POWER = {"id", "type", "status", "online", "present", "voltage_microvolt",
         "current_microamp", "power_microwatt"}
BATTERY = POWER | {"capacity_percent", "energy_now_microwatthour",
    "energy_full_microwatthour", "energy_full_design_microwatthour",
    "charge_now_microamp_hour", "charge_full_microamp_hour",
    "charge_full_design_microamp_hour", "cycle_count"}
SCHEMAS = {
    "info": [{"architecture", "logical_cpus_visible", "device_tree_model",
              "system_vendor", "product_name", "board_name"}],
    "temperature": [THERMAL, HWMON | {"raw_temp_input"}],
    "thermal-zones": [THERMAL | {"mode", "trips"}],
    "fans": [HWMON | {"rpm"}],
    "power": [POWER], "battery": [BATTERY],
    "ecc": [{"id", "corrected_errors", "uncorrected_errors"}],
    "watchdog": [{"id", "identity", "state", "status_raw", "bootstatus_raw", "nowayout", "timeout_seconds"}],
    "firmware": [{"bios_vendor", "bios_version", "bios_date", "device_tree_model", "pi_firmware_version"}],
    "throttling": [{"mask"}],
}
NUMERIC = (BATTERY - {"id", "type", "status"}) | {
    "temperature_millicelsius", "raw_temp_input", "rpm", "logical_cpus_visible",
    "corrected_errors", "uncorrected_errors", "nowayout", "timeout_seconds", "mask"}
SIGNED = {"temperature_millicelsius", "raw_temp_input", "voltage_microvolt",
          "current_microamp", "power_microwatt"}


def need(condition):
    if not condition:
        raise RemoteError("Malformed hardware observation; no raw output disclosed.")


def scalar(key, value):
    if value is None:
        return
    if key in NUMERIC:
        need(type(value) is int and (-(1<<63) if key in SIGNED else 0) <= value < (1<<64))
        if key == "capacity_percent":
            need(value <= 100)
    else:
        need(isinstance(value, str) and 0 < len(value) <= (1024 if key == "pi_firmware_version" else 256)
             and all(c.isprintable() or (key == "pi_firmware_version" and c == "\n") for c in value))


def parse(command, raw):
    need(isinstance(raw, str))
    try:
        document = json.loads(raw)
    except (ValueError, RecursionError) as exc:
        raise RemoteError("Invalid hardware JSON.") from exc
    need(isinstance(document, dict) and set(document) == {"records", "read_errors"})
    rows = document["records"]
    need(type(document["read_errors"]) is int and 0 <= document["read_errors"] <= 100000
         and isinstance(rows, list) and len(rows) <= 384)
    if command in {"info", "firmware"}:
        need(len(rows) == 1)
    if command == "throttling":
        need(len(rows) <= 1)
    for row in rows:
        need(isinstance(row, dict) and set(row) in SCHEMAS[command])
        if "id" in row:
            need(isinstance(row["id"], str))
        for key, value in row.items():
            if key == "trips":
                need(isinstance(value, list) and len(value) <= 128)
                for trip in value:
                    need(isinstance(trip, dict) and set(trip) == {"id", "temperature_millicelsius", "type"})
                    for field, item in trip.items():
                        scalar(field, item)
            else:
                scalar(key, value)
        if command == "throttling":
            need(type(row["mask"]) is int and 0 <= row["mask"] <= 0xffffffff)
    return document


def decode_throttle(mask):
    return {"mask": mask, "mask_hex": hex(mask),
            "flags": {name: bool(mask & (1 << bit)) for bit, name in BITS.items()},
            "unknown_bits": mask & ~sum(1 << bit for bit in BITS)}


def transform(command, result):
    native = result.get("data", {})
    need(isinstance(native, dict))
    if result["exit_code"] != 0:
        result["data"] = {"rc": native.get("rc")}
        if native.get("rc") == 124:
            result.update(status="error", exit_code=6, error="Remote hardware query timed out.")
        else:
            result["error"] = "Hardware query failed; check prerequisites and existing permissions."
        return
    if command == "virtualization":
        facts = native.get("ansible_facts")
        need(isinstance(facts, dict))
        data = {key: facts.get("ansible_virtualization_" + key) for key in ("type", "role")}
        for value in data.values():
            scalar("type", value)
        result["data"] = {"virtualization": data}
        if not all(data.values()):
            result.update(status="not_supported", exit_code=5, error="Virtualization facts unavailable.")
        result["note"] = "Ansible virtualization detection, not proof of bare-metal or hypervisor security."
        return
    document = parse(command, native.get("stdout"))
    rows = document["records"]
    result["data"] = document
    # A row describing a class or device is not necessarily a usable reading.
    measurement_keys = {
        "temperature": {"temperature_millicelsius", "raw_temp_input"},
        "thermal-zones": {"temperature_millicelsius", "mode", "type"},
        "fans": {"rpm"}, "power": POWER - {"id", "type"},
        "battery": BATTERY - {"id", "type"}, "ecc": {"corrected_errors", "uncorrected_errors"},
        "watchdog": {"state", "status_raw", "bootstatus_raw", "timeout_seconds", "nowayout"},
        "firmware": {"bios_version", "bios_date", "pi_firmware_version"}, "throttling": {"mask"},
        "info": {"architecture", "logical_cpus_visible"},
    }[command]
    usable = any(any(row.get(key) is not None for key in measurement_keys) for row in rows)
    document["availability"] = "observed" if usable else "unknown"
    if document["read_errors"]:
        result.update(status="failed", exit_code=7,
                      error="One or more hardware attributes could not be read; report incomplete.")
    elif not usable:
        result.update(status="not_supported", exit_code=5,
                      error="No usable observation exposed; hardware, driver or optional tool may be absent.")
    if command == "throttling" and rows:
        document["throttling"] = decode_throttle(rows[0]["mask"])
    if command == "temperature":
        result["note"] = "Thermal zones use millidegrees Celsius; hwmon raw inputs may be voltage for some drivers."
    elif command == "throttling":
        result["note"] = "Current and historical Raspberry Pi firmware flags; unknown bits retained; no reset."
    elif command == "watchdog":
        result["note"] = "Sysfs metadata only; no watchdog device opened, armed, stopped or tested."
    elif command == "ecc":
        result["note"] = "Visible cumulative EDAC counters; absence does not prove ECC is absent or memory healthy."
    elif command == "power":
        result["note"] = "Visible power_supply class only; not a PSU load or Raspberry Pi undervoltage test."
    else:
        result["note"] = "Visible hardware/driver observations only; no health or coverage verdict."


def execute(target, command, timeout):
    result = ansible_probe(target, "hardware." + command, timeout)
    transform(command, result)
    return result


def main(argv=None, *, describe=False):
    return run_cli("hwctl", "hardware", DESCRIPTIONS, execute, argv, describe=describe)


if __name__ == "__main__":
    sys.exit(main())

