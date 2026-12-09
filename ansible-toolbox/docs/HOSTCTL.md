# hostctl 0.5.0 – M05/M06 first increment

Run from the controller with a reviewed private static inventory. No automatic
discovery, scheduling, group execution, privilege escalation or changes to
remote configuration. Inventory CLI remains usable without Ansible; hostctl
requires ansible-core and OpenSSH for the remote probes. Python and PyYAML
remain the only package runtime requirements. Tested development target:
ansible-core 2.19–2.21; use supported controller/target Python versions.

Example for an explicitly authorized test host (documentation address only):

    inventory add lab01 -l --address 192.0.2.10 --user ops
    hostctl dns -l lab01
    hostctl -l tcp lab01
    hostctl ssh-check lab01 -l
    hostctl ping -l lab01 --format json
    hostctl facts -l lab01
    hostctl uptime -l lab01
    hostctl kernel -l lab01

All scope flags work before/after commands, including --profile and -i.
An explicit non-root ansible_user is mandatory, including for DNS/TCP in this
first increment. The port is taken from ansible_port or defaults to 22.
DNS resolves using the controller resolver; TCP/reachability tests the SSH
port, not ICMP; ssh-check runs the fixed true command over authenticated SSH;
ping tests Ansible module execution and usable target Python, not ICMP.
facts returns a restricted list of facts, not environment or full network data.
uptime/kernel are fixed commands with remote GNU timeout (required on target).
Remote probes create ordinary SSH/Ansible session artifacts/logs; changed=false
means no intended persistent configuration change, not zero side effects.

Trust the controller, installed Python/Ansible/SSH, PATH, HOME, SSH keys,
ssh-agent, inventory and ancestor directories. The tools validate the immediate
inventory parent/file, not every ancestor or ACL. Ansible gets a temporary
one-host snapshot (no group_vars/host_vars or arbitrary Ansible settings),
private config, fixed modules and a restricted environment. SSH uses direct
connections, strict known_hosts verification, noninteractive public-key
authentication, no forwarding or multiplex reuse; user SSH configuration is
deliberately not loaded (-F /dev/null). Verify the target host key separately,
e.g. at the local console before using these tools; never auto-accept keys.
ProxyJump, SSH aliases/config, custom key paths and group inheritance are not
supported in this increment. Default keys and a trusted ssh-agent can be used.
The inventory file is not an authorization system; only authorized targets.
Do not run the tool as a privileged controller account unnecessarily.

Result schema 1: tool_id, host, inventory, status, changed, exit_code, backend_rc
(where available), duration_ms (where available), data/error. Text is formatted
JSON initially, --format json is a compact single JSON object. No persistent
remote output is stored. Protect outputs and do not paste into public logs.
Exit 0 = operation completed (not proof of service health), 2 = CLI usage,
3 = invalid target/inventory, 4 = connection/probe failure, 5 = missing local
prerequisite or OS failure, 6 = controller deadline, 7 = execution/result failure.
Timeout is 30 seconds by default (1–120); process group terminated locally
on deadline, remote work may outlive connection. Remote command timeouts are
independent. Since 0.26.0 each local captured stream has a hard 1 MiB byte limit.
The Ansible callback file is also limited to 1 MiB; native remote/Ansible
internal capture is not bounded by the local pipe limit. No automatically retried operation.

The small private stdout callback uses native Ansible's callback API instead
of the deprecated tree callback or ansible-runner. CI tests real local ping
and filtered setup with it, and mocks SSH/target selection. Remote SSH,
different distributions, jump-host support and end-to-end remote resource
limits are not yet accepted. Next: extend shared operation registry for diskctl and
CPU/RAM, add lab SSH/negative tests and improve text output before release.

References:
- https://docs.ansible.com/projects/ansible/latest/plugins/callback.html
- https://docs.ansible.com/projects/ansible/latest/collections/ansible/builtin/tree_callback.html
- https://docs.ansible.com/projects/ansible/latest/collections/ansible/builtin/ssh_connection.html
