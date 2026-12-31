"""Unit tests for the pure-data FBD signal-flow graph builder."""

from __future__ import annotations

from open_co3.ir.fbd_flow import build_fbd_flow_graph


def _op(name: str, *, negated: bool = False, edge: str = "") -> dict:
    return {"kind": "operand", "name": name, "negated": negated, "edge": edge}


def _gate(op: str, *inputs: dict) -> dict:
    return {"kind": "gate", "op": op, "inputs": list(inputs), "negated": False}


def _assign(target: str, inp: dict) -> dict:
    return {"kind": "assign", "target": target, "op": "", "negated": False, "edge": "", "input": inp}


def _box(
    name: str,
    *,
    instance: str = "",
    inputs: list[tuple[str, dict]] | None = None,
    outputs: list[tuple[str, str]] | None = None,
    st_snippet: str = "",
) -> dict:
    return {
        "kind": "box", "name": name, "instance": instance, "call_type": name, "en": False, "eno": False,
        "inputs": [
            {"pin": pin, "node": node, "negated": False, "edge": ""} for pin, node in (inputs or [])
        ],
        "outputs": [
            {"pin": pin, "target": target, "negated": False} for pin, target in (outputs or [])
        ],
        "eno_targets": [], "st_snippet": st_snippet,
    }


def _net(idx: int, title: str, tree: list[dict]) -> dict:
    return {"index": idx, "title": title, "fbd_tree": tree}


def _pou(*nets: dict) -> dict:
    return {"name": "FlowPou", "nwl": {"network_details": list(nets)}}


def _flags(graph: dict) -> list[dict]:
    return [
        *[f for c in graph["wired_components"] for f in c["signal_flags"]],
        *[f for s in graph["standalone_networks"] for f in s["signal_flags"]],
    ]


def _badges(graph: dict) -> list[dict]:
    return [
        *[b for c in graph["wired_components"] for b in c["exec_badges"]],
        *[b for s in graph["standalone_networks"] for b in s["exec_badges"]],
    ]


def test_forward_chain_forms_one_wired_component() -> None:
    graph = build_fbd_flow_graph(_pou(
        _net(1, "One", [_assign("Mid1", _gate("&", _op("Start"), _op("Enable")))]),
        _net(2, "Two", [_assign("Mid2", _gate(">=1", _op("Mid1"), _op("Bypass")))]),
        _net(3, "Three", [_assign("Out", _gate("&", _op("Mid2"), _op("Run")))]),
    ))
    assert graph["pou_name"] == "FlowPou" and graph["max_wire_fanout"] == 4
    assert len(graph["wired_components"]) == 1 and graph["standalone_networks"] == []
    comp = graph["wired_components"][0]
    assert comp["net_indices"] == [1, 2, 3]
    assert [n["title"] for n in comp["networks"]] == ["One", "Two", "Three"]
    assert [(e["signal"], e["writer_net"], e["reader_net"]) for e in comp["edges"]] == [
        ("Mid1", 1, 2), ("Mid2", 2, 3),
    ]
    assert comp["external_inputs"] == ["Bypass", "Enable", "Run", "Start"]
    assert comp["external_outputs"] == ["Out"]
    assert comp["self_latches"] == [] and comp["signal_flags"] == []
    assert graph["stats"]["active_nets"] == 3
    assert graph["stats"]["physical_wires"] == 2
    assert graph["stats"]["wired_components"] == 1


def test_chained_alias_collapse_resolves_to_root() -> None:
    graph = build_fbd_flow_graph(_pou(
        _net(1, "Root", [_assign("A", _gate("&", _op("Start"), _op("Permit")))]),
        _net(2, "Alias1", [_assign("B", _op("A"))]),
        _net(3, "Alias2", [_assign("C", _op("B"))]),
        _net(4, "Use", [_assign("Out", _gate("&", _op("C"), _op("Enable")))]),
    ))
    assert graph["collapsed_aliases"] == [
        {"net_idx": 2, "source": "A", "target": "B"},
        {"net_idx": 3, "source": "B", "target": "C"},
    ]
    assert graph["stats"]["collapsed_aliases"] == 2 and graph["stats"]["active_nets"] == 2
    assert len(graph["wired_components"]) == 1
    comp = graph["wired_components"][0]
    assert comp["net_indices"] == [1, 4]
    assert len(comp["edges"]) == 1
    edge = comp["edges"][0]
    assert (edge["signal"], edge["writer_net"], edge["reader_net"]) == ("A", 1, 4)


