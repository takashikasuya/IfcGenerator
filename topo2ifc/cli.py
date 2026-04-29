"""Command-line interface for topo2ifc.

Usage
-----
    topo2ifc --input topology.ttl --output out.ifc
    topo2ifc --input topology.ttl --output out.ifc --solver ortools --seed 42
    topo2ifc --input topology.ttl --output out.ifc --debug /tmp/debug/
"""

from __future__ import annotations

from dataclasses import replace
import logging
import sys
from pathlib import Path
from typing import Optional

import click

from topo2ifc.config import Config, SolverConfig
from topo2ifc.geometry.doors import extract_doors
from topo2ifc.geometry.slabs import extract_slabs
from topo2ifc.geometry.walls import extract_walls
from topo2ifc.ifc.exporter import IfcExporter
from topo2ifc.layout.postprocess import (
    save_layout_geojson,
    save_layout_json,
    snap_to_grid,
    to_shapely_polygons,
)
from topo2ifc.rdf.loader import RDFLoader
from topo2ifc.topology.graph import TopologyGraph
from topo2ifc.topology.model import (
    AdjacencyEdge,
    ConnectionEdge,
    SpaceSpec,
    StoreySpec,
    VerticalCoreSpec,
)
from topo2ifc.validate.checks import validate_layout, validate_topology
from topo2ifc.validate.reports import (
    build_constraints_report,
    compute_area_deviations,
    save_constraints_report,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(levelname)s %(name)s: %(message)s",
    stream=sys.stderr,
)
logger = logging.getLogger("topo2ifc.cli")


def _apply_single_storey_mode(
    spaces: list[SpaceSpec],
    adjacencies: list[AdjacencyEdge],
    connections: list[ConnectionEdge],
    tol: float = 0.01,
) -> tuple[list[SpaceSpec], list[AdjacencyEdge], list[ConnectionEdge]]:
    """Temporarily keep only the lowest storey and normalize it to 0.0m.

    This is a transitional behavior while multi-storey layout stacking is
    being refined.
    """
    elevations = [s.storey_elevation for s in spaces if s.storey_elevation is not None]
    if not elevations:
        return spaces, adjacencies, connections

    base = min(elevations)
    kept_spaces: list[SpaceSpec] = []
    kept_ids: set[str] = set()
    for sp in spaces:
        elev = sp.storey_elevation
        if elev is None or abs(elev - base) <= tol:
            kept_spaces.append(replace(sp, storey_elevation=0.0))
            kept_ids.add(sp.space_id)

    kept_adj = [
        e for e in adjacencies
        if e.space_a in kept_ids and e.space_b in kept_ids
    ]
    kept_conn = [
        e for e in connections
        if e.space_a in kept_ids and e.space_b in kept_ids
    ]
    return kept_spaces, kept_adj, kept_conn


