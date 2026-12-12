"""Bounded read-only relationship graph fixtures, no real systemd."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from sasd_admin import service_graph as graph

ROOT="example.service"
A="a.target"
B="b.service"
C="c.service"


def raw(unit, state="active", **changes):
    values={"Id":unit,"LoadState":"loaded","ActiveState":state,"NeedDaemonReload":"no",
            **dict.fromkeys(graph.RELATIONS,""),**changes}
    return "\n".join(k+"="+v for k,v in values.items())


def collect(rows):
    calls=[]
    def read(unit):
        calls.append(unit)
        return rows[unit]
    return graph.collect(ROOT,read),calls


class GraphTests(unittest.TestCase):
    def test_indirect_pull_in_and_order_only(self):
        r,calls=collect({ROOT:raw(ROOT,"failed",Requires=A,After=C),
                        A:raw(A,Wants=B),B:raw(B)})
        self.assertTrue(r["selected_graph_clear"])
        self.assertEqual(r["expanded_unit_count"],3)
        self.assertEqual(r["referenced_unit_count"],4)
        self.assertEqual(r["max_depth"],2)
        self.assertEqual(calls.count(B),2)
        self.assertNotIn(C,calls)
        self.assertFalse(r["transitive_dependencies_verified"])
        self.assertFalse(r["apply_enabled"])

    def test_indirect_inactive_and_conflict(self):
        r,_=collect({ROOT:raw(ROOT,"failed",Requires=A),
                     A:raw(A,Wants=B,Conflicts=C),B:raw(B,"inactive"),C:raw(C)})
        self.assertEqual(r["inactive_prerequisite_count"],1)
        self.assertEqual(r["noninactive_conflict_count"],1)
        self.assertFalse(r["selected_graph_clear"])

    def test_requisite_and_conflict_boundary_not_expanded(self):
        r,calls=collect({ROOT:raw(ROOT,"failed",Requisite=A,Conflicts=B),
                         A:raw(A,Wants=C),B:raw(B,"inactive",Wants=C)})
        self.assertTrue(r["selected_graph_clear"])
        self.assertEqual(r["expanded_unit_count"],1)
        self.assertEqual(r["observed_unit_count"],3)
        self.assertNotIn(C,calls)

    def test_cycles_and_direction_are_distinct(self):
        r,_=collect({ROOT:raw(ROOT,"failed",Requires=A),
                     A:raw(A,Wants=B),B:raw(B,Requires=A)})
        self.assertTrue(r["activation_cycle"])
        self.assertFalse(r["ordering_cycle"])
        r,_=collect({ROOT:raw(ROOT,"failed",Requires=A,After=A),
                     A:raw(A,After=ROOT)})
        self.assertFalse(r["activation_cycle"])
        self.assertTrue(r["ordering_cycle"])
        r,_=collect({ROOT:raw(ROOT,"failed",Requires=A,After=A),
                     A:raw(A,Before=ROOT)})
        self.assertFalse(r["ordering_cycle"])

    def test_reverse_hooks_and_contradictory_requirements(self):
        r,_=collect({ROOT:raw(ROOT,"failed",Requires=A,Conflicts=A),
                     A:raw(A,OnFailure=B)})
        self.assertEqual(r["contradictory_prerequisite_count"],1)
        self.assertEqual(r["side_effect_edge_count"],1)
        self.assertFalse(r["selected_graph_clear"])
        self.assertNotIn(B,str(r))

    def test_strict_evidence(self):
        for malformed in (raw(A),raw(ROOT,LoadState="not-found"),
                raw(ROOT,NeedDaemonReload="yes"),raw(ROOT,Requires="a.target a.target"),
                raw(ROOT,Requires="*.service"),raw(ROOT,Requires="--help.service"),
                raw(ROOT,Requires=r"escaped\x2d.service"),raw(ROOT)+"\nId="+ROOT,
                raw(ROOT).replace("Requires=\n",""),raw(ROOT)+"\nSecret=abc"):
            with self.subTest(malformed=malformed[-70:]),self.assertRaises(graph.GraphError):
                graph.decode(malformed,ROOT)
        self.assertEqual(graph.exact_unit("-.mount"),"-.mount")

    def test_limits_fail_without_truncated_result(self):
        rows={ROOT:raw(ROOT,"failed",Requires=A),A:raw(A,Requires=B),B:raw(B)}
        for name,limit,reason in (("MAX_NODES",2,"graph_node_limit"),
                                 ("MAX_EDGES",1,"graph_edge_limit"),
                                 ("MAX_DEPTH",1,"graph_depth_limit")):
            with patch.object(graph,name,limit),self.assertRaisesRegex(graph.GraphError,reason):
                collect(rows)

    def test_second_snapshot_changed(self):
        replies=iter([raw(ROOT,"failed",Requires=A),raw(A),raw(A,"inactive"),raw(ROOT,"failed",Requires=A)])
        with self.assertRaisesRegex(graph.GraphError,"graph_snapshot_changed"):
            graph.collect(ROOT,lambda _:next(replies))


if __name__ == "__main__":
    unittest.main()
