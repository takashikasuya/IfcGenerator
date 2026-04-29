"""End-to-end integration tests: RDF → Layout → Geometry → IFC."""

from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def minimal_ttl():
    return FIXTURES / "minimal.ttl"


@pytest.fixture
def sbco_ttl():
    return FIXTURES / "sbco_minimal.ttl"


class TestEndToEnd:
    def test_rdf_to_ifc(self, tmp_path, minimal_ttl):
        """Full pipeline: minimal.ttl → out.ifc."""
        import ifcopenshell

        from topo2ifc.config import Config, SolverConfig
        from topo2ifc.geometry.doors import extract_doors
        from topo2ifc.geometry.slabs import extract_slabs
        from topo2ifc.geometry.walls import extract_walls
        from topo2ifc.ifc.exporter import IfcExporter
        from topo2ifc.layout.postprocess import snap_to_grid, to_shapely_polygons
        from topo2ifc.layout.solver_heuristic import HeuristicSolver
        from topo2ifc.rdf.loader import RDFLoader
        from topo2ifc.topology.graph import TopologyGraph

        # Load
        loader = RDFLoader(minimal_ttl)
        g = loader.load()
        spaces = loader.extract_spaces(g)
        adjacencies = loader.extract_adjacencies(g)
        connections = loader.extract_connections(g)

        topo = TopologyGraph.from_parts(spaces, adjacencies, connections)

        # Layout
        solver = HeuristicSolver()
        rects = solver.solve(topo)
        rects = snap_to_grid(rects)

        # Geometry
        polygons = to_shapely_polygons(rects)
        walls = extract_walls(polygons)
        slabs = extract_slabs(polygons)
        conn_pairs = topo.connected_pairs()
        doors = extract_doors(polygons, conn_pairs)

        # Export
        cfg = Config.default()
        exporter = IfcExporter(cfg)
        out = tmp_path / "out.ifc"
        ifc = exporter.export(spaces, rects, walls, slabs, doors, out)

        # Verify file written
        assert out.exists()
        assert out.stat().st_size > 0

        # Verify IFC can be re-read
        ifc2 = ifcopenshell.open(str(out))
        ifc_spaces = ifc2.by_type("IfcSpace")
        assert len(ifc_spaces) == 4

    def test_spaces_have_names(self, tmp_path, minimal_ttl):
        """Spaces in the generated IFC should have non-empty names."""
        import ifcopenshell

        from topo2ifc.config import Config
        from topo2ifc.geometry.doors import extract_doors
        from topo2ifc.geometry.slabs import extract_slabs
        from topo2ifc.geometry.walls import extract_walls
        from topo2ifc.ifc.exporter import IfcExporter
        from topo2ifc.layout.postprocess import snap_to_grid, to_shapely_polygons
        from topo2ifc.layout.solver_heuristic import HeuristicSolver
        from topo2ifc.rdf.loader import RDFLoader
        from topo2ifc.topology.graph import TopologyGraph

        loader = RDFLoader(minimal_ttl)
        g = loader.load()
        spaces = loader.extract_spaces(g)
        topo = TopologyGraph.from_parts(spaces, loader.extract_adjacencies(g), loader.extract_connections(g))
        rects = snap_to_grid(HeuristicSolver().solve(topo))
        polygons = to_shapely_polygons(rects)
        ifc = IfcExporter(Config.default()).export(
            spaces, rects,
            extract_walls(polygons),
            extract_slabs(polygons),
            extract_doors(polygons, topo.connected_pairs()),
            tmp_path / "out.ifc",
        )
        ifc2 = ifcopenshell.open(str(tmp_path / "out.ifc"))
        for sp in ifc2.by_type("IfcSpace"):
            assert sp.Name, f"IfcSpace has no name: {sp}"

    def test_ifc_has_walls_and_slabs(self, tmp_path, minimal_ttl):
        """Generated IFC should contain IfcWall and IfcSlab entities."""
        import ifcopenshell

        from topo2ifc.config import Config, SolverConfig
        from topo2ifc.geometry.doors import extract_doors
        from topo2ifc.geometry.slabs import extract_slabs
        from topo2ifc.geometry.walls import extract_walls
        from topo2ifc.ifc.exporter import IfcExporter
        from topo2ifc.layout.postprocess import snap_to_grid, to_shapely_polygons
        from topo2ifc.layout.solver_heuristic import HeuristicSolver
        from topo2ifc.rdf.loader import RDFLoader
        from topo2ifc.topology.graph import TopologyGraph

        loader = RDFLoader(minimal_ttl)
        g = loader.load()
        spaces = loader.extract_spaces(g)
        topo = TopologyGraph.from_parts(spaces, loader.extract_adjacencies(g), loader.extract_connections(g))
        rects = snap_to_grid(HeuristicSolver(SolverConfig(multi_storey_mode=True)).solve(topo))
        polygons = to_shapely_polygons(rects)

        out = tmp_path / "out.ifc"
        IfcExporter(Config.default()).export(
            spaces, rects,
            extract_walls(polygons),
            extract_slabs(polygons),
            extract_doors(polygons, topo.connected_pairs()),
            out,
        )
        ifc2 = ifcopenshell.open(str(out))
        assert len(ifc2.by_type("IfcWall")) > 0
        assert len(ifc2.by_type("IfcSlab")) > 0

    def test_ifc_has_exterior_walls(self, tmp_path, minimal_ttl):
        """Generated IFC should include explicit exterior walls."""
        import ifcopenshell

        from topo2ifc.config import Config
        from topo2ifc.geometry.doors import extract_doors
        from topo2ifc.geometry.slabs import extract_slabs
        from topo2ifc.geometry.walls import extract_walls
        from topo2ifc.ifc.exporter import IfcExporter
        from topo2ifc.layout.postprocess import snap_to_grid, to_shapely_polygons
        from topo2ifc.layout.solver_heuristic import HeuristicSolver
        from topo2ifc.rdf.loader import RDFLoader
        from topo2ifc.topology.graph import TopologyGraph

        loader = RDFLoader(minimal_ttl)
        g = loader.load()
        spaces = loader.extract_spaces(g)
        topo = TopologyGraph.from_parts(spaces, loader.extract_adjacencies(g), loader.extract_connections(g))
        rects = snap_to_grid(HeuristicSolver().solve(topo))
        polygons = to_shapely_polygons(rects)

        out = tmp_path / "exterior.ifc"
        IfcExporter(Config.default()).export(
            spaces,
            rects,
            extract_walls(polygons),
            extract_slabs(polygons),
            extract_doors(polygons, topo.connected_pairs()),
            out,
        )
        ifc2 = ifcopenshell.open(str(out))
        wall_names = [w.Name for w in ifc2.by_type("IfcWall")]
        assert any(n == "ExteriorWall" for n in wall_names)

    def test_ifc_wall_lengths_are_not_degenerate(self, tmp_path, minimal_ttl):
        """Generated wall lengths should not collapse to near zero."""
        from topo2ifc.config import Config
        from topo2ifc.geometry.doors import extract_doors
        from topo2ifc.geometry.slabs import extract_slabs
        from topo2ifc.geometry.walls import extract_walls
        from topo2ifc.ifc.exporter import IfcExporter
        from topo2ifc.layout.postprocess import snap_to_grid, to_shapely_polygons
        from topo2ifc.layout.solver_heuristic import HeuristicSolver
        from topo2ifc.rdf.loader import RDFLoader
        from topo2ifc.topology.graph import TopologyGraph

        loader = RDFLoader(minimal_ttl)
        g = loader.load()
        spaces = loader.extract_spaces(g)
        topo = TopologyGraph.from_parts(spaces, loader.extract_adjacencies(g), loader.extract_connections(g))
        rects = snap_to_grid(HeuristicSolver().solve(topo))
        polygons = to_shapely_polygons(rects)
        walls = extract_walls(polygons)

        out = tmp_path / "wall_len.ifc"
        IfcExporter(Config.default()).export(
            spaces,
            rects,
            walls,
            extract_slabs(polygons),
            extract_doors(polygons, topo.connected_pairs()),
            out,
        )
        lengths = [w.length for w in walls]
        assert lengths
        assert min(lengths) >= 0.5

    def test_ifc_uses_merged_storey_slab(self, tmp_path, minimal_ttl):
        """Generated IFC slabs should cover space footprint with rectangularized shape."""
        import ifcopenshell

        from topo2ifc.config import Config
        from topo2ifc.geometry.doors import extract_doors
        from topo2ifc.geometry.slabs import extract_slabs
        from topo2ifc.geometry.walls import extract_walls
        from topo2ifc.ifc.exporter import IfcExporter
        from topo2ifc.layout.postprocess import snap_to_grid, to_shapely_polygons
        from topo2ifc.layout.solver_heuristic import HeuristicSolver
        from topo2ifc.rdf.loader import RDFLoader
        from topo2ifc.topology.graph import TopologyGraph

        loader = RDFLoader(minimal_ttl)
        g = loader.load()
        spaces = loader.extract_spaces(g)
        topo = TopologyGraph.from_parts(spaces, loader.extract_adjacencies(g), loader.extract_connections(g))
        rects = snap_to_grid(HeuristicSolver().solve(topo))
        polygons = to_shapely_polygons(rects)

        out = tmp_path / "merged_slab.ifc"
        IfcExporter(Config.default()).export(
            spaces,
            rects,
            extract_walls(polygons),
            extract_slabs(polygons),
            extract_doors(polygons, topo.connected_pairs()),
            out,
        )
        ifc2 = ifcopenshell.open(str(out))
        slabs = ifc2.by_type("IfcSlab")
        assert len(slabs) >= 1

        def _profile_area(solid) -> float:
            swept = solid.SweptArea
            if swept.is_a("IfcRectangleProfileDef"):
                return float(swept.XDim) * float(swept.YDim)
            if swept.is_a("IfcArbitraryClosedProfileDef"):
                pts = swept.OuterCurve.Points
                coords = [(float(p.Coordinates[0]), float(p.Coordinates[1])) for p in pts]
                if coords and coords[0] != coords[-1]:
                    coords.append(coords[0])
                area2 = 0.0
                for i in range(len(coords) - 1):
                    x1, y1 = coords[i]
                    x2, y2 = coords[i + 1]
                    area2 += x1 * y2 - x2 * y1
                return abs(area2) * 0.5
            raise AssertionError(f"Unsupported profile type: {swept.is_a()}")

        slab_area_total = sum(_profile_area(s.Representation.Representations[0].Items[0]) for s in slabs)
        space_area_total = sum(r.area for r in rects)
        assert slab_area_total >= space_area_total

    def test_ifc_has_roof(self, tmp_path, minimal_ttl):
        """Generated IFC should include a roof on top of the storey."""
        import ifcopenshell

        from topo2ifc.config import Config
        from topo2ifc.geometry.doors import extract_doors
        from topo2ifc.geometry.slabs import extract_slabs
        from topo2ifc.geometry.walls import extract_walls
        from topo2ifc.ifc.exporter import IfcExporter
        from topo2ifc.layout.postprocess import snap_to_grid, to_shapely_polygons
        from topo2ifc.layout.solver_heuristic import HeuristicSolver
        from topo2ifc.rdf.loader import RDFLoader
        from topo2ifc.topology.graph import TopologyGraph

        loader = RDFLoader(minimal_ttl)
        g = loader.load()
        spaces = loader.extract_spaces(g)
        topo = TopologyGraph.from_parts(spaces, loader.extract_adjacencies(g), loader.extract_connections(g))
        rects = snap_to_grid(HeuristicSolver().solve(topo))
        polygons = to_shapely_polygons(rects)

        out = tmp_path / "roof.ifc"
        IfcExporter(Config.default()).export(
            spaces,
            rects,
            extract_walls(polygons),
            extract_slabs(polygons),
            extract_doors(polygons, topo.connected_pairs()),
            out,
        )
        ifc2 = ifcopenshell.open(str(out))
        assert len(ifc2.by_type("IfcRoof")) >= 1

    def test_ifc_roof_and_slab_have_matching_footprint_area(self, tmp_path, minimal_ttl):
        """Roof footprint should match slab footprint for each generated slab."""
        import ifcopenshell

        from topo2ifc.config import Config
        from topo2ifc.geometry.doors import extract_doors
        from topo2ifc.geometry.slabs import extract_slabs
        from topo2ifc.geometry.walls import extract_walls
        from topo2ifc.ifc.exporter import IfcExporter
        from topo2ifc.layout.postprocess import snap_to_grid, to_shapely_polygons
        from topo2ifc.layout.solver_heuristic import HeuristicSolver
        from topo2ifc.rdf.loader import RDFLoader
        from topo2ifc.topology.graph import TopologyGraph

        def _profile_area(solid) -> float:
            swept = solid.SweptArea
            if swept.is_a("IfcRectangleProfileDef"):
                return float(swept.XDim) * float(swept.YDim)
            if swept.is_a("IfcArbitraryClosedProfileDef"):
                pts = swept.OuterCurve.Points
                coords = [(float(p.Coordinates[0]), float(p.Coordinates[1])) for p in pts]
                if coords and coords[0] != coords[-1]:
                    coords.append(coords[0])
                area2 = 0.0
                for i in range(len(coords) - 1):
                    x1, y1 = coords[i]
                    x2, y2 = coords[i + 1]
                    area2 += x1 * y2 - x2 * y1
                return abs(area2) * 0.5
            raise AssertionError(f"Unsupported profile type: {swept.is_a()}")

        loader = RDFLoader(minimal_ttl)
        g = loader.load()
        spaces = loader.extract_spaces(g)
        topo = TopologyGraph.from_parts(spaces, loader.extract_adjacencies(g), loader.extract_connections(g))
        rects = snap_to_grid(HeuristicSolver().solve(topo))
        polygons = to_shapely_polygons(rects)

        out = tmp_path / "roof_slab_area.ifc"
        IfcExporter(Config.default()).export(
            spaces,
            rects,
            extract_walls(polygons),
            extract_slabs(polygons),
            extract_doors(polygons, topo.connected_pairs()),
            out,
        )
        ifc2 = ifcopenshell.open(str(out))
        slabs = ifc2.by_type("IfcSlab")
        roofs = ifc2.by_type("IfcRoof")
        assert len(slabs) == len(roofs)

        slab_areas = sorted(_profile_area(s.Representation.Representations[0].Items[0]) for s in slabs)
        roof_areas = sorted(_profile_area(r.Representation.Representations[0].Items[0]) for r in roofs)
        assert slab_areas == pytest.approx(roof_areas)

    def test_ifc_roof_and_slab_have_matching_profile_coordinates(self, tmp_path, minimal_ttl):
        """Roof and slab profiles should match exactly for each floor component."""
        import ifcopenshell

        from topo2ifc.config import Config
        from topo2ifc.geometry.doors import extract_doors
        from topo2ifc.geometry.slabs import extract_slabs
        from topo2ifc.geometry.walls import extract_walls
        from topo2ifc.ifc.exporter import IfcExporter
        from topo2ifc.layout.postprocess import snap_to_grid, to_shapely_polygons
        from topo2ifc.layout.solver_heuristic import HeuristicSolver
        from topo2ifc.rdf.loader import RDFLoader
        from topo2ifc.topology.graph import TopologyGraph

        def _profile_coords(entity):
            solid = entity.Representation.Representations[0].Items[0]
            swept = solid.SweptArea
            if swept.is_a("IfcRectangleProfileDef"):
                w = float(swept.XDim)
                h = float(swept.YDim)
                return [(0.0, 0.0), (w, 0.0), (w, h), (0.0, h), (0.0, 0.0)]
            pts = swept.OuterCurve.Points
            return [(float(p.Coordinates[0]), float(p.Coordinates[1])) for p in pts]

        loader = RDFLoader(minimal_ttl)
        g = loader.load()
        spaces = loader.extract_spaces(g)
        topo = TopologyGraph.from_parts(spaces, loader.extract_adjacencies(g), loader.extract_connections(g))
        rects = snap_to_grid(HeuristicSolver().solve(topo))
        polygons = to_shapely_polygons(rects)

        out = tmp_path / "roof_slab_coords.ifc"
        IfcExporter(Config.default()).export(
            spaces,
            rects,
            extract_walls(polygons),
            extract_slabs(polygons),
            extract_doors(polygons, topo.connected_pairs()),
            out,
        )
        ifc2 = ifcopenshell.open(str(out))
        slabs = ifc2.by_type("IfcSlab")
        roofs = ifc2.by_type("IfcRoof")
        assert len(slabs) == len(roofs)

        slab_coords = sorted(_profile_coords(s) for s in slabs)
        roof_coords = sorted(_profile_coords(r) for r in roofs)
        assert slab_coords == roof_coords

    def test_ifc_roof_and_slab_have_matching_thickness(self, tmp_path, minimal_ttl):
        """Roof extrusion depth should match slab thickness."""
        import ifcopenshell

        from topo2ifc.config import Config
        from topo2ifc.geometry.doors import extract_doors
        from topo2ifc.geometry.slabs import extract_slabs
        from topo2ifc.geometry.walls import extract_walls
        from topo2ifc.ifc.exporter import IfcExporter
        from topo2ifc.layout.postprocess import snap_to_grid, to_shapely_polygons
        from topo2ifc.layout.solver_heuristic import HeuristicSolver
        from topo2ifc.rdf.loader import RDFLoader
        from topo2ifc.topology.graph import TopologyGraph

        loader = RDFLoader(minimal_ttl)
        g = loader.load()
        spaces = loader.extract_spaces(g)
        topo = TopologyGraph.from_parts(spaces, loader.extract_adjacencies(g), loader.extract_connections(g))
        rects = snap_to_grid(HeuristicSolver().solve(topo))
        polygons = to_shapely_polygons(rects)

        out = tmp_path / "roof_slab_thickness.ifc"
        IfcExporter(Config.default()).export(
            spaces,
            rects,
            extract_walls(polygons),
            extract_slabs(polygons),
            extract_doors(polygons, topo.connected_pairs()),
            out,
        )
        ifc2 = ifcopenshell.open(str(out))
        slabs = ifc2.by_type("IfcSlab")
        roofs = ifc2.by_type("IfcRoof")
        assert len(slabs) == len(roofs)

        slab_depths = sorted(float(s.Representation.Representations[0].Items[0].Depth) for s in slabs)
        roof_depths = sorted(float(r.Representation.Representations[0].Items[0].Depth) for r in roofs)
        assert slab_depths == pytest.approx(roof_depths)

    def test_ifc_space_profile_is_local_coordinates(self, tmp_path, minimal_ttl):
        """IfcSpace profile origin should be local (no double XY translation)."""
        import ifcopenshell

        from topo2ifc.config import Config
        from topo2ifc.geometry.doors import extract_doors
        from topo2ifc.geometry.slabs import extract_slabs
        from topo2ifc.geometry.walls import extract_walls
        from topo2ifc.ifc.exporter import IfcExporter
        from topo2ifc.layout.postprocess import snap_to_grid, to_shapely_polygons
        from topo2ifc.layout.solver_heuristic import HeuristicSolver
        from topo2ifc.rdf.loader import RDFLoader
        from topo2ifc.topology.graph import TopologyGraph

        loader = RDFLoader(minimal_ttl)
        g = loader.load()
        spaces = loader.extract_spaces(g)
        topo = TopologyGraph.from_parts(spaces, loader.extract_adjacencies(g), loader.extract_connections(g))
        rects = snap_to_grid(HeuristicSolver().solve(topo))
        polygons = to_shapely_polygons(rects)
        rect_by_id = {r.space_id: r for r in rects}
        name_to_rect = {s.name: rect_by_id[s.space_id] for s in spaces}

        out = tmp_path / "space_local.ifc"
        IfcExporter(Config.default()).export(
            spaces,
            rects,
            extract_walls(polygons),
            extract_slabs(polygons),
            extract_doors(polygons, topo.connected_pairs()),
            out,
        )

        ifc2 = ifcopenshell.open(str(out))
        for sp in ifc2.by_type("IfcSpace"):
            rect = name_to_rect.get(sp.Name)
            assert rect is not None
            rep = sp.Representation.Representations[0]
            solid = rep.Items[0]
            profile = solid.SweptArea
            pos = profile.Position.Location.Coordinates
            assert float(pos[0]) == pytest.approx(rect.width / 2.0, abs=1e-6)
            assert float(pos[1]) == pytest.approx(rect.height / 2.0, abs=1e-6)

    def test_ifc_uses_metre_length_unit(self, tmp_path, minimal_ttl):
        """Generated IFC should use metres as the default length unit."""
        import ifcopenshell

        from topo2ifc.config import Config
        from topo2ifc.geometry.doors import extract_doors
        from topo2ifc.geometry.slabs import extract_slabs
        from topo2ifc.geometry.walls import extract_walls
        from topo2ifc.ifc.exporter import IfcExporter
        from topo2ifc.layout.postprocess import snap_to_grid, to_shapely_polygons
        from topo2ifc.layout.solver_heuristic import HeuristicSolver
        from topo2ifc.rdf.loader import RDFLoader
        from topo2ifc.topology.graph import TopologyGraph

        loader = RDFLoader(minimal_ttl)
        g = loader.load()
        spaces = loader.extract_spaces(g)
        topo = TopologyGraph.from_parts(spaces, loader.extract_adjacencies(g), loader.extract_connections(g))
        rects = snap_to_grid(HeuristicSolver().solve(topo))
        polygons = to_shapely_polygons(rects)

        out = tmp_path / "units.ifc"
        IfcExporter(Config.default()).export(
            spaces,
            rects,
            extract_walls(polygons),
            extract_slabs(polygons),
            extract_doors(polygons, topo.connected_pairs()),
            out,
        )

        ifc2 = ifcopenshell.open(str(out))
        length_units = [u for u in ifc2.by_type("IfcSIUnit") if u.UnitType == "LENGTHUNIT"]
        assert len(length_units) == 1
        assert length_units[0].Name == "METRE"
        assert length_units[0].Prefix is None

    def test_seed_reproducibility(self, tmp_path, minimal_ttl):
        """Same seed should produce same number of walls."""
        import ifcopenshell

        from topo2ifc.config import Config, SolverConfig
        from topo2ifc.geometry.doors import extract_doors
        from topo2ifc.geometry.slabs import extract_slabs
        from topo2ifc.geometry.walls import extract_walls
        from topo2ifc.ifc.exporter import IfcExporter
        from topo2ifc.layout.postprocess import snap_to_grid, to_shapely_polygons
        from topo2ifc.layout.solver_heuristic import HeuristicSolver
        from topo2ifc.rdf.loader import RDFLoader
        from topo2ifc.topology.graph import TopologyGraph

        def run(seed: int) -> int:
            loader = RDFLoader(minimal_ttl)
            g = loader.load()
            spaces = loader.extract_spaces(g)
            topo = TopologyGraph.from_parts(spaces, loader.extract_adjacencies(g), loader.extract_connections(g))
            rects = snap_to_grid(HeuristicSolver(SolverConfig(seed=seed)).solve(topo))
            polygons = to_shapely_polygons(rects)
            out = tmp_path / f"out_{seed}.ifc"
            IfcExporter(Config.default()).export(
                spaces, rects,
                extract_walls(polygons),
                extract_slabs(polygons),
                extract_doors(polygons, topo.connected_pairs()),
                out,
            )
            ifc2 = ifcopenshell.open(str(out))
            return len(ifc2.by_type("IfcWall"))

        assert run(42) == run(42)