def test_high_fanout_becomes_signal_flag() -> None:
    nets = [_net(1, "Producer", [_assign("Fan", _gate("&", _op("Start"), _op("Enable")))])]
    for i in range(5):
        nets.append(_net(2 + i, f"Reader{i}", [
            _assign(f"Out{i}", _gate("&", _op("Fan"), _op(f"Cond{i}")))
        ]))
    graph = build_fbd_flow_graph(_pou(*nets), max_wire_fanout=4)
    flags = _flags(graph)
    assert any(
        f["signal"] == "Fan" and f["reason"] == "high_fanout" and f["fanout"] == 5 for f in flags
    )
    assert graph["wired_components"] == [] and graph["stats"]["physical_wires"] == 0
    assert graph["stats"]["signal_flags"] == 1
    wider = build_fbd_flow_graph(_pou(*nets), max_wire_fanout=5)
    assert len(wider["wired_components"]) == 1
    assert len(wider["wired_components"][0]["edges"]) == 5


def test_multi_write_and_cross_feedback_signal_flags() -> None:
    multi = build_fbd_flow_graph(_pou(
        _net(1, "WriteA", [_assign("Shared", _gate("&", _op("A"), _op("B")))]),
        _net(2, "WriteB", [_assign("Shared", _gate("&", _op("C"), _op("D")))]),
        _net(3, "Read", [_assign("Out", _gate("&", _op("Shared"), _op("E")))]),
    ))
    multi_flags = [f for f in _flags(multi) if f["reason"] == "multi_write"]
    assert any(
        f["signal"] == "Shared" and f["writers"] == [1, 2] and f["writer_nets"] == [1, 2]
        for f in multi_flags
    )
    assert multi["stats"]["signal_flags"] == 1

    feedback = build_fbd_flow_graph(_pou(
        _net(1, "Early", [_assign("Out", _gate("&", _op("Later"), _op("A")))]),
        _net(2, "Late", [_assign("Later", _gate("&", _op("Start"), _op("B")))]),
    ))
    feedback_flags = [f for f in _flags(feedback) if f["reason"] == "cross_feedback"]
    assert any(f["signal"] == "Later" and f["writers"] == [2] and f["readers"] == [1] for f in feedback_flags)
    assert feedback["stats"]["physical_wires"] == 0


def test_boolean_self_latch_versus_state_update() -> None:
    graph = build_fbd_flow_graph(_pou(
        _net(1, "Latch", [_assign("Alarms", _gate(
            ">=1", _op("Switch"), _gate("&", _op("Alarms"), _op("Reset", negated=True)),
        ))]),
        _net(2, "Compare", [_assign("State", _box("EQ", inputs=[("IN1", _op("State")), ("IN2", _op("5"))]))]),
        _net(3, "Move", [_box(
            "MOVE", inputs=[("EN", _op("Enable")), ("IN", _op("Count"))], outputs=[("OUT", "Count")],
        )]),
    ))
    by_idx = {n["net_idx"]: n for n in graph["standalone_networks"]}
    assert by_idx[1]["self_latches"] == [{"net_idx": 1, "var": "Alarms"}]
    assert by_idx[2]["self_latches"] == []
    assert by_idx[3]["self_latches"] == []
    assert graph["stats"]["self_latches"] == 1


def test_fb_dot_member_output_wiring_only() -> None:
    graph = build_fbd_flow_graph(_pou(
        _net(1, "Timer", [_box(
            "TON", instance="TON_0", inputs=[("IN", _op("Start")), ("PT", _op("T#2S"))],
            outputs=[("Q", "xDone"), ("PT", "")],
        )]),
        _net(2, "UseQ", [_assign("Lamp", _gate("&", _op("TON_0.Q"), _op("Enable")))]),
        _net(3, "UsePT", [_assign("Bad", _gate("&", _op("TON_0.PT"), _op("Enable2")))]),
    ))
    edges = [e for c in graph["wired_components"] for e in c["edges"]]
    assert [(e["signal"], e["writer_net"], e["reader_net"]) for e in edges] == [("TON_0.Q", 1, 2)]
    assert all(e["signal"] != "TON_0.PT" for e in edges)
    comp = graph["wired_components"][0]
    assert comp["net_indices"] == [1, 2]
    assert "TON_0.PT" not in comp["external_outputs"]


