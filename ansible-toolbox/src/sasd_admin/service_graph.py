"""Bounded read-only systemd relationship graph; no transport or start authority.

Exact canonical unit names only. Unsupported escaping/templates fail closed.
Ordering edges are not activation edges. Results describe selected observed
relationships, not a systemd transaction simulation.
"""
from collections import deque
import re

MAX_NODES = 64
MAX_EDGES = 256
MAX_DEPTH = 12
MAX_RAW = 16384
UNIT = re.compile(r"[A-Za-z0-9_.:@-]{1,240}\.(?:service|target|socket|mount|automount|slice|swap|timer|path|device|scope)\Z")
PULL = ("Requires","Wants","BindsTo","Upholds")
PRECONDITION = ("Requisite",)
ORDER = ("After","Before")
CONFLICT = ("Conflicts","ConflictedBy")
SIDE_EFFECT = ("OnFailure","OnSuccess","Triggers","TriggeredBy","PartOf","ConsistsOf",
               "PropagatesStopTo","StopPropagatedFrom","PropagatesReloadTo",
               "ReloadPropagatedFrom","UpheldBy","BoundBy","RequiredBy","RequisiteOf")
RELATIONS = PULL+PRECONDITION+ORDER+CONFLICT+SIDE_EFFECT
PROPERTIES = ("Id","LoadState","ActiveState","NeedDaemonReload")+RELATIONS


class GraphError(ValueError):
    """Fixed reason code; no raw output or unit name in error."""


def need(condition, reason):
    if not condition:
        raise GraphError(reason)


def exact_unit(name):
    need(isinstance(name,str) and UNIT.fullmatch(name) is not None
         and (not name.startswith("-") or name=="-.mount")
         and "@." not in name,"unsupported_unit_name")
    return name


def decode(raw, expected):
    exact_unit(expected)
    need(isinstance(raw,str) and raw.isascii() and 0<len(raw)<=MAX_RAW,
         "invalid_graph_evidence")
    values={}
    for line in raw.splitlines():
        if not line:
            continue
        key,sep,value=line.partition("=")
        need(bool(sep) and key in PROPERTIES and key not in values
             and len(value)<=8192 and (not value or value.isprintable()),
             "invalid_graph_evidence")
        values[key]=value
    need(set(values)==set(PROPERTIES),"incomplete_graph_evidence")
    need(values["Id"]==expected,"unit_identity_mismatch")
    need(values["LoadState"]=="loaded" and values["NeedDaemonReload"]=="no",
         "unit_configuration_unavailable")
    need(values["ActiveState"] in {"active","inactive","failed","activating",
                                  "deactivating","reloading","maintenance"},
         "invalid_unit_state")
    for relation in RELATIONS:
        names=values[relation].split()
        need(len(names)<=MAX_NODES and len(names)==len(set(names)),
             "invalid_dependency_set")
        values[relation]=tuple(sorted(exact_unit(name) for name in names))
    return values


def cyclic(nodes, edges):
    """Kahn's algorithm; only supplied edge class, no recursion."""
    incoming={node:0 for node in nodes}
    outgoing={node:set() for node in nodes}
    for left,right in edges:
        if left in incoming and right in incoming and right not in outgoing[left]:
            outgoing[left].add(right)
            incoming[right]+=1
    ready=deque(sorted(node for node,count in incoming.items() if count==0))
    processed=0
    while ready:
        node=ready.popleft()
        processed+=1
        for other in sorted(outgoing[node]):
            incoming[other]-=1
            if incoming[other]==0:
                ready.append(other)
    return processed!=len(incoming)


def collect(root, read):
    """BFS of pull-in and prerequisite edges plus conflict-state observations.

    read is trusted internal evidence provider for one exact unit. Conflict
    and Requisite targets are observed, not expanded merely due to that
    relation. Ordering-only references are counted but not queried. Re-read
    every queried node to reject changed evidence. Limits never truncate
    into success.
    """
    exact_unit(root)
    pending=deque([(root,0)])
    scheduled={root}
    expanded={}
    snapshots={}
    referenced={root}
    edges=set()
    conflict_nodes=set()
    required_active=set()
    effects=set()

    def obtain(unit):
        if unit not in snapshots:
            snapshots[unit]=decode(read(unit),unit)
        return snapshots[unit]

    while pending:
        unit,depth=pending.popleft()
        need(depth<=MAX_DEPTH,"graph_depth_limit")
        data=obtain(unit)
        expanded[unit]=depth
        for relation in RELATIONS:
            for other in data[relation]:
                referenced.add(other)
                edges.add((unit,relation,other))
                need(len(referenced)<=MAX_NODES,"graph_node_limit")
                need(len(edges)<=MAX_EDGES,"graph_edge_limit")
                if relation in PULL:
                    required_active.add(other)
                    if other not in scheduled:
                        scheduled.add(other)
                        pending.append((other,depth+1))
                elif relation in PRECONDITION:
                    required_active.add(other)
                elif relation in CONFLICT:
                    conflict_nodes.add(other)
                elif relation in SIDE_EFFECT:
                    effects.add((unit,relation,other))
    for unit in sorted(required_active|conflict_nodes):
        obtain(unit)
    # Contradictory snapshots or unavailable second observation deny result.
    for unit,old in sorted(snapshots.items()):
        need(decode(read(unit),unit)==old,"graph_snapshot_changed")

    activation={(a,b) for a,r,b in edges if r in PULL}
    ordering={(a,b) if r=="Before" else (b,a) for a,r,b in edges if r in ORDER}
    activation_cycle=cyclic(expanded,activation)
    ordering_cycle=cyclic(expanded,ordering)
    # Root is expected failed before start, but a pull-in cycle involving
    # root must not be mistaken for an already active dependency.
    inactive=sum(snapshots[u]["ActiveState"]!="active" for u in required_active)
    conflicts=sum(snapshots[u]["ActiveState"]!="inactive" for u in conflict_nodes)
    contradictory=len(required_active&conflict_nodes)
    blockers=[]
    if inactive:
        blockers.append("inactive_prerequisite")
    if conflicts:
        blockers.append("conflict_not_inactive")
    if contradictory:
        blockers.append("conflicting_prerequisite")
    if ordering_cycle:
        blockers.append("ordering_cycle")
    if activation_cycle:
        blockers.append("activation_cycle_requires_review")
    if effects:
        blockers.append("side_effect_edges_require_review")
    return {"selected_graph_complete":True,"observed_unit_count":len(snapshots),
            "referenced_unit_count":len(referenced),"expanded_unit_count":len(expanded),
            "edge_count":len(edges),"max_depth":max(expanded.values()),
            "activation_cycle":activation_cycle,"ordering_cycle":ordering_cycle,
            "inactive_prerequisite_count":inactive,"noninactive_conflict_count":conflicts,
            "contradictory_prerequisite_count":contradictory,
            "side_effect_edge_count":len(effects),"blockers":blockers,
            "selected_graph_clear":not blockers,"snapshot_unchanged":True,
            "transitive_dependencies_verified":False,"transaction_simulated":False,
            "approval_granted":False,"apply_enabled":False}