def _auto_supplement_stair_cores(
    spaces: list[SpaceSpec],
    vertical_cores: list[VerticalCoreSpec],
    storeys: list[StoreySpec],
    default_area_target: float = 9.0,
) -> tuple[list[SpaceSpec], list[VerticalCoreSpec]]:
    """Inject stair-room/core specs when a multi-storey topology has none."""
    space_storey_targets = {
        (sp.storey_id, sp.storey_elevation)
        for sp in spaces
        if sp.storey_id is not None or sp.storey_elevation is not None
    }
    storey_count = max(1, len(space_storey_targets) or len(storeys))
    if storey_count < 2:
        return spaces, vertical_cores

    has_stair_core = any(c.core_type.lower() == "stair" for c in vertical_cores)
    has_stair_space = any("stair" in f"{s.space_id} {s.name}".lower() for s in spaces)
    if has_stair_core or has_stair_space:
        return spaces, vertical_cores

    # Prefer storeys that actually own extracted spaces. This avoids injecting
    # stairs into dangling storey nodes that have no space entities.
    if space_storey_targets:
        storey_targets = list(space_storey_targets)
    else:
        storey_targets = []
        seen_targets: set[tuple[str, float | None]] = set()
        for st in storeys:
            key = (st.storey_id, st.elevation)
            if key in seen_targets:
                continue
            seen_targets.add(key)
            storey_targets.append((st.storey_id, st.elevation))

    if len(storey_targets) < 2:
        return spaces, vertical_cores

    augmented_spaces = list(spaces)
    augmented_cores = list(vertical_cores)

    ordered_targets = sorted(
        storey_targets,
        key=lambda x: (x[1] if x[1] is not None else 0.0, x[0] or ""),
    )
    for idx, (storey_id, elevation) in enumerate(ordered_targets, start=1):
        stair_space_id = f"urn:topo2ifc:auto:stair_l{idx}"
        stair_name = f"Auto Stair L{idx}"
        augmented_spaces.append(
            SpaceSpec(
                space_id=stair_space_id,
                name=stair_name,
                category="core",
                area_target=default_area_target,
                storey_id=storey_id,
                storey_elevation=elevation,
            )
        )
        augmented_cores.append(
            VerticalCoreSpec(
                core_id=f"urn:topo2ifc:auto:stair_core_l{idx}",
                core_type="stair",
                name=stair_name,
                space_id=stair_space_id,
            )
        )

    logger.warning(
        "No stair room/core found for multi-storey topology; auto-supplemented %d stair spaces.",
        len(storey_targets),
    )
    return augmented_spaces, augmented_cores