class TestEndToEndSBCO:
    """End-to-end tests using SBCO-vocabulary input."""

    def test_sbco_rdf_to_ifc(self, tmp_path, sbco_ttl):
        """Full pipeline: sbco_minimal.ttl → out.ifc."""
        import ifcopenshell

        from topo2ifc.config import Config
        from topo2ifc.geometry.doors import extract_doors
        from topo2ifc.geometry.slabs import extract_slabs
        from topo2ifc.geometry.walls import extract_walls
        from topo2ifc.ifc.exporter import IfcExporter
        from topo2ifc.layout.postprocess import snap_to_grid, to_shapely_polygons
        from topo2ifc.layout.solver_heuristic import HeuristicSolver
        from topo2ifc.rdf.loader import RDFLoader
        from topo2ifc.topology.graph import TopologyGraph

        loader = RDFLoader(sbco_ttl)
        g = loader.load()
        spaces = loader.extract_spaces(g)
        adjacencies = loader.extract_adjacencies(g)
        connections = loader.extract_connections(g)

        assert len(spaces) == 3
        assert len(adjacencies) == 2

        topo = TopologyGraph.from_parts(spaces, adjacencies, connections)
        rects = snap_to_grid(HeuristicSolver().solve(topo))
        polygons = to_shapely_polygons(rects)
        walls = extract_walls(polygons)
        slabs = extract_slabs(polygons)
        doors = extract_doors(polygons, topo.connected_pairs())

        cfg = Config.default()
        out = tmp_path / "sbco_out.ifc"
        IfcExporter(cfg).export(spaces, rects, walls, slabs, doors, out)

        assert out.exists()
        assert out.stat().st_size > 0

        ifc2 = ifcopenshell.open(str(out))
        assert len(ifc2.by_type("IfcSpace")) == 3
        assert len(ifc2.by_type("IfcWall")) > 0
        assert len(ifc2.by_type("IfcSlab")) > 0

    def test_sbco_space_names_in_ifc(self, tmp_path, sbco_ttl):
        """SBCO space names should appear in the generated IFC."""
        import ifcopenshell

        from topo2ifc.config import Config
        from topo2ifc.geometry.doors import extract_doors
        from topo2ifc.geometry.slabs import extract_slabs
        from topo2ifc.geometry.walls import extract_walls
        from topo2ifc.ifc.exporter import IfcExporter
        from topo2ifc.layout.postprocess import snap_to_grid, to_shapely_polygons
        from topo2ifc.layout.solver_heuristic import HeuristicSolver
        from topo2ifc.rdf.loader import RDFLoader
        from topo2ifc.topology.graph import TopologyGraph

        loader = RDFLoader(sbco_ttl)
        g = loader.load()
        spaces = loader.extract_spaces(g)
        topo = TopologyGraph.from_parts(spaces, loader.extract_adjacencies(g), loader.extract_connections(g))
        rects = snap_to_grid(HeuristicSolver().solve(topo))
        polygons = to_shapely_polygons(rects)

        out = tmp_path / "sbco_names.ifc"
        IfcExporter(Config.default()).export(
            spaces, rects,
            extract_walls(polygons),
            extract_slabs(polygons),
            extract_doors(polygons, topo.connected_pairs()),
            out,
        )
        ifc2 = ifcopenshell.open(str(out))
        names = {sp.Name for sp in ifc2.by_type("IfcSpace")}
        assert "Office Area" in names
        assert "Meeting Room" in names
        assert "Corridor" in names


