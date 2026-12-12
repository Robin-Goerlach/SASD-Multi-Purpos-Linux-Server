# lvmctl 0.22.0 – LVM diagnostics via Ansible ad-hoc

    lvmctl pv -g lab01
    lvmctl vg -g lab01
    lvmctl lv -g lab01
    lvmctl capacity -g lab01 --format json
    lvmctl free -g lab01
    lvmctl snapshots -g lab01
    lvmctl thin-pools -g lab01
    lvmctl usage -g lab01

All use a single explicit inventory host and fixed LVM2 pvs/vgs/lvs
reporting commands, selected fields, JSON, byte units, no suffixes.
Metadata-only reports use --readonly; usage deliberately uses ordinary
lvs to query live data/metadata utilization. In metadata-only mode LVM
does not communicate with device-mapper, so live state cannot be inferred.
Ordinary lvs may scan devices, acquire normal locks and update runtime
caches; it does not request volume activation or metadata changes.
Run only with existing authorized access. No automatic sudo, grants,
device changes, scans with pvscan, activation, resize, snapshot creation,
repair or removal. Never add blanket LVM/root privileges for diagnostics.

pv shows PV names and allocation; vg shows VG capacities; lv shows visible
LV metadata. capacity/free derive allocated and unallocated VG bytes,
not filesystem free space. Do not sum thin LV logical sizes as physical
allocation. snapshots lists visible volumes with origin metadata; not
all historical snapshots or proof of valid backup. thin-pools identifies
visible LVs whose type attribute starts with t. usage shows data_percent
and metadata_percent for visible LVs when exposed. The meanings of these
percentages depend on LV type (e.g. thin pool vs snapshot); do not sum
them or interpret them as universal filesystem utilization. Null means
unknown/not exposed. Metadata-only lv_attr runtime positions cannot
establish active or healthy state. Duplicate names/ambiguous reports,
unexpected fields, rounded sizes and warnings fail conservatively.
No hidden/internal LV listing, foreign/shared VG guarantees, full
device-mapper graph, or PV-to-LV extent mapping. Empty visible result
does not establish that no LVM is installed. No independent health verdict.

LVM2 target tools optional, no new controller dependency. Native warnings
are flagged and raw stderr withheld; exit 0 with warnings becomes 7.
Missing live counters return 5. Default controller deadline 30 s,
remote deadline 20 s; LVM commands may cause I/O, so avoid frequent polling
on old machines. Existing diskctl remains the filesystem tool and raidctl
the Linux MD tool. Tests use synthetic report fixtures, fake executable
and native local Ansible callback. No actual LVM device scan or live
thin-pool acceptance in CI. Bookworm, Debian 13, Rocky and openSUSE
compatibility and permissions must be tested in disposable labs.

Reference: https://manpages.debian.org/bookworm/lvm2/lvs.8.en.html