@click.command()
@click.option("--input", "-i", "input_path", required=True, help="Input RDF topology file (Turtle/JSON-LD)")
@click.option("--output", "-o", "output_path", default="out.ifc", show_default=True, help="Output IFC file path")
@click.option("--config", "-c", "config_path", default=None, help="YAML configuration file")
@click.option("--solver", default="heuristic", show_default=True, type=click.Choice(["heuristic", "ortools"]), help="Layout solver")
@click.option("--seed", default=42, show_default=True, help="Random seed for reproducibility")
@click.option("--debug", "debug_dir", default=None, help="Directory for debug outputs (layout.json, .geojson, report)")
@click.option("--verbose", "-v", is_flag=True, help="Enable verbose logging")
@click.option("--open-stair-shafts", is_flag=True, help="Cut vertical shaft openings through slabs at stair cores (in addition to elevator cores) and export IfcStair elements")
def main(
    input_path: str,
    output_path: str,
    config_path: Optional[str],
    solver: str,
    seed: int,
    debug_dir: Optional[str],
    verbose: bool,
    open_stair_shafts: bool,
) -> None:
    """Generate an IFC4 model from an RDF topology description."""
    if verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    # ---- Configuration ------------------------------------------------ #
    if config_path:
        cfg = Config.from_yaml(config_path)
    else:
        cfg = Config.default()
    cfg.solver.solver = solver
    cfg.solver.seed = seed
    if open_stair_shafts:
        cfg.solver.open_stair_shafts = True
    if debug_dir:
        cfg.debug_output_dir = Path(debug_dir)
        cfg.debug_output_dir.mkdir(parents=True, exist_ok=True)

    # ---- Load RDF ----------------------------------------------------- #
    logger.info("Loading topology from %s", input_path)
    loader = RDFLoader(input_path)
    g = loader.load()
    spaces = loader.extract_spaces(g)
    storeys = loader.extract_storeys(g)
    adjacencies = loader.extract_adjacencies(g)
    connections = loader.extract_connections(g)
    vertical_cores = loader.extract_vertical_cores(g)
    equipment = loader.extract_equipment(g)
    points = loader.extract_points(g)
    spaces, vertical_cores = _auto_supplement_stair_cores(spaces, vertical_cores, storeys)
    if cfg.solver.single_storey_mode:
        spaces, adjacencies, connections = _apply_single_storey_mode(
            spaces, adjacencies, connections
        )
    else:
        effective_storeys = {
            (sp.storey_id or "__none__", round(sp.storey_elevation or 0.0, 3))
            for sp in spaces
            if sp.storey_id is not None or sp.storey_elevation is not None
        }
        if len(effective_storeys) >= 2:
            cfg.solver.multi_storey_mode = True
    logger.info("Loaded %d spaces, %d adjacencies, %d connections, %d equipment, %d points", len(spaces), len(adjacencies), len(connections), len(equipment), len(points))

    # ---- Build topology graph ----------------------------------------- #
    topo = TopologyGraph.from_parts(spaces, adjacencies, connections)
    # Determine effective storey count after applying single-storey mode.
    storey_count = 1 if getattr(cfg.solver, "single_storey_mode", False) else max(1, len(storeys))
    topo_errors = validate_topology(
        topo,
        vertical_cores=vertical_cores,
        storey_count=storey_count,
        highrise_elevator_threshold=cfg.solver.highrise_elevator_threshold,
    )
    if topo_errors:
        for e in topo_errors:
            logger.error("Topology error: %s", e)
        raise SystemExit(1)

    # ---- Layout solver ------------------------------------------------ #
    logger.info("Running layout solver: %s", solver)
    if solver == "ortools":
        from topo2ifc.layout.solver_ortools import OrtoolsSolver
        layout_solver = OrtoolsSolver(cfg.solver)
    else:
        from topo2ifc.layout.solver_heuristic import HeuristicSolver
        layout_solver = HeuristicSolver(cfg.solver)

    rects = layout_solver.solve(topo)
    rects = snap_to_grid(rects, grid=0.05)
    logger.info("Layout generated: %d rectangles", len(rects))

    # ---- Validation --------------------------------------------------- #
    layout_errors = validate_layout(rects, spaces)
    area_devs = compute_area_deviations(rects, spaces)
    topology_warnings = loader.get_warnings()
    report = build_constraints_report(
        topo_errors,
        layout_errors,
        area_devs,
        topology_warnings=topology_warnings,
    )

    for warning in topology_warnings:
        logger.warning("Topology warning [%s]: %s (entity=%s, predicate=%s)", warning["code"], warning["message"], warning["entity_id"], warning["predicate"])

    if layout_errors:
        for e in layout_errors:
            logger.warning("Layout warning: %s", e)

    if cfg.debug_output_dir:
        save_layout_json(rects, cfg.debug_output_dir / "layout.json")
        save_layout_geojson(rects, cfg.debug_output_dir / "layout.geojson")
        save_constraints_report(report, cfg.debug_output_dir / "constraints_report.json")
        logger.info("Debug outputs saved to %s", cfg.debug_output_dir)

    # ---- Geometry ----------------------------------------------------- #
    polygons = to_shapely_polygons(rects)
    space_elevations = {
        sp.space_id: (sp.storey_elevation if sp.storey_elevation is not None else cfg.geometry.storey_elevation)
        for sp in spaces
    }
    walls = extract_walls(
        polygons,
        cfg.geometry.wall_thickness,
        cfg.geometry.wall_height,
        space_elevations=space_elevations,
    )
    slabs = extract_slabs(
        polygons,
        cfg.geometry.storey_elevation,
        cfg.geometry.slab_thickness,
        space_elevations=space_elevations,
    )
    conn_pairs = topo.connected_pairs()
    doors = extract_doors(
        polygons,
        conn_pairs,
        cfg.geometry.door_width,
        cfg.geometry.door_height,
        space_elevations=space_elevations,
    )
    logger.info("Geometry: %d walls, %d slabs, %d doors", len(walls), len(slabs), len(doors))

    # ---- IFC export --------------------------------------------------- #
    exporter = IfcExporter(cfg)
    exporter.export(spaces, rects, walls, slabs, doors, output_path, equipment=equipment, points=points)
    logger.info("Done. IFC written to %s", output_path)


if __name__ == "__main__":
    main()
