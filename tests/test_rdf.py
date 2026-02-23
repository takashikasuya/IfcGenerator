"""Tests for the RDF loader."""

from pathlib import Path

import pytest

from topo2ifc.cli import _apply_single_storey_mode, _auto_supplement_stair_cores
from topo2ifc.rdf.loader import RDFLoader
from topo2ifc.topology.model import SpaceCategory

FIXTURES = Path(__file__).parent / "fixtures"
SAMPLE_DIR = Path(__file__).parent.parent / "sample"


class TestRDFLoader:
    def test_load_parses_graph(self):
        loader = RDFLoader(FIXTURES / "minimal.ttl")
        g = loader.load()
        assert len(g) > 0

    def test_extract_spaces(self):
        loader = RDFLoader(FIXTURES / "minimal.ttl")
        g = loader.load()
        spaces = loader.extract_spaces(g)
        assert len(spaces) == 4

    def test_space_attributes(self):
        loader = RDFLoader(FIXTURES / "minimal.ttl")
        g = loader.load()
        spaces = loader.extract_spaces(g)
        by_name = {s.name: s for s in spaces}
        assert "Room A" in by_name
        room_a = by_name["Room A"]
        assert room_a.area_target == pytest.approx(20.0)
        assert room_a.area_min == pytest.approx(15.0)
        assert room_a.height == pytest.approx(2.8)

    def test_space_category(self):
        loader = RDFLoader(FIXTURES / "minimal.ttl")
        g = loader.load()
        spaces = loader.extract_spaces(g)
        corridor = next(s for s in spaces if s.name == "Corridor")
        assert corridor.space_category == SpaceCategory.CORRIDOR

    def test_extract_adjacencies(self):
        loader = RDFLoader(FIXTURES / "minimal.ttl")
        g = loader.load()
        adjacencies = loader.extract_adjacencies(g)
        assert len(adjacencies) == 3

    def test_extract_connections(self):
        loader = RDFLoader(FIXTURES / "minimal.ttl")
        g = loader.load()
        connections = loader.extract_connections(g)
        assert len(connections) == 3

    def test_missing_file_raises(self):
        loader = RDFLoader("/nonexistent/path.ttl")
        with pytest.raises(FileNotFoundError):
            loader.load()

    def test_no_spaces_raises(self, tmp_path):
        empty_ttl = tmp_path / "empty.ttl"
        empty_ttl.write_text("@prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .\n")
        loader = RDFLoader(empty_ttl)
        g = loader.load()
        with pytest.raises(ValueError, match="No Space nodes"):
            loader.extract_spaces(g)


class TestSBCORDFLoader:
    """Tests for SBCO-vocabulary input (https://github.com/takashikasuya/smartbuiding_ontology)."""

    def test_load_sbco_fixture(self):
        loader = RDFLoader(FIXTURES / "sbco_minimal.ttl")
        g = loader.load()
        assert len(g) > 0

    def test_extract_spaces_sbco(self):
        loader = RDFLoader(FIXTURES / "sbco_minimal.ttl")
        g = loader.load()
        spaces = loader.extract_spaces(g)
        assert len(spaces) == 3

    def test_sbco_space_names(self):
        loader = RDFLoader(FIXTURES / "sbco_minimal.ttl")
        g = loader.load()
        spaces = loader.extract_spaces(g)
        names = {s.name for s in spaces}
        assert "Office Area" in names
        assert "Meeting Room" in names
        assert "Corridor" in names

    def test_sbco_space_area(self):
        loader = RDFLoader(FIXTURES / "sbco_minimal.ttl")
        g = loader.load()
        spaces = loader.extract_spaces(g)
        by_name = {s.name: s for s in spaces}
        assert by_name["Office Area"].area_target == pytest.approx(30.0)
        assert by_name["Meeting Room"].area_min == pytest.approx(12.0)

    def test_sbco_adjacencies(self):
        loader = RDFLoader(FIXTURES / "sbco_minimal.ttl")
        g = loader.load()
        adjacencies = loader.extract_adjacencies(g)
        assert len(adjacencies) == 2


