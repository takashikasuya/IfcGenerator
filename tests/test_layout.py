"""Tests for the layout solver and post-processing."""

import pytest

from topo2ifc.config import SolverConfig
from topo2ifc.layout.postprocess import check_overlaps, snap_to_grid, to_shapely_polygons
from topo2ifc.layout.solver_heuristic import HeuristicSolver, _rects_touch
from topo2ifc.topology.graph import TopologyGraph
from topo2ifc.topology.model import (
    AdjacencyEdge,
    ConnectionEdge,
    LayoutRect,
    SpaceSpec,
)


def _make_topo() -> TopologyGraph:
    """Small 4-space topology (3 rooms + corridor)."""
    spaces = [
        SpaceSpec("corridor", name="Corridor", category="corridor", area_target=15.0, area_min=10.0),
        SpaceSpec("room_a", name="Room A", category="meeting", area_target=20.0, area_min=15.0),
        SpaceSpec("room_b", name="Room B", category="office", area_target=25.0, area_min=18.0),
        SpaceSpec("room_c", name="Room C", category="toilet", area_target=8.0, area_min=5.0),
    ]
    adjacencies = [
        AdjacencyEdge("room_a", "corridor"),
        AdjacencyEdge("room_b", "corridor"),
        AdjacencyEdge("room_c", "corridor"),
    ]
    connections = [
        ConnectionEdge("room_a", "corridor"),
        ConnectionEdge("room_b", "corridor"),
    ]
    return TopologyGraph.from_parts(spaces, adjacencies, connections)


