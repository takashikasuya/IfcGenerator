# PLANS.md

Development plan for the IfcGenerator (`topo2ifc`) project.
AI agents must read this file before starting work and mark each task `[x]` when complete.

---

## Hotfix – IFC geometry visibility

### H-1 Fix IFC project length unit (mm → m)
- [x] Add a regression test ensuring exported IFC uses `IfcSIUnit` length in metres (no `MILLI` prefix).
- [x] Update IFC context setup to assign metre-based project units explicitly.
- [x] Validate that generated geometry remains visible in standard IFC viewers.

### H-2 Fix multi-storey layout and geometry placement
- [x] Fix heuristic layout ordering so disconnected topology components are all placed.
- [x] Propagate per-space storey elevation into slab/wall/door geometry specs.
- [x] Place and container-assign walls/doors/slabs to the correct `IfcBuildingStorey`.
- [x] Add regression tests for disconnected layout and multi-storey wall placement.

### H-3 Improve building-like layout compactness
- [x] Replace fixed-width strip packing with dynamic compact packing based on target total area.
- [x] Add regression test ensuring many disconnected spaces are not all placed in a single row.
- [x] Validate sample IFC generation now produces a more compact floor layout.

### H-4 Temporary single-storey mode and layout refinement
- [x] In CLI pipeline, omit spaces above the lowest detected storey elevation (temporary single-storey behavior).
- [x] Normalize retained storey elevation to 0.0m so exported IFC is handled as a single-storey building.
- [x] Refine heuristic placement for sparse/disconnected topology using compact grid placement.
- [x] Add tests for single-storey filtering and sparse-layout compactness behavior.

### H-5 Restore spatial hierarchy labels in single-storey mode
- [x] Keep original `storey_id` when single-storey filtering is applied.
- [x] Derive `IfcBuildingStorey.Name` from retained RDF storey identifier when available.
- [x] Add regression tests for single-storey storey-label preservation.

### H-6 Layout/Geometry quality overhaul
- [x] Rebuild wall extraction to guarantee building envelope (exterior walls) and interior partitions from shared boundaries.
- [x] Change slab generation to per-storey merged slabs so all spaces are on a continuous slab.
- [x] Strengthen OR-Tools CP-SAT objective with compactness and topology-aware proximity terms.
- [x] Add regression tests for exterior wall presence and merged slab coverage.

### H-7 Fix space placement relative to slab
- [x] Add regression test to ensure IfcSpace profile is local (not globally offset twice).
- [x] Fix IfcSpace geometry creation to avoid double XY translation.
- [x] Validate that generated spaces sit on the merged slab footprint.

### H-8 Fix wall length degeneration and add roof
- [x] Fix wall segment extraction so closed boundary lines are split into meaningful edges.
- [x] Improve shared-boundary extraction to avoid near-zero wall artifacts.
- [x] Export rooftop geometry (`IfcRoof`) for each storey slab footprint.
- [x] Add regression tests for non-degenerate wall lengths and roof existence.


### H-9 Stabilize vertical shaft opening validation and export
- [x] Restore shaft-opening validation for cross-storey size mismatch detection.
- [x] Ensure multi-storey stair/elevator fixtures export at least one `IfcOpeningElement` even when core rectangles are XY-misaligned.

---

## Phase 1 – SBCO Vocabulary Support

### 1-1 Add SBCO namespace and classes to `vocabulary.py`
- [x] Add `SBCO = Namespace("https://www.sbco.or.jp/ont/")` to `topo2ifc/rdf/vocabulary.py`.
- [x] Add `sbco:Space` to `SPACE_CLASSES`.
- [x] Add `sbco:adjacentTo` (if present in SBCO) to `ADJACENT_TO`; otherwise document that `sbco:hasPart` / `sbco:isPartOf` encode containment (not adjacency) and leave adjacency to BOT/Brick.
- [x] Add `sbco:name` to `PROP_NAME`.
- [x] Confirm that `sbco:Equipment` and `sbco:Point` are out-of-scope for the current layout pipeline (they do not produce spaces) and document this in a comment.

### 1-2 Add SBCO fixture and tests
- [x] Create `tests/fixtures/sbco_minimal.ttl` – a minimal Turtle file using only SBCO vocabulary (`sbco:Space`, `sbco:name`, `sbco:hasPart`, `sbco:isPartOf`) to describe a simple `Level` with three spaces.
- [x] Add a test class `TestSBCORDFLoader` in `tests/test_rdf.py` that:
  - loads `sbco_minimal.ttl`,
  - asserts the correct number of spaces are extracted,
  - asserts space names are extracted correctly.