class TestMultiStoreyLoader:
    """Tests for storey extraction and storey membership on spaces."""

    def test_extract_storeys(self):
        loader = RDFLoader(FIXTURES / "two_storey.ttl")
        g = loader.load()
        storeys = loader.extract_storeys(g)
        assert len(storeys) == 2

    def test_storey_elevations(self):
        loader = RDFLoader(FIXTURES / "two_storey.ttl")
        g = loader.load()
        storeys = loader.extract_storeys(g)
        elevations = {round(s.elevation, 1) for s in storeys}
        assert 0.0 in elevations
        assert 3.0 in elevations

    def test_storey_order(self):
        """Storeys should be sorted by elevation."""
        loader = RDFLoader(FIXTURES / "two_storey.ttl")
        g = loader.load()
        storeys = loader.extract_storeys(g)
        elev = [s.elevation for s in storeys]
        assert elev == sorted(elev)

    def test_storey_level_number(self):
        loader = RDFLoader(FIXTURES / "two_storey.ttl")
        g = loader.load()
        storeys = loader.extract_storeys(g)
        indices = {s.index for s in storeys if s.index is not None}
        assert 1 in indices
        assert 2 in indices

    def test_spaces_have_storey_id(self):
        loader = RDFLoader(FIXTURES / "two_storey.ttl")
        g = loader.load()
        spaces = loader.extract_spaces(g)
        assert all(s.storey_id is not None for s in spaces)

    def test_spaces_have_storey_elevation(self):
        loader = RDFLoader(FIXTURES / "two_storey.ttl")
        g = loader.load()
        spaces = loader.extract_spaces(g)
        elevations = {round(s.storey_elevation, 1) for s in spaces if s.storey_elevation is not None}
        assert 0.0 in elevations
        assert 3.0 in elevations

    def test_1f_space_count(self):
        loader = RDFLoader(FIXTURES / "two_storey.ttl")
        g = loader.load()
        spaces = loader.extract_spaces(g)
        storeys = loader.extract_storeys(g)
        storey_1f = next(s for s in storeys if round(s.elevation, 1) == 0.0)
        spaces_1f = [sp for sp in spaces if sp.storey_id == storey_1f.storey_id]
        assert len(spaces_1f) == 3

    def test_2f_space_count(self):
        loader = RDFLoader(FIXTURES / "two_storey.ttl")
        g = loader.load()
        spaces = loader.extract_spaces(g)
        storeys = loader.extract_storeys(g)
        storey_2f = next(s for s in storeys if round(s.elevation, 1) == 3.0)
        spaces_2f = [sp for sp in spaces if sp.storey_id == storey_2f.storey_id]
        assert len(spaces_2f) == 2


class TestSBCOEquipmentLoader:
    """Tests for extracting sbco:Equipment entities and locatedIn links."""

    def test_extract_equipment_count(self):
        loader = RDFLoader(FIXTURES / "sbco_equipment.ttl")
        g = loader.load()
        equipment = loader.extract_equipment(g)
        assert len(equipment) == 2

    def test_extract_equipment_space_links(self):
        loader = RDFLoader(FIXTURES / "sbco_equipment.ttl")
        g = loader.load()
        equipment = loader.extract_equipment(g)
        by_name = {e.name: e for e in equipment}

        assert by_name["AHU-01"].space_id == "urn:sbco:space:office"
        assert by_name["VAV-01"].space_id == "urn:sbco:space:meeting"

    def test_extract_equipment_class_type(self):
        loader = RDFLoader(FIXTURES / "sbco_equipment.ttl")
        g = loader.load()
        equipment = loader.extract_equipment(g)
        kinds = {e.equipment_class for e in equipment}
        assert "Equipment" in kinds
        assert "EquipmentExt" in kinds

    def test_extract_equipment_metadata(self):
        loader = RDFLoader(FIXTURES / "sbco_equipment.ttl")
        g = loader.load()
        equipment = loader.extract_equipment(g)
        by_name = {e.name: e for e in equipment}

        assert by_name["AHU-01"].device_type == "AHU"
        assert by_name["AHU-01"].maintenance_interval == "P6M"
        assert by_name["VAV-01"].device_type == "VAV"
        assert by_name["VAV-01"].maintenance_interval == "P12M"


class TestSBCOPointLoader:
    """Tests for extracting sbco:Point entities linked from equipment."""

    def test_extract_point_count(self):
        loader = RDFLoader(FIXTURES / "sbco_equipment.ttl")
        g = loader.load()
        points = loader.extract_points(g)
        assert len(points) == 2

    def test_extract_point_parent_equipment_links(self):
        loader = RDFLoader(FIXTURES / "sbco_equipment.ttl")
        g = loader.load()
        points = loader.extract_points(g)
        by_name = {p.name: p for p in points}

        assert by_name["Temp-01"].equipment_id == "urn:sbco:eq:ahu-01"
        assert by_name["Cmd-01"].equipment_id == "urn:sbco:eq:vav-01"

    def test_extract_point_metadata(self):
        loader = RDFLoader(FIXTURES / "sbco_equipment.ttl")
        g = loader.load()
        points = loader.extract_points(g)
        by_name = {p.name: p for p in points}

        assert by_name["Temp-01"].point_type == "temperature"
        assert by_name["Temp-01"].unit == "degC"
        assert by_name["Temp-01"].has_quantity == "Temperature"
        assert by_name["Cmd-01"].point_class == "PointExt"