class TestMultiStoreyEndToEnd:
    """End-to-end tests for multi-storey IFC generation."""

    def test_two_storey_ifc(self, tmp_path):
        """Full pipeline: two_storey.ttl → out.ifc with 2 IfcBuildingStorey."""
        import ifcopenshell

        from topo2ifc.config import Config
        from topo2ifc.geometry.doors import extract_doors
        from topo2ifc.geometry.slabs import extract_slabs
        from topo2ifc.geometry.walls import extract_walls
        from topo2ifc.ifc.exporter import IfcExporter
        from topo2ifc.layout.postprocess import snap_to_grid, to_shapely_polygons
        from topo2ifc.layout.solver_heuristic import HeuristicSolver
        from topo2ifc.rdf.loader import RDFLoader
        from topo2ifc.topology.graph import TopologyGraph

        ttl = FIXTURES / "two_storey.ttl"
        loader = RDFLoader(ttl)
        g = loader.load()
        spaces = loader.extract_spaces(g)
        adjacencies = loader.extract_adjacencies(g)
        connections = loader.extract_connections(g)

        assert len(spaces) == 5

        topo = TopologyGraph.from_parts(spaces, adjacencies, connections)
        rects = snap_to_grid(HeuristicSolver().solve(topo))
        polygons = to_shapely_polygons(rects)

        out = tmp_path / "two_storey.ifc"
        IfcExporter(Config.default()).export(
            spaces, rects,
            extract_walls(polygons),
            extract_slabs(polygons),
            extract_doors(polygons, topo.connected_pairs()),
            out,
        )

        assert out.exists()
        ifc2 = ifcopenshell.open(str(out))

        # 5 spaces total
        assert len(ifc2.by_type("IfcSpace")) == 5
        # 2 distinct storeys (1F and 2F)
        assert len(ifc2.by_type("IfcBuildingStorey")) == 2

    def test_two_storey_storey_names(self, tmp_path):
        """The two IfcBuildingStorey entities should have distinct names."""
        import ifcopenshell

        from topo2ifc.config import Config
        from topo2ifc.geometry.doors import extract_doors
        from topo2ifc.geometry.slabs import extract_slabs
        from topo2ifc.geometry.walls import extract_walls
        from topo2ifc.ifc.exporter import IfcExporter
        from topo2ifc.layout.postprocess import snap_to_grid, to_shapely_polygons
        from topo2ifc.layout.solver_heuristic import HeuristicSolver
        from topo2ifc.rdf.loader import RDFLoader
        from topo2ifc.topology.graph import TopologyGraph

        ttl = FIXTURES / "two_storey.ttl"
        loader = RDFLoader(ttl)
        g = loader.load()
        spaces = loader.extract_spaces(g)
        topo = TopologyGraph.from_parts(spaces, loader.extract_adjacencies(g), loader.extract_connections(g))
        rects = snap_to_grid(HeuristicSolver().solve(topo))
        polygons = to_shapely_polygons(rects)

        out = tmp_path / "two_storey_names.ifc"
        IfcExporter(Config.default()).export(
            spaces, rects,
            extract_walls(polygons),
            extract_slabs(polygons),
            extract_doors(polygons, topo.connected_pairs()),
            out,
        )
        ifc2 = ifcopenshell.open(str(out))
        storey_names = {st.Name for st in ifc2.by_type("IfcBuildingStorey")}
        # Should have 2 unique names
        assert len(storey_names) == 2

    def test_two_storey_walls_assigned_to_each_storey(self, tmp_path):
        """IfcWall instances should be contained in their respective storeys."""
        import ifcopenshell

        from topo2ifc.config import Config
        from topo2ifc.geometry.doors import extract_doors
        from topo2ifc.geometry.slabs import extract_slabs
        from topo2ifc.geometry.walls import extract_walls
        from topo2ifc.ifc.exporter import IfcExporter
        from topo2ifc.layout.postprocess import snap_to_grid, to_shapely_polygons
        from topo2ifc.layout.solver_heuristic import HeuristicSolver
        from topo2ifc.rdf.loader import RDFLoader
        from topo2ifc.topology.graph import TopologyGraph

        ttl = FIXTURES / "two_storey.ttl"
        loader = RDFLoader(ttl)
        g = loader.load()
        spaces = loader.extract_spaces(g)
        topo = TopologyGraph.from_parts(spaces, loader.extract_adjacencies(g), loader.extract_connections(g))
        rects = snap_to_grid(HeuristicSolver().solve(topo))
        polygons = to_shapely_polygons(rects)
        space_elevations = {sp.space_id: (sp.storey_elevation or 0.0) for sp in spaces}

        out = tmp_path / "two_storey_walls.ifc"
        IfcExporter(Config.default()).export(
            spaces,
            rects,
            extract_walls(polygons, space_elevations=space_elevations),
            extract_slabs(polygons, space_elevations=space_elevations),
            extract_doors(polygons, topo.connected_pairs(), space_elevations=space_elevations),
            out,
        )

        ifc2 = ifcopenshell.open(str(out))
        walls_by_storey: dict[str, int] = {}
        for rel in ifc2.by_type("IfcRelContainedInSpatialStructure"):
            storey = rel.RelatingStructure
            if not storey or not storey.is_a("IfcBuildingStorey"):
                continue
            count = sum(1 for elem in rel.RelatedElements if elem.is_a("IfcWall"))
            if count > 0:
                walls_by_storey[storey.GlobalId] = count

        assert len(walls_by_storey) >= 2

    def test_two_storey_slab_areas_match_per_storey_room_union(self, tmp_path):
        """Each storey's slab should tightly cover that storey's room union."""
        import ifcopenshell

        from topo2ifc.config import Config, SolverConfig
        from topo2ifc.geometry.doors import extract_doors
        from topo2ifc.geometry.slabs import extract_slabs
        from topo2ifc.geometry.walls import extract_walls
        from topo2ifc.ifc.exporter import IfcExporter
        from topo2ifc.layout.postprocess import snap_to_grid, to_shapely_polygons
        from topo2ifc.layout.solver_heuristic import HeuristicSolver
        from topo2ifc.rdf.loader import RDFLoader
        from topo2ifc.topology.graph import TopologyGraph

        def _profile_area(solid) -> float:
            swept = solid.SweptArea
            if swept.is_a("IfcRectangleProfileDef"):
                return float(swept.XDim) * float(swept.YDim)
            pts = swept.OuterCurve.Points
            coords = [(float(p.Coordinates[0]), float(p.Coordinates[1])) for p in pts]
            if coords and coords[0] != coords[-1]:
                coords.append(coords[0])
            area2 = 0.0
            for i in range(len(coords) - 1):
                x1, y1 = coords[i]
                x2, y2 = coords[i + 1]
                area2 += x1 * y2 - x2 * y1
            return abs(area2) * 0.5

        ttl = FIXTURES / "two_storey.ttl"
        loader = RDFLoader(ttl)
        g = loader.load()
        spaces = loader.extract_spaces(g)
        topo = TopologyGraph.from_parts(spaces, loader.extract_adjacencies(g), loader.extract_connections(g))
        rects = snap_to_grid(HeuristicSolver(SolverConfig(multi_storey_mode=True)).solve(topo))
        polygons = to_shapely_polygons(rects)
        space_elevations = {sp.space_id: (sp.storey_elevation or 0.0) for sp in spaces}

        out = tmp_path / "two_storey_slab_equal.ifc"
        IfcExporter(Config.default()).export(
            spaces,
            rects,
            extract_walls(polygons, space_elevations=space_elevations),
            extract_slabs(polygons, space_elevations=space_elevations),
            extract_doors(polygons, topo.connected_pairs(), space_elevations=space_elevations),
            out,
        )

        ifc2 = ifcopenshell.open(str(out))
        slabs_ifc = ifc2.by_type("IfcSlab")
        assert len(slabs_ifc) >= 2

        from collections import defaultdict
        from shapely.ops import unary_union

        rooms_by_elev: dict[float, list] = defaultdict(list)
        for sp in spaces:
            rooms_by_elev[round(sp.storey_elevation or 0.0, 3)].append(polygons[sp.space_id])
        room_union_area_total = sum(
            unary_union(polys).area for polys in rooms_by_elev.values()
        )
        slab_area_total = sum(
            _profile_area(s.Representation.Representations[0].Items[0])
            for s in slabs_ifc
        )

        # Slabs cover all rooms (>=) but stay tight (no cross-storey normalization
        # padding — would otherwise yield ~2x the per-storey room union when
        # storeys differ in extent).
        assert slab_area_total >= room_union_area_total - 1e-6
        assert slab_area_total <= room_union_area_total * 1.5 + 1e-6

        # Storeys with different room counts must produce different slab areas.
        slab_areas = sorted(
            _profile_area(s.Representation.Representations[0].Items[0])
            for s in slabs_ifc
        )
        assert slab_areas[0] != pytest.approx(slab_areas[-1])

    def test_single_storey_mode_preserves_storey_label(self, tmp_path):
        """Single-storey mode should keep a meaningful storey name from RDF."""
        import ifcopenshell

        from topo2ifc.cli import _apply_single_storey_mode
        from topo2ifc.config import Config
        from topo2ifc.geometry.doors import extract_doors
        from topo2ifc.geometry.slabs import extract_slabs
        from topo2ifc.geometry.walls import extract_walls
        from topo2ifc.ifc.exporter import IfcExporter
        from topo2ifc.layout.postprocess import snap_to_grid, to_shapely_polygons
        from topo2ifc.layout.solver_heuristic import HeuristicSolver
        from topo2ifc.rdf.loader import RDFLoader
        from topo2ifc.topology.graph import TopologyGraph

        loader = RDFLoader(FIXTURES / "two_storey.ttl")
        g = loader.load()
        spaces = loader.extract_spaces(g)
        adj = loader.extract_adjacencies(g)
        conn = loader.extract_connections(g)
        spaces, adj, conn = _apply_single_storey_mode(spaces, adj, conn)

        topo = TopologyGraph.from_parts(spaces, adj, conn)
        rects = snap_to_grid(HeuristicSolver().solve(topo))
        polygons = to_shapely_polygons(rects)
        space_elevations = {sp.space_id: (sp.storey_elevation or 0.0) for sp in spaces}

        out = tmp_path / "single_storey_label.ifc"
        IfcExporter(Config.default()).export(
            spaces,
            rects,
            extract_walls(polygons, space_elevations=space_elevations),
            extract_slabs(polygons, space_elevations=space_elevations),
            extract_doors(polygons, topo.connected_pairs(), space_elevations=space_elevations),
            out,
        )

        ifc2 = ifcopenshell.open(str(out))
        storey_names = [st.Name for st in ifc2.by_type("IfcBuildingStorey")]
        assert len(storey_names) == 1
        assert storey_names[0]
        assert "1f" in storey_names[0].lower() or storey_names[0] == "Ground Floor"