### 1-3 Validate end-to-end with SBCO input
- [x] Run `topo2ifc --input tests/fixtures/sbco_minimal.ttl --output /tmp/sbco_test.ifc` and confirm IFC is produced without errors.
- [x] Add an end-to-end test (or extend `tests/test_end_to_end.py`) for the SBCO fixture.

---

## Phase 2 – Containment Hierarchy Support

### 2-1 Extract level/floor context from RDF
- [x] Parse `sbco:Level` (and `BOT:Storey`) nodes to attach a storey elevation to each contained space.
- [x] Add `StoreySpec` dataclass to `topo2ifc/topology/model.py`.
- [x] Add `extract_storeys()` to `RDFLoader`.
- [x] Add storey vocabulary (`STOREY_CLASSES`, `HAS_SPACE`, `IS_PART_OF_STOREY`, `HAS_STOREY`, `PROP_ELEVATION`, `PROP_LEVEL_NUMBER`, `PROP_STOREY_HEIGHT`) to `vocabulary.py`.
- [x] Store `storey_id` and `storey_elevation` on `SpaceSpec` (new optional fields).
- [x] Add `TestMultiStoreyLoader` tests in `tests/test_rdf.py`.

### 2-2 Multi-storey IFC export
- [x] Extend `IfcExporter` to create one `IfcBuildingStorey` per distinct storey elevation found in the layout.
- [x] Assign each `IfcSpace` to its storey.
- [x] Add `add_storey()` helper to `ifc/ifc_context.py`.
- [x] Create `tests/fixtures/two_storey.ttl` – a two-storey BOT fixture.
- [x] Add `TestMultiStoreyEndToEnd` tests in `tests/test_end_to_end.py`.

---

## Phase 3 – Equipment and Point Pass-through

### 3-1 Extract equipment from SBCO RDF
- [x] Parse `sbco:Equipment` / `sbco:EquipmentExt` nodes and their `sbco:locatedIn` links to spaces.
- [x] Store as a list of `EquipmentSpec` (new dataclass in `topo2ifc/topology/model.py`).

### 3-2 Export equipment as IFC elements
- [x] Map each `EquipmentSpec` to an `IfcBuildingElementProxy` (or appropriate IFC type) placed in its containing space.
- [x] Write `psets.py` property sets for device type and maintenance interval.

### 3-3 Extract and export points
- [x] Parse `sbco:Point` / `sbco:PointExt` nodes linked via `sbco:hasPoint`.
- [x] Represent each point as an `IfcSensor` (or `IfcActuator`) assigned to the parent equipment element.
- [x] Add property sets for `pointType`, `unit`, `hasQuantity`.

---

## Phase 4 – Quality & CI

### 4-1 Improve validation reporting
- [x] Report SBCO constraint violations (e.g., a space missing `sbco:name`) as structured warnings rather than silent defaults.
- [x] Add unit tests for the new warning paths.

### 4-2 Documentation
- [x] Update `README.md` to add an SBCO-vocabulary example and link to the smartbuilding_ontology repository.
- [x] Add a sample SBCO Turtle file under `sample/sbco_example.ttl` that mirrors the example in the smartbuilding_ontology README.
- [x] Add a step-by-step runtime behavior document under `docs/` and link it from `README.md`.
- [x] Expand runtime documentation with a per-solver explanation (`heuristic` / `ortools`) and solver selection guidance.

### 4-5 Align SBCO warning tests with data model name assumption
- [x] Reconsider SBCO missing-name test cases under the premise that the data model assumes a `name` attribute.

### 4-3 CI pipeline
- [x] Add a GitHub Actions workflow (`.github/workflows/ci.yml`) that runs `pytest tests/` on every push and pull request.

### 4-4 Point export performance/placement fixes
- [x] Build and reuse `spaces_by_id` for equipment/point storey resolution to avoid repeated linear scans.
- [x] Derive point placement from parent equipment/storey context so Z is consistent and points do not collapse to a single fixed origin.

## Phase 5 – IFC property enrichment for HVAC integration

### 5-1 Material/thermal metadata on exported building elements
- [x] Review wall/slab/door IFC output and define required material-related properties for HVAC simulators.
- [x] Add configurable material/thermal metadata in `Config` and export those as IFC property sets/material assignments.
- [x] Add end-to-end tests asserting exported IFC contains the new element properties.

