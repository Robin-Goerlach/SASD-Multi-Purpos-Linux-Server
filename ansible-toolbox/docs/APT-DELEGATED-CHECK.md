# APT delegated check — 0.31.3

Development candidate. Adds a controller-to-target check-only path using
a fixed, separately installed executable and the existing pinned SSH
transport. No apply command, cache cleanup or automatic installation.
No privilege configuration has been installed by this repository change.

    playbookctl privileged-precheck maintain/filesystem/apt-cache-cleanup lab01 \
        -i /absolute/private/hosts.yml --source-root . --confirm-privileged-precheck

Only run after explicit authorization of a disposable Debian 12/13 lab
host and review of both policies and target privileges. This command can
temporarily acquire native APT/dpkg locks; it is not periodic monitoring.
The controller checks and rechecks the root-owned policy and exact host
pin before using a fixed Ansible command (no general become). Timeout
defaults to 45 seconds. The target command invokes only the fixed
check-only executable, using noninteractive sudo. No user-supplied
arguments, paths or interpreter options are passed through.

## Target installation and privilege boundary (manual lab review only)

Review the committed apt_target.py and its SHA-256, then have a local
root administrator install the exact bytes as
/usr/local/libexec/sasd/apt-cache-check, root-owned mode 0755, with
root-owned non-writable ancestor directories. The fixed shebang uses
system Python with isolated mode and no site processing. Do not execute
the checkout itself as root. No automatic installation or sudoers file
is provided. A separate local policy must match the intended target
account and UID. See APT-TARGET-HELPER.md for the check-only policy.

If the administrator chooses to enable delegated lab checks, review
the effective sudo policy with visudo and sudo -l. Permit only the
exact installed executable with the single literal --check-delegated
argument, run as root, noninteractive, with environment reset and
NOSETENV; prefer a reviewed command digest binding as well. Never grant
the interpreter, arbitrary command arguments, a shell, broad Ansible
become or unrestricted sudo. Do not preserve caller-provided SUDO_*
variables, Python settings or APT settings. The actual sudo implementation
must supply the invoking account and numeric UID. The helper treats
these fields as trustworthy only under that separately administered
sudo boundary; they are not cryptographic proof, and a privileged actor
can forge them. Check for other effective sudo grants before enabling.
No rule is rendered or installed automatically.

The delegated path requires root real/effective UID, isolated Python,
the exact installed path, trusted file ownership/mode and no symlinks.
SUDO_USER/SUDO_UID must match the current local target grant and the
unambiguous local account database. It reports a digest of the installed
file read at check time; the controller compares it with its own
installed helper source bytes. This is a version consistency check,
not remote attestation or proof of the actually loaded executable in
the presence of a compromised host or root racing the file. The
existing local --check path remains usable by a console administrator
and does not establish delegated caller identity. --apply is rejected.

## Combined evidence

Both policies remain independently administered. The effective trigger
is min(controller trigger, target trigger), and the required minimum
free bytes is max(controller minimum, target minimum). A successful
delegated check must report consistent target observations, current
target policy, correct caller account, helper digest/version, native
locks held during check, and an empty partial directory. The controller
validates the complete success envelope and recomputes the target and
combined decisions. A mismatched report, nonzero native code, stderr
warning or unavailable evidence fails closed. Failed raw helper/sudo
output is not returned. No claim is made that locks remain held after
the check. The result remains execution_enabled=false,
approval_granted=false, apply_enabled=false and verification_passed=null.
No action follows a candidate result.

## Required lab gates before any future apply

- Actual SSH connection with correct pin and explicit wrong-pin rejection.
- Exact sudo rule with intended account; wrong account, wrong UID,
  missing policy, expired grant, arbitrary arguments and environment
  override must fail. Confirm the account has no broader sudo rights.
- Confirm installed helper and interpreter trust; changed version or
  digest must be rejected by the controller. Check direct local console
  path separately. Confirm sudo behavior on Debian 12 and 13.
- Test real native APT locks, unsafe layout, partial directory and
  effective root-side config. Test both stricter-controller and
  stricter-target thresholds. Do not deliberately fill production disks.
- Review target-side operation serialization and root-side APT config
  and hooks before implementing apply. No cleanup or production rollout
  is authorized by this milestone.

CI exercises only disposable local fixtures and mocked native dispatch.
Actual sudo, SSH and target filesystem acceptance remain open.