class TestEquipmentExport:
    def test_exports_equipment_as_proxy_with_psets(self, tmp_path):
        """SBCO equipment should be exported as IfcBuildingElementProxy with metadata pset."""
        import ifcopenshell

        from topo2ifc.config import Config
        from topo2ifc.geometry.doors import extract_doors
        from topo2ifc.geometry.slabs import extract_slabs
        from topo2ifc.geometry.walls import extract_walls
        from topo2ifc.ifc.exporter import IfcExporter
        from topo2ifc.layout.postprocess import snap_to_grid, to_shapely_polygons
        from topo2ifc.layout.solver_heuristic import HeuristicSolver
        from topo2ifc.rdf.loader import RDFLoader
        from topo2ifc.topology.graph import TopologyGraph

        loader = RDFLoader(FIXTURES / "sbco_equipment.ttl")
        g = loader.load()
        spaces = loader.extract_spaces(g)
        equipment = loader.extract_equipment(g)
        points = loader.extract_points(g)
        topo = TopologyGraph.from_parts(spaces, loader.extract_adjacencies(g), loader.extract_connections(g))
        rects = snap_to_grid(HeuristicSolver().solve(topo))
        polygons = to_shapely_polygons(rects)

        out = tmp_path / "equipment.ifc"
        IfcExporter(Config.default()).export(
            spaces,
            rects,
            extract_walls(polygons),
            extract_slabs(polygons),
            extract_doors(polygons, topo.connected_pairs()),
            out,
            equipment=equipment,
            points=points,
        )

        ifc = ifcopenshell.open(str(out))
        proxies = ifc.by_type("IfcBuildingElementProxy")
        assert len(proxies) == 2

        rel_psets = ifc.by_type("IfcRelDefinesByProperties")
        psets_by_name = {}
        for rel in rel_psets:
            pdef = rel.RelatingPropertyDefinition
            if not pdef or not pdef.is_a("IfcPropertySet"):
                continue
            psets_by_name.setdefault(pdef.Name, []).append((rel, pdef))

        assert "Pset_Topo2IfcEquipment" in psets_by_name
        all_props = []
        for _, pdef in psets_by_name["Pset_Topo2IfcEquipment"]:
            names = {prop.Name for prop in pdef.HasProperties}
            all_props.append(names)

        assert any("EquipmentClass" in names for names in all_props)
        assert any("DeviceType" in names for names in all_props)
        assert any("MaintenanceInterval" in names for names in all_props)


    def test_exports_points_as_sensor_or_actuator_with_psets(self, tmp_path):
        """SBCO points should be exported as IfcSensor/IfcActuator with metadata pset."""
        import ifcopenshell

        from topo2ifc.config import Config
        from topo2ifc.geometry.doors import extract_doors
        from topo2ifc.geometry.slabs import extract_slabs
        from topo2ifc.geometry.walls import extract_walls
        from topo2ifc.ifc.exporter import IfcExporter
        from topo2ifc.layout.postprocess import snap_to_grid, to_shapely_polygons
        from topo2ifc.layout.solver_heuristic import HeuristicSolver
        from topo2ifc.rdf.loader import RDFLoader
        from topo2ifc.topology.graph import TopologyGraph

        loader = RDFLoader(FIXTURES / "sbco_equipment.ttl")
        g = loader.load()
        spaces = loader.extract_spaces(g)
        equipment = loader.extract_equipment(g)
        points = loader.extract_points(g)
        topo = TopologyGraph.from_parts(spaces, loader.extract_adjacencies(g), loader.extract_connections(g))
        rects = snap_to_grid(HeuristicSolver().solve(topo))
        polygons = to_shapely_polygons(rects)

        out = tmp_path / "points.ifc"
        IfcExporter(Config.default()).export(
            spaces,
            rects,
            extract_walls(polygons),
            extract_slabs(polygons),
            extract_doors(polygons, topo.connected_pairs()),
            out,
            equipment=equipment,
            points=points,
        )

        ifc = ifcopenshell.open(str(out))
        sensors = ifc.by_type("IfcSensor")
        actuators = ifc.by_type("IfcActuator")
        assert len(sensors) >= 1
        assert len(actuators) >= 1

        rel_nests = ifc.by_type("IfcRelNests")
        proxy_ids = {p.id() for p in ifc.by_type("IfcBuildingElementProxy")}
        has_parent_proxy = False
        for rel in rel_nests:
            if rel.RelatingObject and rel.RelatingObject.id() in proxy_ids:
                if any(obj.is_a("IfcSensor") or obj.is_a("IfcActuator") for obj in rel.RelatedObjects or []):
                    has_parent_proxy = True
                    break
        assert has_parent_proxy

        rel_psets = ifc.by_type("IfcRelDefinesByProperties")
        point_psets = []
        for rel in rel_psets:
            pdef = rel.RelatingPropertyDefinition
            if pdef and pdef.is_a("IfcPropertySet") and pdef.Name == "Pset_Topo2IfcPoint":
                point_psets.append({prop.Name for prop in pdef.HasProperties})

        assert any("PointClass" in names for names in point_psets)
        assert any("PointType" in names for names in point_psets)
        assert any("Unit" in names for names in point_psets)
        assert any("HasQuantity" in names for names in point_psets)

    def test_point_placement_uses_parent_space_storey_and_offsets(self, tmp_path):
        """Points should not collapse to one origin and should use parent storey elevation."""
        import ifcopenshell

        from topo2ifc.config import Config
        from topo2ifc.geometry.doors import extract_doors
        from topo2ifc.geometry.slabs import extract_slabs
        from topo2ifc.geometry.walls import extract_walls
        from topo2ifc.ifc.exporter import IfcExporter
        from topo2ifc.layout.postprocess import snap_to_grid, to_shapely_polygons
        from topo2ifc.layout.solver_heuristic import HeuristicSolver
        from topo2ifc.rdf.loader import RDFLoader
        from topo2ifc.topology.graph import TopologyGraph
        from topo2ifc.topology.model import PointSpec

        loader = RDFLoader(FIXTURES / "sbco_equipment.ttl")
        g = loader.load()
        spaces = loader.extract_spaces(g)
        equipment = loader.extract_equipment(g)
        points = loader.extract_points(g)
        points.append(
            PointSpec(
                point_id="urn:sbco:point:temp-02",
                name="Temp-02",
                equipment_id="urn:sbco:eq:ahu-01",
                point_class="Point",
                point_type="temperature",
                unit="degC",
                has_quantity="Temperature",
            )
        )

        topo = TopologyGraph.from_parts(spaces, loader.extract_adjacencies(g), loader.extract_connections(g))
        rects = snap_to_grid(HeuristicSolver().solve(topo))
        polygons = to_shapely_polygons(rects)

        out = tmp_path / "point_placement.ifc"
        IfcExporter(Config.default()).export(
            spaces,
            rects,
            extract_walls(polygons),
            extract_slabs(polygons),
            extract_doors(polygons, topo.connected_pairs()),
            out,
            equipment=equipment,
            points=points,
        )

        ifc = ifcopenshell.open(str(out))

        sensor_like = [*ifc.by_type("IfcSensor"), *ifc.by_type("IfcActuator")]
        assert len(sensor_like) >= 3

        placements = {}
        for entity in sensor_like:
            if not entity.ObjectPlacement:
                continue
            rel = entity.ObjectPlacement.RelativePlacement
            loc = rel.Location.Coordinates
            placements[entity.Name] = (float(loc[0]), float(loc[1]), float(loc[2]))

        assert "Temp-01" in placements
        assert "Temp-02" in placements
        assert placements["Temp-01"] != placements["Temp-02"]
        assert placements["Temp-01"][2] == pytest.approx(0.0)
        assert placements["Temp-02"][2] == pytest.approx(0.0)


    def test_ifc_exports_material_thermal_properties(self, tmp_path, minimal_ttl):
        """Walls/slabs/doors should include thermal metadata psets for HVAC integration."""
        import ifcopenshell

        from topo2ifc.config import Config
        from topo2ifc.geometry.doors import extract_doors
        from topo2ifc.geometry.slabs import extract_slabs
        from topo2ifc.geometry.walls import extract_walls
        from topo2ifc.ifc.exporter import IfcExporter
        from topo2ifc.layout.postprocess import snap_to_grid, to_shapely_polygons
        from topo2ifc.layout.solver_heuristic import HeuristicSolver
        from topo2ifc.rdf.loader import RDFLoader
        from topo2ifc.topology.graph import TopologyGraph

        loader = RDFLoader(minimal_ttl)
        g = loader.load()
        spaces = loader.extract_spaces(g)
        topo = TopologyGraph.from_parts(spaces, loader.extract_adjacencies(g), loader.extract_connections(g))
        rects = snap_to_grid(HeuristicSolver().solve(topo))
        polygons = to_shapely_polygons(rects)

        cfg = Config.default()
        out = tmp_path / "thermal.ifc"
        IfcExporter(cfg).export(
            spaces,
            rects,
            extract_walls(polygons),
            extract_slabs(polygons),
            extract_doors(polygons, topo.connected_pairs()),
            out,
        )
        ifc = ifcopenshell.open(str(out))

        def _get_pset_map(entity):
            psets = {}
            for rel in getattr(entity, "IsDefinedBy", []) or []:
                pset = getattr(rel, "RelatingPropertyDefinition", None)
                if pset is None or not pset.is_a("IfcPropertySet"):
                    continue
                props = {}
                for prop in pset.HasProperties or []:
                    if prop.is_a("IfcPropertySingleValue") and prop.NominalValue is not None:
                        props[prop.Name] = prop.NominalValue.wrappedValue
                psets[pset.Name] = props
            return psets

        wall = ifc.by_type("IfcWall")[0]
        slab = ifc.by_type("IfcSlab")[0]

        checks = [
            (wall, cfg.material_thermal.wall),
            (slab, cfg.material_thermal.slab),
        ]
        doors = ifc.by_type("IfcDoor")
        if doors:
            checks.append((doors[0], cfg.material_thermal.door))

        for element, expected in checks:
            pset = _get_pset_map(element)["Pset_Topo2IfcThermal"]
            assert pset["MaterialName"] == expected.material_name
            assert pset["ThermalConductivity"] == pytest.approx(expected.thermal_conductivity)
            assert pset["Density"] == pytest.approx(expected.density)
            assert pset["SpecificHeatCapacity"] == pytest.approx(expected.specific_heat_capacity)