---

## Phase 6 – Multi-storey layout algorithm redesign

### 6-1 Formalize floor-wise zoning and vertical-core constraints
- [x] Define a two-stage solve strategy that preserves current single-storey quality while extending to multi-storey: (1) per-floor 2D solve, (2) vertical core alignment solve.
- [x] Introduce explicit `VerticalCoreSpec` / `CirculationSpec` requirements in topology extraction for stairs and elevators.
- [x] Add topology validation rules that enforce stair presence for `storey_count >= 2` and elevator presence for configurable high-rise thresholds.

### 6-2 Implement deterministic stair/elevator placement heuristic
- [x] Add a pre-placement pass that reserves stair/elevator shafts before room packing and keeps reserved cores aligned across floors.
- [x] Implement stair adjacency scoring (near corridor, away from dead-end) and elevator centrality scoring (minimize weighted travel distance to floor spaces).
- [x] Add conflict resolution for multiple cores (e.g., split-core buildings) with fallback to OR-Tools objective penalties.

### 6-3 Extend OR-Tools model for stacked-floor optimization
- [x] Add decision variables tying core XY positions across storeys (stacking constraints) while keeping existing non-overlap/adjacency constraints per floor.
- [x] Add objective terms for vertical circulation efficiency (stairs path length, elevator service radius, queue-risk proxy via served area).
- [x] Keep backward compatibility by gating all new terms behind `SolverConfig.multi_storey_mode` and ensuring single-storey objective behavior is unchanged.

### 6-4 Geometry and IFC integration for vertical circulation
- [x] Extend geometry generation to create aligned openings/voids for stair and elevator shafts through slabs.
- [x] Export stairs (`IfcStair`) and elevators (`IfcTransportElement` or proxy fallback) tied to corresponding `IfcBuildingStorey` relations.
- [x] Add validation ensuring shaft solids and slab openings remain consistent across storeys.

### 6-5 Verification, fixtures, and rollout safety
- [x] Add fixtures for `2-storey-with-stair`, `6-storey-with-elevator`, and `multi-core-highrise` scenarios.
- [x] Add regression tests proving existing single-storey layouts are unchanged (golden bbox/similarity checks).
- [x] Add performance benchmarks and acceptance criteria (solve time, overlap violations, circulation coverage) and document rollout gates.

## Phase 7 – Stair core auto-completion

### 7-1 Auto-supplement stair room when missing in multi-storey topology
- [x] Add a regression test that verifies missing stair room/core in multi-storey input is automatically supplemented.
- [x] Implement CLI pre-validation supplementation that injects stair-core `SpaceSpec`/`VerticalCoreSpec` entries when none exist.

### 7-2 Fix CLI multi-storey regression and sample consistency
- [x] Add regression tests for CLI default multi-storey output and optional single-storey mode behavior.
- [x] Fix CLI pipeline so single-storey filtering is applied only when explicitly enabled.
- [x] Refine stair auto-supplement targets to avoid adding stairs for storeys without extracted spaces.
- [x] Fix `sample/sample.ttl` storey/room references so multi-storey sample data is internally consistent.

### 7-3 Multi-storey stacked layout consistency and stair visibility
- [x] Add regression tests proving multi-storey CLI output includes stair elements for auto-supplemented cores.
- [x] Enable multi-storey solver/export behavior automatically when effective storey count is 2+.
- [x] Make heuristic solver solve storeys floor-wise and stack them in shared XY coordinates.
- [x] Allow layout overlap validation across different storeys while preserving same-storey overlap checks.

### 7-4 Resolve interior voids and missing exterior walls in stacked output
- [x] Ensure wall extraction runs per storey elevation so exterior envelopes are formed for each floor.
- [x] Prevent sparse small-floor compact packing from creating avoidable interior voids.
- [x] Add regression tests for per-storey wall assignment and sparse three-room shelf layout.

### 7-5 Align slab/roof footprint and eliminate slab area padding
- [x] Export slab footprints as true polygon profiles (not bounding rectangles).
- [x] Export roof footprints from the same slab polygons so slab/roof size matches.
- [x] Remove slab `envelope` fallback and emit per-component slabs for disconnected same-floor footprints.
- [x] Add regression tests for slab area preservation and roof/slab footprint area consistency.

### 7-6 Rectangularize slab footprint while keeping roof/slab consistency
- [x] Rectangularize per-storey slab footprints using minimal enclosing rectangles.
- [x] Keep roof generation strictly tied to the same slab polygons.
- [x] Update/extend tests to verify rectangular slab behavior and roof/slab footprint consistency.

