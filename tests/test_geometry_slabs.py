from shapely.geometry import box

from topo2ifc.geometry.slabs import extract_slabs


def test_extract_slabs_preserves_area_for_disconnected_components():
    polygons = {
        "a": box(0.0, 0.0, 2.0, 2.0),
        "b": box(3.0, 0.0, 5.0, 2.0),
    }
    slabs = extract_slabs(polygons, space_elevations={"a": 0.0, "b": 0.0})

    assert len(slabs) == 2
    slab_area = sum(s.polygon.area for s in slabs)
    room_area = sum(p.area for p in polygons.values())
    assert slab_area == room_area
    assert all(len(list(s.polygon.exterior.coords)) == 5 for s in slabs)


def test_extract_slabs_avoids_low_fill_rectangularization():
    polygons = {
        "a": box(0.0, 0.0, 2.0, 2.0),
        "b": box(2.0, 0.0, 4.0, 1.0),
    }
    slabs = extract_slabs(polygons, space_elevations={"a": 0.0, "b": 0.0})

    assert len(slabs) == 1
    room_area = sum(p.area for p in polygons.values())
    # If this were rectangularized, area would be 8.0; expected fallback keeps 6.0.
    assert slabs[0].polygon.area == room_area


def test_extract_slabs_groups_by_elevation():
    polygons = {
        "l1": box(0.0, 0.0, 2.0, 2.0),
        "l2": box(0.0, 0.0, 2.0, 2.0),
    }
    slabs = extract_slabs(polygons, space_elevations={"l1": 0.0, "l2": 3.0})

    assert {s.elevation for s in slabs} == {0.0, 3.0}