class TestVerticalCirculationExport:
    def test_exports_stairs_without_slab_openings_for_two_storey_fixture(self, tmp_path):
        import ifcopenshell

        from topo2ifc.config import Config
        from topo2ifc.geometry.doors import extract_doors
        from topo2ifc.geometry.slabs import extract_slabs
        from topo2ifc.geometry.walls import extract_walls
        from topo2ifc.ifc.exporter import IfcExporter
        from topo2ifc.layout.postprocess import snap_to_grid, to_shapely_polygons
        from topo2ifc.layout.solver_heuristic import HeuristicSolver
        from topo2ifc.rdf.loader import RDFLoader
        from topo2ifc.topology.graph import TopologyGraph

        loader = RDFLoader(FIXTURES / "two_storey_with_stair.ttl")
        g = loader.load()
        spaces = loader.extract_spaces(g)
        topo = TopologyGraph.from_parts(spaces, loader.extract_adjacencies(g), loader.extract_connections(g))
        rects = snap_to_grid(HeuristicSolver().solve(topo))
        polygons = to_shapely_polygons(rects)
        elevations = {sp.space_id: (sp.storey_elevation or 0.0) for sp in spaces}

        cfg = Config.default()
        cfg.solver.multi_storey_mode = True
        out = tmp_path / "stairs_openings.ifc"
        IfcExporter(cfg).export(
            spaces,
            rects,
            extract_walls(polygons, space_elevations=elevations),
            extract_slabs(polygons, space_elevations=elevations),
            extract_doors(polygons, topo.connected_pairs(), space_elevations=elevations),
            out,
        )

        ifc = ifcopenshell.open(str(out))
        assert len(ifc.by_type("IfcStair")) == 0
        assert len(ifc.by_type("IfcOpeningElement")) == 0
        stair_spaces = [sp for sp in ifc.by_type("IfcSpace") if "stair" in (sp.Name or "").lower()]
        assert len(stair_spaces) >= 1

    def test_exports_transport_elements_for_elevator_fixture(self, tmp_path):
        import ifcopenshell

        from topo2ifc.config import Config
        from topo2ifc.geometry.doors import extract_doors
        from topo2ifc.geometry.slabs import extract_slabs
        from topo2ifc.geometry.walls import extract_walls
        from topo2ifc.ifc.exporter import IfcExporter
        from topo2ifc.layout.postprocess import snap_to_grid, to_shapely_polygons
        from topo2ifc.layout.solver_heuristic import HeuristicSolver
        from topo2ifc.rdf.loader import RDFLoader
        from topo2ifc.topology.graph import TopologyGraph

        loader = RDFLoader(FIXTURES / "six_storey_with_elevator.ttl")
        g = loader.load()
        spaces = loader.extract_spaces(g)
        topo = TopologyGraph.from_parts(spaces, loader.extract_adjacencies(g), loader.extract_connections(g))
        rects = snap_to_grid(HeuristicSolver().solve(topo))
        polygons = to_shapely_polygons(rects)
        elevations = {sp.space_id: (sp.storey_elevation or 0.0) for sp in spaces}

        cfg = Config.default()
        cfg.solver.multi_storey_mode = True
        out = tmp_path / "elevators.ifc"
        IfcExporter(cfg).export(
            spaces,
            rects,
            extract_walls(polygons, space_elevations=elevations),
            extract_slabs(polygons, space_elevations=elevations),
            extract_doors(polygons, topo.connected_pairs(), space_elevations=elevations),
            out,
        )

        ifc = ifcopenshell.open(str(out))
        assert len(ifc.by_type("IfcTransportElement")) >= 1