### 7-7 Reduce sparse-layout voids while preserving roof/slab match
- [x] Improve sparse layout placement so preplaced cores do not create a large empty bottom band.
- [x] Add regression tests for sparse core layout fill ratio and roof/slab profile-coordinate matching.

### 7-8 Treat stairs as spaces and improve layout aspect ratio
- [x] Stop exporting stair spaces as `IfcStair`; represent them via `IfcSpace` only.
- [x] Improve sparse/disconnected layout packing to avoid highly elongated floor plates.
- [x] Update vertical-circulation and CLI tests for the new stair representation.

### 7-9 Keep stair rooms on slabs and reduce residual sparse voids
- [x] Restrict slab shaft openings to elevator cores so stair rooms remain on slabs.
- [x] Rebalance sparse grid candidate scoring to prioritize high fill ratio while capping aspect ratio.
- [x] Update regression tests for stair-only fixtures and sparse layout fill improvements.

### 7-10 Reduce slab voids and align roof dimensions
- [x] Avoid excessive slab padding by emitting footprint components and falling back from rectangularization when fill is poor.
- [x] Align roof thickness with slab thickness to avoid ceiling/slab size mismatch.
- [x] Add regression tests for slab void reduction and roof/slab thickness consistency.

### 7-11 Normalize slab area across storeys
- [x] Normalize multi-storey slab footprints to a common building footprint so slab areas match per floor.
- [x] Add regression tests to verify equal slab footprint area across storeys.

---

## Phase 8 – Slab tight per-storey footprint (void elimination)

### 8-1 Replace cross-storey slab normalization with per-storey tight footprint
- [x] Remove the multi-storey footprint normalization branch in `topo2ifc/geometry/slabs.py` so each storey's slab follows its own room union (rectangularized only when fill ratio ≥ 0.9).
- [x] Update unit test to assert per-storey slabs differ in area when room layouts differ (`tests/test_geometry_slabs.py::test_extract_slabs_uses_tight_per_storey_footprint`).
- [x] Replace the equal-area multi-storey end-to-end test with a per-storey-room-union coverage assertion (`tests/test_end_to_end.py::TestMultiStoreyEndToEnd::test_two_storey_slab_areas_match_per_storey_room_union`).
- [x] Fix `sample/sample.ttl` storey/room references so multi-storey sample data is internally consistent (3F with Room301-303, was 4F with dangling references).

### 8-2 Lock per-storey-tight slab behavior via CLI regression test
- [x] Add CLI-level regression test asserting each storey slab area is bounded (no excessive padding) and slab areas differ across storeys with different room counts (`tests/test_end_to_end.py::TestCliPipeline::test_cli_per_storey_slab_no_excessive_padding`).

### 8-3 Optional stair shaft openings (CLI flag)
- [x] Add `SolverConfig.open_stair_shafts: bool = False` so stair cores can optionally cut shaft openings through slabs (default off keeps existing behavior).
- [x] Extend exporter so when the flag is on, stair cores produce both `IfcStair` elements and slab `IfcOpeningElement` voids alongside elevators.
- [x] Add CLI flag `--open-stair-shafts` and wire it to `SolverConfig.open_stair_shafts`.
- [x] Add regression test asserting `--open-stair-shafts` produces ≥1 `IfcStair` and ≥1 `IfcOpeningElement` (`tests/test_end_to_end.py::TestCliPipeline::test_cli_open_stair_shafts_emits_stair_and_openings`).

### 8-4 Fix door extraction for shared rectangle edges
- [x] Replace buffered-boundary intersection in `geometry/doors.py::_find_door_position` with direct boundary intersection (the buffered version reduced shared edges to corner points, suppressing every door for axis-aligned rectangles).
- [x] Enrich `sample/sample.ttl` with `bot:adjacentElement` + `topo:connectedTo` declarations for representative room pairs.
- [x] Add CLI regression test asserting at least one `IfcDoor` is produced for `minimal.ttl` (`tests/test_end_to_end.py::TestCliPipeline::test_cli_emits_doors_for_connected_pairs`).

### 8-5 Document stair representation gating
- [x] Update `AGENTS.md` operating principles to record the `IfcStair` vs `IfcSpace` rule (default IfcSpace; IfcStair only with `open_stair_shafts=True`), resolving the PLANS 6-4 / 7-8 contradiction.