class TestHeuristicSolver:
    def test_returns_rect_per_space(self):
        topo = _make_topo()
        solver = HeuristicSolver(SolverConfig(seed=42))
        rects = solver.solve(topo)
        assert len(rects) == len(topo.spaces)

    def test_all_spaces_present(self):
        topo = _make_topo()
        solver = HeuristicSolver(SolverConfig(seed=42))
        rects = solver.solve(topo)
        ids = {r.space_id for r in rects}
        assert ids == {s.space_id for s in topo.spaces}

    def test_no_overlaps(self):
        topo = _make_topo()
        solver = HeuristicSolver(SolverConfig(seed=42))
        rects = solver.solve(topo)
        rects = snap_to_grid(rects)
        overlaps = check_overlaps(rects)
        assert overlaps == [], f"Unexpected overlaps: {overlaps}"

    def test_areas_positive(self):
        topo = _make_topo()
        solver = HeuristicSolver(SolverConfig(seed=42))
        rects = solver.solve(topo)
        for r in rects:
            assert r.area > 0

    def test_empty_topology(self):
        topo = TopologyGraph()
        solver = HeuristicSolver()
        rects = solver.solve(topo)
        assert rects == []

    def test_single_space(self):
        topo = TopologyGraph()
        topo.add_space(SpaceSpec("s1", area_target=20.0))
        solver = HeuristicSolver(SolverConfig(seed=0))
        rects = solver.solve(topo)
        assert len(rects) == 1
        assert rects[0].area > 0

    def test_disconnected_spaces_all_placed(self):
        topo = TopologyGraph()
        topo.add_space(SpaceSpec("s1", area_target=20.0))
        topo.add_space(SpaceSpec("s2", area_target=18.0))
        topo.add_space(SpaceSpec("s3", area_target=16.0))
        solver = HeuristicSolver(SolverConfig(seed=0))
        rects = solver.solve(topo)
        assert len(rects) == 3
        assert {r.space_id for r in rects} == {"s1", "s2", "s3"}

    def test_disconnected_layout_is_reasonably_compact(self):
        topo = TopologyGraph()
        for i in range(7):
            topo.add_space(SpaceSpec(f"s{i+1}", area_target=20.0))
        solver = HeuristicSolver(SolverConfig(seed=0))
        rects = solver.solve(topo)
        min_x = min(r.x for r in rects)
        min_y = min(r.y for r in rects)
        max_x = max(r.x2 for r in rects)
        max_y = max(r.y2 for r in rects)
        total_w = max_x - min_x
        total_h = max_y - min_y
        aspect = max(total_w, total_h) / max(1e-9, min(total_w, total_h))
        assert aspect <= 2.2

    def test_sparse_three_rooms_are_not_extremely_elongated(self):
        topo = TopologyGraph()
        topo.add_space(SpaceSpec("r1", area_target=20.0))
        topo.add_space(SpaceSpec("r2", area_target=20.0))
        topo.add_space(SpaceSpec("r3", area_target=20.0))

        rects = HeuristicSolver(SolverConfig(seed=7)).solve(topo)
        min_x = min(r.x for r in rects)
        min_y = min(r.y for r in rects)
        max_x = max(r.x2 for r in rects)
        max_y = max(r.y2 for r in rects)
        w = max_x - min_x
        h = max_y - min_y
        aspect = max(w, h) / max(1e-9, min(w, h))
        assert aspect <= 2.0

    def test_sparse_core_layout_avoids_large_empty_bottom_band(self):
        topo = TopologyGraph.from_parts(
            spaces=[
                SpaceSpec("stair_l1", name="Auto Stair L1", category="core", area_target=9.0),
                SpaceSpec("r1", area_target=20.0),
                SpaceSpec("r2", area_target=20.0),
                SpaceSpec("r3", area_target=20.0),
            ],
            adjacencies=[],
            connections=[],
        )
        rects = HeuristicSolver(SolverConfig(seed=42)).solve(topo)

        total_area = sum(r.area for r in rects)
        min_x = min(r.x for r in rects)
        min_y = min(r.y for r in rects)
        max_x = max(r.x2 for r in rects)
        max_y = max(r.y2 for r in rects)
        bbox_area = (max_x - min_x) * (max_y - min_y)
        fill_ratio = total_area / max(1e-9, bbox_area)

        assert fill_ratio >= 0.85

    def test_sparse_two_rooms_plus_stair_has_reasonable_fill_ratio(self):
        topo = TopologyGraph.from_parts(
            spaces=[
                SpaceSpec("stair_l2", name="Auto Stair L2", category="core", area_target=9.0),
                SpaceSpec("r201", area_target=20.0),
                SpaceSpec("r202", area_target=20.0),
            ],
            adjacencies=[],
            connections=[],
        )
        rects = HeuristicSolver(SolverConfig(seed=42)).solve(topo)

        total_area = sum(r.area for r in rects)
        min_x = min(r.x for r in rects)
        min_y = min(r.y for r in rects)
        max_x = max(r.x2 for r in rects)
        max_y = max(r.y2 for r in rects)
        bbox_area = (max_x - min_x) * (max_y - min_y)
        fill_ratio = total_area / max(1e-9, bbox_area)

        assert fill_ratio >= 0.90

    def test_preplaces_vertical_cores_before_other_spaces(self):
        topo = TopologyGraph()
        topo.add_space(SpaceSpec("stair_f1", name="Main Stair", category="core", area_target=9.0))
        topo.add_space(SpaceSpec("elevator_f1", name="Main Elevator", category="core", area_target=6.0))
        topo.add_space(SpaceSpec("room_a", category="office", area_target=20.0))
        topo.add_space(SpaceSpec("room_b", category="meeting", area_target=16.0))

        solver = HeuristicSolver(SolverConfig(seed=42, grid_unit=0.5))
        rects = solver.solve(topo)
        rect_map = {r.space_id: r for r in rects}

        core_band_height = max(rect_map["stair_f1"].height, rect_map["elevator_f1"].height)
        assert rect_map["stair_f1"].y == pytest.approx(0.0)
        assert rect_map["elevator_f1"].y == pytest.approx(0.0)
        assert rect_map["room_a"].y >= 0.0
        assert rect_map["room_b"].y >= 0.0
        assert check_overlaps(rects) == []

    def test_vertical_cores_remain_at_y_zero_with_adjacencies(self):
        # Create a topology where cores have adjacency/connection edges to other spaces,
        # so that hill-climb has desired pairs and may consider swaps. We still expect
        # the vertical cores to remain anchored at y = 0.
        spaces = [
            SpaceSpec("stair_f1", name="Main Stair", category="core", area_target=9.0),
            SpaceSpec("elevator_f1", name="Main Elevator", category="core", area_target=6.0),
            SpaceSpec("room_a", category="office", area_target=20.0),
            SpaceSpec("room_b", category="meeting", area_target=16.0),
        ]
        adjacencies = [
            AdjacencyEdge("room_a", "stair_f1"),
            AdjacencyEdge("room_b", "stair_f1"),
            AdjacencyEdge("room_a", "elevator_f1"),
        ]
        connections = [
            ConnectionEdge("room_a", "stair_f1"),
            ConnectionEdge("room_b", "elevator_f1"),
        ]
        topo = TopologyGraph.from_parts(spaces, adjacencies, connections)

        solver = HeuristicSolver(SolverConfig(seed=42, grid_unit=0.5))
        rects = solver.solve(topo)
        rect_map = {r.space_id: r for r in rects}

        core_band_height = max(rect_map["stair_f1"].height, rect_map["elevator_f1"].height)
        # Cores should remain at the ground band even after hill-climb optimization.
        assert rect_map["stair_f1"].y == pytest.approx(0.0)
        assert rect_map["elevator_f1"].y == pytest.approx(0.0)
        # Non-core spaces should not be placed below the core band.
        assert rect_map["room_a"].y >= core_band_height - 1e-9
        assert rect_map["room_b"].y >= core_band_height - 1e-9

    def test_stair_scoring_prefers_corridor_over_dead_end(self):
        topo = TopologyGraph.from_parts(
            [
                SpaceSpec("stair", name="Main Stair", category="core", area_target=9.0),
                SpaceSpec("corridor", name="Corridor", category="corridor", area_target=12.0),
                SpaceSpec("room_dead", name="Dead Room", category="office", area_target=9.0),
            ],
            [AdjacencyEdge("stair", "corridor"), AdjacencyEdge("stair", "room_dead")],
            [],
        )
        solver = HeuristicSolver(SolverConfig(seed=0))

        closer_to_corridor = {
            "stair": LayoutRect("stair", 0, 0, 3, 3),
            "corridor": LayoutRect("corridor", 3, 0, 4, 3),
            "room_dead": LayoutRect("room_dead", 12, 0, 3, 3),
        }
        closer_to_dead_end = {
            "stair": LayoutRect("stair", 10, 0, 3, 3),
            "corridor": LayoutRect("corridor", 0, 0, 4, 3),
            "room_dead": LayoutRect("room_dead", 13, 0, 3, 3),
        }

        assert solver._circulation_score(topo, closer_to_corridor) > solver._circulation_score(
            topo, closer_to_dead_end
        )

    def test_elevator_scoring_prefers_central_location(self):
        topo = TopologyGraph.from_parts(
            [
                SpaceSpec("elevator", name="Main Elevator", category="core", area_target=6.0),
                SpaceSpec("room_a", category="office", area_target=25.0),
                SpaceSpec("room_b", category="office", area_target=16.0),
            ],
            [],
            [],
        )
        solver = HeuristicSolver(SolverConfig(seed=0))

        central = {
            "elevator": LayoutRect("elevator", 4, 0, 2, 2),
            "room_a": LayoutRect("room_a", 0, 0, 4, 4),
            "room_b": LayoutRect("room_b", 6, 0, 4, 4),
        }
        edge = {
            "elevator": LayoutRect("elevator", 0, 0, 2, 2),
            "room_a": LayoutRect("room_a", 3, 0, 4, 4),
            "room_b": LayoutRect("room_b", 9, 0, 4, 4),
        }

        assert solver._circulation_score(topo, central) > solver._circulation_score(topo, edge)

    def test_split_core_preplacement_distributes_core_groups(self):
        topo = TopologyGraph()
        topo.add_space(SpaceSpec("stair_west_f1", name="West Stair", category="core", area_target=9.0))
        topo.add_space(SpaceSpec("elevator_west_f1", name="West Elevator", category="core", area_target=6.0))
        topo.add_space(SpaceSpec("stair_east_f1", name="East Stair", category="core", area_target=9.0))
        topo.add_space(SpaceSpec("elevator_east_f1", name="East Elevator", category="core", area_target=6.0))
        topo.add_space(SpaceSpec("room_a", category="office", area_target=25.0))
        topo.add_space(SpaceSpec("room_b", category="office", area_target=25.0))

        solver = HeuristicSolver(SolverConfig(seed=42, grid_unit=0.5))
        _, preplaced = solver._preplace_vertical_cores(
            topo,
            [s.space_id for s in topo.spaces],
        )
        rect_map = {r.space_id: r for r in preplaced}

        west_center = (rect_map["stair_west_f1"].cx + rect_map["elevator_west_f1"].cx) / 2.0
        east_center = (rect_map["stair_east_f1"].cx + rect_map["elevator_east_f1"].cx) / 2.0
        total_width = max(r.x2 for r in preplaced) - min(r.x for r in preplaced)

        assert east_center > west_center
        assert (east_center - west_center) >= 0.45 * total_width

    def test_single_storey_layout_stable_with_multi_storey_mode_flag(self):
        topo = _make_topo()
        base = HeuristicSolver(SolverConfig(seed=42, multi_storey_mode=False)).solve(topo)
        flagged = HeuristicSolver(SolverConfig(seed=42, multi_storey_mode=True)).solve(topo)

        base_map = {r.space_id: (r.x, r.y, r.width, r.height) for r in base}
        flagged_map = {r.space_id: (r.x, r.y, r.width, r.height) for r in flagged}
        assert base_map == flagged_map

    def test_multi_storey_mode_stacks_storeys_in_shared_xy(self):
        topo = TopologyGraph.from_parts(
            spaces=[
                SpaceSpec("room_l1_a", name="Room A", area_target=20.0, storey_id="L1", storey_elevation=0.0),
                SpaceSpec("room_l1_b", name="Room B", area_target=16.0, storey_id="L1", storey_elevation=0.0),
                SpaceSpec("stair_l1", name="Auto Stair L1", category="core", area_target=9.0, storey_id="L1", storey_elevation=0.0),
                SpaceSpec("room_l2_a", name="Room A", area_target=20.0, storey_id="L2", storey_elevation=3.0),
                SpaceSpec("room_l2_b", name="Room B", area_target=16.0, storey_id="L2", storey_elevation=3.0),
                SpaceSpec("stair_l2", name="Auto Stair L2", category="core", area_target=9.0, storey_id="L2", storey_elevation=3.0),
            ],
            adjacencies=[],
            connections=[],
        )

        rects = HeuristicSolver(SolverConfig(seed=42, multi_storey_mode=True)).solve(topo)
        rect_map = {r.space_id: r for r in rects}

        l1 = [rect_map["room_l1_a"], rect_map["room_l1_b"], rect_map["stair_l1"]]
        l2 = [rect_map["room_l2_a"], rect_map["room_l2_b"], rect_map["stair_l2"]]

        assert min(r.x for r in l1) == pytest.approx(0.0)
        assert min(r.y for r in l1) == pytest.approx(0.0)
        assert min(r.x for r in l2) == pytest.approx(0.0)
        assert min(r.y for r in l2) == pytest.approx(0.0)
        assert rect_map["stair_l1"].x == pytest.approx(rect_map["stair_l2"].x)


