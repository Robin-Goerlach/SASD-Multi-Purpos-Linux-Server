# H06 producer API and standalone check helper — 0.32.1

This milestone provides a local Python interface for trusted producers
and a separately buildable check-only target helper. Neither is
automatically installed. No remote scratch dispatch, sudo rule, apply
or actual production workspace operation is enabled.

## Producer API

Use only in reviewed root-side SASD applications whose scratch data is
explicitly reproducible and disposable. Do not elevate an ordinary
application merely to use this interface. Unprivileged producers and
existing applications are not integrated in this version. Never expose
these functions to arbitrary remote requests or through sudo. The
administrator must prepare the exact dedicated workspace, marker,
persistent lock, ownership/modes and mount configuration described in
SCRATCH-MAINTENANCE.md, and exclude all external cleanup mechanisms.

    from sasd_admin.scratch_producer import work_file, release

    with work_file("build-123") as stream:
        stream.write(b"reproducible scratch data")

    # Only after the application is finished with the file and all
    # readers/writers and duplicated handles are closed:
    release("build-123")

The stream is binary, write-only and exclusively created; no existing
file can be overwritten, and no caller path is accepted. Identifiers
are conventional ASCII, 1..120 characters, no slash, leading dot or
whitespace. A successful write context flushes/fsyncs data, closes the
stream, verifies file identity and fsyncs the directory. It does NOT
mark the file disposable. A raised exception preserves the work file;
there is no automatic deletion, retry or resume. An error after creation
may leave a work file requiring explicit review. Producer lock is held
through the entire write context; keep work bounded and avoid nesting.
No asynchronous lock wait; busy workspace is a failure. The API does
not enforce a byte quota or hard producer runtime limit.

The separate release operation is an explicit lifecycle transition.
It checks both names and the whole workspace under the same cooperative
lock as cleanup. The implementation uses directory-relative hardlink
creation followed by unlink of the work name; it never replaces an
existing destination. This is intentionally not an atomic rename.
If publication is interrupted after the link, the two names may remain
as links to the same inode. Future scans reject the unsafe link count,
or duplicate identifiers even on distinct inodes. The administrator
must inspect and reconcile the state; no automatic recovery is attempted.
Successful publication leaves one discard name and fsyncs the directory.
The caller must ensure no other reader, duplicated descriptor or future
consumer still needs the file. The API cannot prove that lifecycle
condition. Do not reopen discard files as inputs. ctime starts a fresh
minimum seven-day waiting period after publication. No file names or
contents are recorded by the maintenance reports.

## Build the standalone helper (unprivileged controller)

From a reviewed checkout or installed toolbox, as a non-root user:

    python3 -m sasd_admin.scratch_bundle ./scratch-check

The module creates a new local file only, mode 0600, fails if it exists,
and prints the SHA-256. The zipapp contains a fixed ordered set of
reviewed modules with fixed ZIP metadata and a system Python isolated
shebang. No arbitrary included files, no build-time dependencies beyond
the standard library, no producer API inside the bundle. Rebuilding
identical source bytes gives identical bundle bytes. Record the digest
and review the exact sources. The archive is not a signature, and
reproducibility does not establish safety. Do not build from an
untrusted checkout. The build does not install or activate anything.

For a separately authorized disposable Debian VM, a local administrator
may install the reviewed bytes as the fixed file
/usr/local/libexec/sasd/scratch-check (root-owned 0755, trusted
non-writable ancestors), verify the installed digest, and prepare
the separate scratch policy at the console. Do not execute a
user-writable file as root. The helper requires the exact installed
path, trusted regular single-link file, isolated/no-site interpreter,
real/effective UID 0. No automatic policy or workspace provisioning.

    /usr/local/libexec/sasd/scratch-check --check

This is a manual console procedure, not a proof of physical console
presence. It observes local policy, accounts, root mount, marker,
workspace, cooperative lock and eligible file counts, using only
target policy limits. A separate --check-delegated argument also
requires sudo-supplied user and UID matching the local grant, under
a future independently administered exact check-only sudo rule.
Do NOT grant that rule yet: controller integration and native sudo
review are pending. No general interpreter permission. The helper
reports installed bundle digest and version on completed checks;
this is version consistency, not remote attestation. --apply and
any other arguments are rejected. The helper has an ordinary
35-second alarm and the core a 30-second guard deadline, not
guaranteed interruption of kernel I/O.

## Tests and next step

CI tests real temporary-file creation, non-overwriting publication,
real flock contention, failed writes, interrupted publication and
blocked cleanup, root guard, bundle byte reproducibility, isolated
Python execution and rejection of apply. The test substitutes only
the fixture workspace and ownership/UID predicates; no actual
privileged invocation is performed. Actual producer integration,
the filesystem and target helper console checks remain unaccepted.

Next: validate the complete scratch success envelope, match bundle
digest, account and policy bounds on the controller, reuse the pinned
SSH transport and independent root measurement. Actual apply remains
a separate review gate. No production rollout or monitoring scheduler.