def test_execute_blocks_separated_with_boundary_badges() -> None:
    graph = build_fbd_flow_graph(_pou(
        _net(1, "Ready", [_assign("Ready", _gate("&", _op("Start"), _op("Enable")))]),
        _net(2, "Lamp", [_assign("Lamp", _gate("&", _op("LogicCmd"), _op("Enable2")))]),
        _net(3, "Exec", [_box("EXECUTE", st_snippet="IF Ready THEN\n    LogicCmd := Start;\nEND_IF")]),
    ))
    assert graph["stats"]["active_nets"] == 2 and graph["stats"]["execute_blocks"] == 1
    assert len(graph["execute_blocks"]) == 1
    block = graph["execute_blocks"][0]
    assert block["net_idx"] == 3 and block["title"] == "Exec"
    assert block["reads"] == ["Ready", "Start"] and block["writes"] == ["LogicCmd"]
    assert sorted(s["net_idx"] for s in graph["standalone_networks"]) == [1, 2]
    by_idx = {n["net_idx"]: n for n in graph["standalone_networks"]}
    assert by_idx[1]["exec_badges"] == [
        {"signal": "Ready", "exec_in_nets": [], "exec_out_nets": [3]}
    ]
    assert by_idx[2]["exec_badges"] == [
        {"signal": "LogicCmd", "exec_in_nets": [3], "exec_out_nets": []}
    ]
    assert len(_badges(graph)) == 2


def test_feedback_and_self_latch_vars_not_external_inputs() -> None:
    graph = build_fbd_flow_graph(_pou(
        _net(1, "Source", [_assign("Mid", _gate("&", _op("Start"), _op("Enable")))]),
        _net(2, "LatchAndOut", [
            _assign("Latch", _gate(">=1", _op("Set"), _gate("&", _op("Latch"), _op("Reset", negated=True)))),
            _assign("Out", _gate("&", _op("Mid"), _op("Latch"))),
        ]),
    ))
    comp = graph["wired_components"][0]
    assert "Latch" not in comp["external_inputs"]
    assert comp["external_inputs"] == ["Enable", "Reset", "Set", "Start"]
    assert comp["external_outputs"] == ["Latch", "Out"]
    assert comp["self_latches"] == [{"net_idx": 2, "var": "Latch"}]


def test_collapsed_alias_replaces_source_external_output() -> None:
    graph = build_fbd_flow_graph(_pou(
        _net(1, "Source", [_assign("Mid", _gate("&", _op("Start"), _op("Enable")))]),
        _net(2, "Use", [_assign("Out", _gate("&", _op("Mid"), _op("Run")))]),
        _net(3, "Alias", [_assign("qOut", _op("Out"))]),
    ))
    assert graph["collapsed_aliases"] == [{"net_idx": 3, "source": "Out", "target": "qOut"}]
    comp = graph["wired_components"][0]
    assert comp["external_outputs"] == ["qOut"]
    assert "Out" not in comp["external_outputs"]


def test_bit_slice_read_links_to_producer() -> None:
    graph = build_fbd_flow_graph(_pou(
        _net(1, "Word", [_box(
            "MOVE", inputs=[("EN", _op("Enable")), ("IN", _op("Value"))], outputs=[("OUT", "Word")],
        )]),
        _net(2, "Bits", [
            _assign("Bit0", _gate("&", _op("Word.0"), _op("Start"))),
            _assign("Bit1", _gate("&", _op("Word.1"), _op("Run"))),
        ]),
    ))
    assert graph["standalone_networks"] == []
    comp = graph["wired_components"][0]
    assert comp["net_indices"] == [1, 2]
    assert [(e["signal"], e["writer_net"], e["reader_net"]) for e in comp["edges"]] == [("Word", 1, 2)]
    assert comp["external_inputs"] == ["Enable", "Run", "Start", "Value"]
    assert comp["external_outputs"] == ["Bit0", "Bit1"]


def test_literal_filtering_and_empty_network_skip() -> None:
    literals = [_op(n) for n in (
        "0", "10", "3.14", "T#2S", "TIME#5S", "INT#4", "TRUE", "FALSE", "'text'",
    )]
    graph = build_fbd_flow_graph(_pou(
        _net(1, "Empty", []),
        _net(2, "Source", [_assign("Mid", _gate("&", _op("Start"), *literals))]),
        _net(3, "Sink", [_assign("Out", _gate("&", _op("Mid"), *literals))]),
    ))
    assert graph["stats"]["active_nets"] == 2
    assert graph["standalone_networks"] == []
    assert len(graph["wired_components"]) == 1
    comp = graph["wired_components"][0]
    assert comp["net_indices"] == [2, 3]
    assert comp["external_inputs"] == ["Start"]
    assert comp["external_outputs"] == ["Out"]
    sigs = {e["signal"] for e in comp["edges"]}
    assert sigs == {"Mid"}
    for literal in ("0", "10", "3.14", "T#2S", "TIME#5S", "INT#4", "TRUE", "FALSE", "'text'"):
        assert literal not in comp["external_inputs"]
        assert literal not in sigs