class TestOrtoolsSolver:
    def test_solver_config_exposes_multi_storey_mode_flag(self):
        cfg = SolverConfig()
        assert cfg.multi_storey_mode is False
        assert cfg.single_storey_mode is False

    def test_returns_rects_without_overlap(self):
        pytest.importorskip("ortools")
        from topo2ifc.layout.solver_ortools import OrtoolsSolver

        topo = _make_topo()
        rects = OrtoolsSolver(SolverConfig(seed=42, solver_time_limit_sec=5)).solve(topo)
        assert len(rects) == len(topo.spaces)
        assert check_overlaps(rects) == []

    def test_identifies_same_type_core_pairs_for_conflict_penalty(self):
        pytest.importorskip("ortools")
        from topo2ifc.layout.solver_ortools import OrtoolsSolver

        topo = TopologyGraph()
        topo.add_space(SpaceSpec("stair_a", name="Stair A", category="core", area_target=9.0))
        topo.add_space(SpaceSpec("stair_b", name="Stair B", category="core", area_target=9.0))
        topo.add_space(SpaceSpec("elevator_a", name="Elevator A", category="core", area_target=6.0))
        topo.add_space(SpaceSpec("elevator_b", name="Elevator B", category="core", area_target=6.0))
        topo.add_space(SpaceSpec("office", category="office", area_target=20.0))

        solver = OrtoolsSolver(SolverConfig(seed=0, solver_time_limit_sec=3))
        pairs = solver._core_conflict_pairs(topo.spaces)

        # Map space_ids to their indices so assertions do not depend on insertion order.
        id_to_index = {space.space_id: i for i, space in enumerate(topo.spaces)}

        # Verify that both stair-stair and elevator-elevator core pairs are identified.
        assert (id_to_index["stair_a"], id_to_index["stair_b"]) in pairs or (
            id_to_index["stair_b"],
            id_to_index["stair_a"],
        ) in pairs
        assert (id_to_index["elevator_a"], id_to_index["elevator_b"]) in pairs or (
            id_to_index["elevator_b"],
            id_to_index["elevator_a"],
        ) in pairs

        # All conflict pairs must be between spaces of the same core subtype (e.g. both "stair_*" or both "elevator_*").
        def _core_type(space_id: str) -> str:
            return space_id.split("_", 1)[0]

        assert all(
            _core_type(topo.spaces[a].space_id) == _core_type(topo.spaces[b].space_id)
            for a, b in pairs
        )

    def test_multi_storey_core_stack_pairs_group_same_core_across_levels(self):
        pytest.importorskip("ortools")
        from topo2ifc.layout.solver_ortools import OrtoolsSolver

        topo = TopologyGraph()
        topo.add_space(SpaceSpec("stair_core_f1", name="Stair Core", category="core", area_target=9.0, storey_id="L1"))
        topo.add_space(SpaceSpec("stair_core_f2", name="Stair Core", category="core", area_target=9.0, storey_id="L2"))
        topo.add_space(SpaceSpec("elevator_main_f1", name="Main Elevator", category="core", area_target=6.0, storey_id="L1"))
        topo.add_space(SpaceSpec("elevator_main_f2", name="Main Elevator", category="core", area_target=6.0, storey_id="L2"))
        topo.add_space(SpaceSpec("office_f1", category="office", area_target=25.0, storey_id="L1"))

        solver = OrtoolsSolver(SolverConfig(seed=0, solver_time_limit_sec=3, multi_storey_mode=True))
        pairs = solver._core_stack_pairs(topo.spaces)
        id_to_index = {space.space_id: i for i, space in enumerate(topo.spaces)}

        assert (id_to_index["stair_core_f1"], id_to_index["stair_core_f2"]) in pairs
        assert (id_to_index["elevator_main_f1"], id_to_index["elevator_main_f2"]) in pairs
        assert all("office" not in topo.spaces[a].space_id and "office" not in topo.spaces[b].space_id for a, b in pairs)