class TestSingleStoreyMode:
    def test_keeps_only_lowest_storey_spaces(self):
        loader = RDFLoader(FIXTURES / "two_storey.ttl")
        g = loader.load()
        spaces = loader.extract_spaces(g)
        adj = loader.extract_adjacencies(g)
        conn = loader.extract_connections(g)

        kept_spaces, kept_adj, kept_conn = _apply_single_storey_mode(spaces, adj, conn)

        assert len(kept_spaces) == 3
        assert all((s.storey_elevation or 0.0) == pytest.approx(0.0) for s in kept_spaces)
        assert len({s.storey_id for s in kept_spaces if s.storey_id}) == 1
        assert all(e.space_a in {s.space_id for s in kept_spaces} and e.space_b in {s.space_id for s in kept_spaces} for e in kept_adj)
        assert all(e.space_a in {s.space_id for s in kept_spaces} and e.space_b in {s.space_id for s in kept_spaces} for e in kept_conn)


class TestAutoSupplementStairCores:
    def test_adds_stair_spaces_and_cores_for_multi_storey_when_missing(self):
        loader = RDFLoader(FIXTURES / "two_storey.ttl")
        g = loader.load()
        spaces = loader.extract_spaces(g)
        storeys = loader.extract_storeys(g)

        augmented_spaces, augmented_cores = _auto_supplement_stair_cores(
            spaces,
            vertical_cores=[],
            storeys=storeys,
        )

        stair_spaces = [s for s in augmented_spaces if "stair" in f"{s.space_id} {s.name}".lower()]
        assert len(stair_spaces) == 2
        assert all(s.category == "core" for s in stair_spaces)
        assert {s.storey_id for s in stair_spaces} == {storeys[0].storey_id, storeys[1].storey_id}

        stair_cores = [c for c in augmented_cores if c.core_type == "stair"]
        assert len(stair_cores) == 2
        assert all(c.space_id for c in stair_cores)

    def test_keeps_existing_stair_cores_unchanged(self):
        loader = RDFLoader(FIXTURES / "two_storey_with_stair.ttl")
        g = loader.load()
        spaces = loader.extract_spaces(g)
        storeys = loader.extract_storeys(g)
        vertical_cores = loader.extract_vertical_cores(g)

        augmented_spaces, augmented_cores = _auto_supplement_stair_cores(
            spaces,
            vertical_cores=vertical_cores,
            storeys=storeys,
        )

        assert len(augmented_spaces) == len(spaces)
        assert len(augmented_cores) == len(vertical_cores)

    def test_ignores_storey_without_extracted_spaces(self, tmp_path):
        ttl_path = tmp_path / "dangling_storey.ttl"
        ttl_path.write_text(
            "@prefix sbco: <https://www.sbco.or.jp/ont/> .\n"
            "@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .\n"
            "@prefix ex: <urn:test:> .\n"
            "ex:l1 a sbco:Level ; sbco:elevation \"0.0\"^^xsd:float ; sbco:hasPart ex:r1 .\n"
            "ex:l2 a sbco:Level ; sbco:elevation \"3.0\"^^xsd:float ; sbco:hasPart ex:r2 .\n"
            "ex:l3 a sbco:Level ; sbco:elevation \"6.0\"^^xsd:float ; sbco:hasPart ex:missing_room .\n"
            "ex:r1 a sbco:Room ; sbco:name \"Room 1\" .\n"
            "ex:r2 a sbco:Room ; sbco:name \"Room 2\" .\n"
        )

        loader = RDFLoader(ttl_path)
        g = loader.load()
        spaces = loader.extract_spaces(g)
        storeys = loader.extract_storeys(g)

        augmented_spaces, augmented_cores = _auto_supplement_stair_cores(
            spaces,
            vertical_cores=[],
            storeys=storeys,
        )

        stair_spaces = [s for s in augmented_spaces if "auto stair" in s.name.lower()]
        assert len(stair_spaces) == 2
        assert {s.storey_elevation for s in stair_spaces} == {0.0, 3.0}
        assert len([c for c in augmented_cores if c.core_type == "stair"]) == 2