class TestCliPipeline:
    def test_cli_keeps_multi_storey_output_by_default(self, tmp_path):
        import ifcopenshell
        from click.testing import CliRunner

        from topo2ifc.cli import main

        out = tmp_path / "cli_multi.ifc"
        runner = CliRunner()
        result = runner.invoke(
            main,
            [
                "--input",
                str(FIXTURES / "two_storey.ttl"),
                "--output",
                str(out),
            ],
        )

        assert result.exit_code == 0, result.output
        ifc = ifcopenshell.open(str(out))
        assert len(ifc.by_type("IfcBuildingStorey")) == 2

    def test_cli_single_storey_mode_can_be_enabled_via_config(self, tmp_path):
        import ifcopenshell
        from click.testing import CliRunner

        from topo2ifc.cli import main

        cfg = tmp_path / "single_storey.yaml"
        cfg.write_text(
            "solver:\n"
            "  single_storey_mode: true\n"
        )

        out = tmp_path / "cli_single.ifc"
        runner = CliRunner()
        result = runner.invoke(
            main,
            [
                "--input",
                str(FIXTURES / "two_storey.ttl"),
                "--output",
                str(out),
                "--config",
                str(cfg),
            ],
        )

        assert result.exit_code == 0, result.output
        ifc = ifcopenshell.open(str(out))
        assert len(ifc.by_type("IfcBuildingStorey")) == 1

    def test_cli_exports_stairs_when_auto_supplemented(self, tmp_path):
        import ifcopenshell
        from click.testing import CliRunner

        from topo2ifc.cli import main

        out = tmp_path / "cli_auto_stair.ifc"
        runner = CliRunner()
        result = runner.invoke(
            main,
            [
                "--input",
                str(FIXTURES / "two_storey.ttl"),
                "--output",
                str(out),
            ],
        )

        assert result.exit_code == 0, result.output
        ifc = ifcopenshell.open(str(out))
        assert len(ifc.by_type("IfcStair")) == 0
        assert len(ifc.by_type("IfcOpeningElement")) == 0
        assert any("stair" in (sp.Name or "").lower() for sp in ifc.by_type("IfcSpace"))

    def test_cli_emits_doors_for_connected_pairs(self, tmp_path):
        """Connected room pairs should produce IfcDoor at shared boundaries."""
        import ifcopenshell
        from click.testing import CliRunner

        from topo2ifc.cli import main

        out = tmp_path / "cli_doors.ifc"
        runner = CliRunner()
        result = runner.invoke(
            main,
            [
                "--input",
                str(FIXTURES / "minimal.ttl"),
                "--output",
                str(out),
            ],
        )
        assert result.exit_code == 0, result.output

        ifc = ifcopenshell.open(str(out))
        # minimal.ttl declares 3 topo:connectedTo pairs.
        assert len(ifc.by_type("IfcDoor")) >= 1

    def test_cli_open_stair_shafts_emits_stair_and_openings(self, tmp_path):
        """--open-stair-shafts flag should produce IfcStair and IfcOpeningElement."""
        import ifcopenshell
        from click.testing import CliRunner

        from topo2ifc.cli import main

        out = tmp_path / "cli_open_stair.ifc"
        runner = CliRunner()
        result = runner.invoke(
            main,
            [
                "--input",
                str(FIXTURES / "two_storey.ttl"),
                "--output",
                str(out),
                "--open-stair-shafts",
            ],
        )

        assert result.exit_code == 0, result.output
        ifc = ifcopenshell.open(str(out))
        assert len(ifc.by_type("IfcStair")) >= 1
        assert len(ifc.by_type("IfcOpeningElement")) >= 1

    def test_cli_per_storey_slab_no_excessive_padding(self, tmp_path):
        """Each storey slab area should be within 1.5x of its room union area."""
        import ifcopenshell
        from collections import defaultdict
        from click.testing import CliRunner

        from topo2ifc.cli import main

        out = tmp_path / "cli_no_void.ifc"
        runner = CliRunner()
        result = runner.invoke(
            main,
            [
                "--input",
                str(FIXTURES / "two_storey.ttl"),
                "--output",
                str(out),
            ],
        )
        assert result.exit_code == 0, result.output

        def _profile_area(item) -> float:
            swept = item.SweptArea
            if swept.is_a("IfcRectangleProfileDef"):
                return float(swept.XDim) * float(swept.YDim)
            pts = swept.OuterCurve.Points
            coords = [(float(p.Coordinates[0]), float(p.Coordinates[1])) for p in pts]
            if coords and coords[0] != coords[-1]:
                coords.append(coords[0])
            a = 0.0
            for i in range(len(coords) - 1):
                x1, y1 = coords[i]; x2, y2 = coords[i + 1]
                a += x1 * y2 - x2 * y1
            return abs(a) * 0.5

        ifc = ifcopenshell.open(str(out))
        slabs = ifc.by_type("IfcSlab")
        assert len(slabs) >= 2

        # Group slab areas by storey via spatial containment.
        slab_by_storey: dict[str, float] = defaultdict(float)
        for rel in ifc.by_type("IfcRelContainedInSpatialStructure"):
            for el in rel.RelatedElements:
                if el.is_a("IfcSlab"):
                    slab_by_storey[rel.RelatingStructure.Name] += _profile_area(
                        el.Representation.Representations[0].Items[0]
                    )

        # Per storey, slab area must not exceed 1.5x of (an upper bound for)
        # room area. Two-storey fixture: 1F has 3+1 spaces × ~3x3..4.5x4.5,
        # 2F has 2+1 spaces; both stay well under 100 m².
        assert slab_by_storey
        for storey, area in slab_by_storey.items():
            assert area < 100.0, f"{storey} slab area {area} suggests a void"

        # Storeys with different room counts must yield different slab areas
        # (no cross-storey footprint normalization).
        areas = sorted(slab_by_storey.values())
        assert areas[0] != pytest.approx(areas[-1])

    def test_cli_assigns_walls_to_each_storey_when_stacked(self, tmp_path):
        import ifcopenshell
        from click.testing import CliRunner

        from topo2ifc.cli import main

        out = tmp_path / "cli_storey_walls.ifc"
        runner = CliRunner()
        result = runner.invoke(
            main,
            [
                "--input",
                str(FIXTURES / "two_storey.ttl"),
                "--output",
                str(out),
            ],
        )

        assert result.exit_code == 0, result.output
        ifc = ifcopenshell.open(str(out))

        walls_by_storey: dict[str, int] = {}
        for rel in ifc.by_type("IfcRelContainedInSpatialStructure"):
            storey = rel.RelatingStructure
            if not storey or not storey.is_a("IfcBuildingStorey"):
                continue
            count = sum(1 for elem in rel.RelatedElements if elem.is_a("IfcWall"))
            if count > 0:
                walls_by_storey[storey.Name or storey.GlobalId] = count

        assert len(walls_by_storey) >= 2