class TestRectTouch:
    def test_horizontal_touch(self):
        a = LayoutRect("a", 0, 0, 5, 4)
        b = LayoutRect("b", 5, 0, 5, 4)
        assert _rects_touch(a, b)

    def test_vertical_touch(self):
        a = LayoutRect("a", 0, 0, 5, 4)
        b = LayoutRect("b", 0, 4, 5, 4)
        assert _rects_touch(a, b)

    def test_no_touch(self):
        a = LayoutRect("a", 0, 0, 2, 2)
        b = LayoutRect("b", 5, 5, 2, 2)
        assert not _rects_touch(a, b)

    def test_overlap_not_touch(self):
        a = LayoutRect("a", 0, 0, 5, 5)
        b = LayoutRect("b", 2, 2, 5, 5)
        # overlapping: x_gap < 0, y_gap < 0 — not "touching"
        assert not _rects_touch(a, b)


class TestSnapToGrid:
    def test_snaps_coordinates(self):
        rects = [LayoutRect("a", 0.123, 0.456, 4.789, 3.111)]
        snapped = snap_to_grid(rects, grid=0.5)
        r = snapped[0]
        assert r.x % 0.5 == pytest.approx(0.0, abs=1e-9)
        assert r.y % 0.5 == pytest.approx(0.0, abs=1e-9)

    def test_zero_size_becomes_grid(self):
        rects = [LayoutRect("a", 0.0, 0.0, 0.0, 0.0)]
        snapped = snap_to_grid(rects, grid=0.5)
        assert snapped[0].width >= 0.5
        assert snapped[0].height >= 0.5


class TestToShapelyPolygons:
    def test_returns_polygons(self):
        rects = [LayoutRect("a", 0, 0, 5, 4), LayoutRect("b", 5, 0, 3, 4)]
        polys = to_shapely_polygons(rects)
        assert set(polys.keys()) == {"a", "b"}
        assert polys["a"].area == pytest.approx(20.0)
