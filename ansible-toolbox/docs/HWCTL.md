# hwctl 0.15.0 – read-only Linux hardware diagnostics

One exact active inventory host, common Ansible executor and JSON contract.
No additional Python packages, sensor installation, driver loading, sudo,
hardware control, firmware update or automatic alarm decision.

    hwctl temperature -g lab01
    hwctl -g fans lab01
    hwctl throttling lab01 -g --format json
    hwctl watchdog --profile rnd lab01

| Command | Observation |
| --- | --- |
| info | Architecture, visible logical CPUs, device-tree model, selected DMI vendor/model |
| temperature | Thermal-zone temperatures and raw hwmon temp inputs |
| thermal-zones | Thermal zone types, modes and exposed trip points |
| fans | hwmon tachometer inputs in RPM |
| power | power_supply class type, online/present/status, voltage/current/power |
| throttling | Raspberry Pi vcgencmd get_throttled (optional) |
| ecc | EDAC memory-controller corrected/uncorrected error counters |
| watchdog | Watchdog sysfs identity, state, timeout and raw flags |
| firmware | DMI BIOS vendor/version/date and optional Pi firmware version |
| virtualization | Existing filtered Ansible virtualization facts |
| battery | Battery power_supply data, percent, energy, charge and cycles |

Sysfs classes may not exist, may be inaccessible, or may not report all
attributes on every driver, VM or architecture. Missing attributes are
null, not zero. No usable measurement returns not_supported/exit 5, not a
healthy reading; actual read/format errors return 7 with partial results.
Hardware data is bounded; there is no recursive filesystem scan. Sensor
identifiers may change on reboot. No serial numbers, UUIDs, MAC addresses
or unrestricted DMI/firmware dump. Trust the target kernel/filesystem.
A privileged attacker could forge observations.

Thermal zone temperatures are reported in millidegrees Celsius, without
rounding; hwmon temp inputs are retained as raw numbers because some
drivers expose voltage rather than temperature. The two sources may refer
to the same physical sensor. No universal alarm threshold. Fan 0 RPM is a
real reading, not automatically a failure. No PWM or fan speed writes.
Power-supply voltage/current/power use microvolts/microamps/microwatts;
battery energy uses microwatt-hours and charge uses microamp-hours.
Do not mix energy and charge fields. No battery wear verdict or inferred
capacity when the driver does not supply it.

The Pi query runs only when device-tree model starts with Raspberry Pi and
vcgencmd is installed. It decodes bits 0–3 (current undervoltage, frequency
cap, throttling, soft temperature limit), 16–19 (historical indications),
and retains unknown bits. A historical flag does not mean the condition
is current. Zero means no recognized flags set in that report, not a PSU
health guarantee. No flag reset. Firmware version is informational only;
no EEPROM access, version comparison or update. Device-tree model alone
is not firmware version evidence.

EDAC counters reflect only exposed memory controllers, may reset and are
not a memory test. Watchdog metadata is read from sysfs only: never open
/dev/watchdog or /dev/watchdogN, never arm/pet/stop a watchdog, no intentional
reboot or test. No guarantee that the watchdog is operational.

Default deadline 30 seconds (1–120); remote command 20 seconds. Existing
hostctl facts are reused for virtualization. Existing diskctl remains the
storage-health tool; sasd_health.py retains site-specific AP health and
threshold logic. No scheduling, monitoring engine or changes to the site.
Tested with synthetic sysfs trees (including missing fields and zero
readings), simulated Raspberry Pi flags, and a native local Ansible info
probe. Actual ARM/Raspberry Pi, ECC hardware, fan/watchdog devices and
Debian/Rocky/openSUSE SSH acceptance are still outstanding.

References:
- https://www.raspberrypi.com/documentation/computers/os.html#vcgencmd
- https://docs.kernel.org/hwmon/sysfs-interface.html
- https://docs.kernel.org/power/power_supply_class.html
- https://docs.kernel.org/watchdog/watchdog-api.html

