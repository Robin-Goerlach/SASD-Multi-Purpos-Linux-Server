"""Internal fixed lab graph adapter, no public or privileged apply entry."""
import math
import os
import time
from . import apt_target as trust, service_graph as graph, service_native_review as native

TIMEOUT = 90


def review(*, clock=time.monotonic):
    """Read only graph reachable from the reviewed lab root.

    Exact name validation precedes every fixed systemctl show. Names are
    obtained from manager evidence, never CLI arguments. This can load
    unit metadata in the manager but does not queue a service start.
    """
    trust.require(os.getuid()==0 and os.geteuid()==0,"root_required")
    deadline=clock()+TIMEOUT

    def query(argv):
        left=math.floor(deadline-clock())
        trust.require(left>=1,"graph_review_deadline")
        raw=native.read(argv,min(8,left))
        trust.require(clock()<deadline,"graph_review_deadline")
        return raw

    def read_unit(unit):
        graph.exact_unit(unit)
        return query([native.SYSTEMCTL,"--no-pager","--all","show",
                      "--property="+",".join(graph.PROPERTIES),"--",unit])

    native.check_jobs(query(native.jobs_argv()))
    try:
        result=graph.collect(native.UNIT,read_unit)
    except graph.GraphError as exc:
        raise trust.Blocked(str(exc)) from exc
    native.check_jobs(query(native.jobs_argv()))
    trust.require(clock()<deadline,"graph_review_deadline")
    result["job_queue_empty_at_checks"]=True
    return result