class TestSBCOConstraintWarnings:
    def test_warns_when_sbco_space_name_missing(self):
        loader = RDFLoader(FIXTURES / "sbco_missing_name.ttl")
        g = loader.load()
        spaces = loader.extract_spaces(g)

        assert len(spaces) == 2

        warnings = loader.get_warnings()
        assert len(warnings) == 1
        warning = warnings[0]
        assert warning["code"] == "sbco.space.missing_name"
        assert warning["severity"] == "warning"
        assert warning["entity_id"] == "urn:test:space_unnamed"
        assert warning["predicate"] == "https://www.sbco.or.jp/ont/name"

    def test_does_not_warn_when_label_present_but_sbco_name_missing(self, tmp_path):
        # The data model assumes a canonical `name` attribute. In the current
        # loader implementation, rdfs:label is accepted as a name fallback,
        # therefore a warning should not be emitted for this case.
        ttl_path = tmp_path / "sbco_missing_sbco_name_but_has_label.ttl"
        ttl_path.write_text(
            "@prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .\n"
            "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n"
            "@prefix sbco: <https://www.sbco.or.jp/ont/> .\n"
            "<urn:test:space_with_name> a sbco:Space ;\n"
            '    sbco:name "Named space" .\n'
            "<urn:test:space_label_only> a sbco:Space ;\n"
            '    rdfs:label "Label only space" .\n'
        )

        loader = RDFLoader(ttl_path)
        g = loader.load()
        spaces = loader.extract_spaces(g)

        # Both spaces should be extracted as Space entities.
        assert len(spaces) == 2

        warnings = loader.get_warnings()
        assert warnings == []
    def test_no_warning_when_sbco_space_name_present(self):
        loader = RDFLoader(FIXTURES / "sbco_minimal.ttl")
        g = loader.load()
        loader.extract_spaces(g)
        assert loader.get_warnings() == []


class TestSBCOSampleFile:
    """Smoke test for sample/sbco_example.ttl documented in README."""

    def test_sample_sbco_example_extracts_spaces(self):
        loader = RDFLoader(SAMPLE_DIR / "sbco_example.ttl")
        g = loader.load()
        spaces = loader.extract_spaces(g)

        assert len(spaces) == 2
        assert {s.name for s in spaces} == {"Office Area", "Meeting Room"}


class TestVerticalCirculationLoader:
    def test_extracts_circulation_and_vertical_core_specs(self, tmp_path):
        ttl_path = tmp_path / "vertical_circulation.ttl"
        ttl_path.write_text(
            "@prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .\n"
            "@prefix sbco: <https://www.sbco.or.jp/ont/> .\n"
            "@prefix ex: <urn:test:> .\n"
            "ex:level1 a sbco:Level ; sbco:levelNumber 1 .\n"
            "ex:space1 a sbco:Space ; sbco:name \"Level 1 Core\" ; sbco:isPartOf ex:level1 .\n"
            "ex:stair1 a sbco:Stair ; sbco:name \"Main Stair\" ; sbco:locatedIn ex:space1 .\n"
            "ex:elevator1 a sbco:Elevator ; sbco:name \"Main Elevator\" ; sbco:locatedIn ex:space1 .\n"
        )

        loader = RDFLoader(ttl_path)
        g = loader.load()

        circulation = loader.extract_circulation(g)
        cores = loader.extract_vertical_cores(g)

        assert {c.circulation_type for c in circulation} == {"stair", "elevator"}
        assert len(cores) == 2
        assert {c.core_type for c in cores} == {"stair", "elevator"}
        assert all(core.space_id == "urn:test:space1" for core in cores)

    def test_multi_storey_vertical_circulation_fixtures_are_loadable(self):
        two_storey = RDFLoader(FIXTURES / "two_storey_with_stair.ttl")
        g1 = two_storey.load()
        six_storey = RDFLoader(FIXTURES / "six_storey_with_elevator.ttl")
        g2 = six_storey.load()
        multi_core = RDFLoader(FIXTURES / "multi_core_highrise.ttl")
        g3 = multi_core.load()

        assert len(two_storey.extract_storeys(g1)) == 2
        assert len(six_storey.extract_storeys(g2)) == 6
        assert len(multi_core.extract_storeys(g3)) == 6
        assert any(c.core_type == "stair" for c in two_storey.extract_vertical_cores(g1))
        assert any(c.core_type == "elevator" for c in six_storey.extract_vertical_cores(g2))
