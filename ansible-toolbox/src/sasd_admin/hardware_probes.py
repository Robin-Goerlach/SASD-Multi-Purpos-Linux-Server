"""Fixed target-side Linux hardware observations; no device opens or writes."""

HARDWARE_COMMANDS = ("info", "temperature", "thermal-zones", "fans",
                     "power", "throttling", "ecc", "watchdog", "firmware", "battery")

# Only this constant program is sent to ansible.builtin.command. The final
# argument is selected from HARDWARE_COMMANDS, never caller-controlled code.
HARDWARE_PROBE = r"""
import json, os, re, shutil, subprocess, sys
from pathlib import Path

SYS = Path("/sys")
errors = 0

def read(path, numeric=False):
    global errors
    try:
        with path.open("rb") as stream:
            raw = stream.read(4097)
        if len(raw) > 4096:
            raise ValueError()
        text = raw.decode("utf-8").rstrip("\x00\n\r").strip()
        if not text or len(text) > 256 or not all(c.isprintable() for c in text):
            raise ValueError()
        if numeric:
            if not re.fullmatch(r"-?[0-9]{1,20}", text):
                raise ValueError()
            value = int(text)
            if not -(1<<63) <= value < (1<<64):
                raise ValueError()
            return value
        return text
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        errors += 1
        return None

def children(path, pattern):
    global errors
    try:
        selected = []
        for child in path.iterdir():
            if re.fullmatch(pattern, child.name):
                selected.append(child)
                if len(selected) > 128:
                    raise ValueError()
        return sorted(selected)
    except FileNotFoundError:
        return []
    except (OSError, ValueError):
        errors += 1
        return []

def nonnegative(path):
    global errors
    value = read(path, True)
    if value is not None and value < 0:
        errors += 1
        return None
    return value

def model():
    return read(SYS / "firmware/devicetree/base/model")

def is_pi():
    value = model()
    return value is not None and value.startswith("Raspberry Pi ")

def firmware_command(argument):
    global errors
    executable = shutil.which("vcgencmd")
    if not executable:
        return None
    try:
        run = subprocess.run([executable, argument], stdin=subprocess.DEVNULL,
                             capture_output=True, text=True, timeout=5)
        if run.returncode or len(run.stdout) > 4096:
            raise ValueError()
        return run.stdout.strip()
    except (OSError, ValueError, subprocess.SubprocessError):
        errors += 1
        return None

def info():
    dmi = SYS / "class/dmi/id"
    return [{"architecture": os.uname().machine, "logical_cpus_visible": os.cpu_count(),
             "device_tree_model": model(), "system_vendor": read(dmi / "sys_vendor"),
             "product_name": read(dmi / "product_name"),
             "board_name": read(dmi / "board_name")}]

def thermal(detail):
    rows = []
    for zone in children(SYS / "class/thermal", r"thermal_zone[0-9]+"):
        row = {"id": zone.name, "type": read(zone / "type"),
               "temperature_millicelsius": read(zone / "temp", True)}
        if detail:
            row["mode"] = read(zone / "mode")
            row["trips"] = [{"id": item.name.split("_")[2],
                             "temperature_millicelsius": read(item, True),
                             "type": read(zone / item.name.replace("_temp", "_type"))}
                            for item in children(zone, r"trip_point_[0-9]+_temp")]
        rows.append(row)
    return rows

def hwmon(kind):
    rows = []
    for chip in children(SYS / "class/hwmon", r"hwmon[0-9]+"):
        driver = read(chip / "name")
        for entry in children(chip, kind + r"[0-9]+_input"):
            channel = entry.name.removesuffix("_input") if hasattr(str, "removesuffix") else entry.name[:-6]
            row = {"id": chip.name + "/" + channel, "driver": driver,
                   "label": read(chip / (channel + "_label"))}
            if kind == "fan":
                row["rpm"] = nonnegative(entry)
            else:
                # A few drivers expose voltage here; preserve raw input.
                row["raw_temp_input"] = read(entry, True)
            rows.append(row)
            if len(rows) > 256:
                raise ValueError()
    return rows

def supplies(battery_only):
    rows = []
    for supply in children(SYS / "class/power_supply", r"[A-Za-z0-9_.:-]+"):
        kind = read(supply / "type")
        if battery_only and kind != "Battery":
            continue
        row = {"id": supply.name, "type": kind, "status": read(supply / "status"),
               "online": nonnegative(supply / "online"),
               "present": nonnegative(supply / "present"),
               "voltage_microvolt": read(supply / "voltage_now", True),
               "current_microamp": read(supply / "current_now", True),
               "power_microwatt": read(supply / "power_now", True)}
        if battery_only:
            row.update(capacity_percent=nonnegative(supply / "capacity"),
                       energy_now_microwatthour=nonnegative(supply / "energy_now"),
                       energy_full_microwatthour=nonnegative(supply / "energy_full"),
                       energy_full_design_microwatthour=nonnegative(supply / "energy_full_design"),
                       charge_now_microamp_hour=nonnegative(supply / "charge_now"),
                       charge_full_microamp_hour=nonnegative(supply / "charge_full"),
                       charge_full_design_microamp_hour=nonnegative(supply / "charge_full_design"),
                       cycle_count=nonnegative(supply / "cycle_count"))
            if row["capacity_percent"] is not None and row["capacity_percent"] > 100:
                global errors
                errors += 1
                row["capacity_percent"] = None
        rows.append(row)
    return rows

def ecc():
    return [{"id": controller.name, "corrected_errors": nonnegative(controller / "ce_count"),
             "uncorrected_errors": nonnegative(controller / "ue_count")}
            for controller in children(SYS / "devices/system/edac/mc", r"mc[0-9]+")]

def watchdog():
    # Reading these sysfs attributes cannot start or pet /dev/watchdog.
    return [{"id": device.name, "identity": read(device / "identity"),
             "state": read(device / "state"), "status_raw": read(device / "status"),
             "bootstatus_raw": read(device / "bootstatus"),
             "nowayout": nonnegative(device / "nowayout"),
             "timeout_seconds": nonnegative(device / "timeout")}
            for device in children(SYS / "class/watchdog", r"watchdog[0-9]+")]

def firmware():
    dmi = SYS / "class/dmi/id"
    row = {"bios_vendor": read(dmi / "bios_vendor"), "bios_version": read(dmi / "bios_version"),
           "bios_date": read(dmi / "bios_date"), "device_tree_model": model(),
           "pi_firmware_version": None}
    if is_pi():
        version = firmware_command("version")
        if version and len(version) <= 1024 and all(c.isprintable() or c == "\n" for c in version):
            row["pi_firmware_version"] = version
    return [row]

def throttle():
    if not is_pi():
        return []
    value = firmware_command("get_throttled")
    if value is None:
        return []
    match = re.fullmatch(r"throttled=0x([0-9a-fA-F]{1,8})", value)
    if not match:
        raise ValueError()
    return [{"mask": int(match[1], 16)}]

try:
    command = sys.argv[1]
    actions = {"info": info, "temperature": lambda: thermal(False) + hwmon("temp"),
               "thermal-zones": lambda: thermal(True), "fans": lambda: hwmon("fan"),
               "power": lambda: supplies(False), "battery": lambda: supplies(True),
               "ecc": ecc, "watchdog": watchdog, "firmware": firmware, "throttling": throttle}
    rows = actions[command]()
    print(json.dumps({"records": rows, "read_errors": errors}, ensure_ascii=True))
except (OSError, ValueError, KeyError, IndexError):
    raise SystemExit("Hardware query failed or exceeded its limits.")
"""

