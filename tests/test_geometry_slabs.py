from shapely.geometry import box

from topo2ifc.geometry.slabs import extract_slabs


def test_extract_slabs_preserves_area_for_disconnected_components():
    polygons = {
        "a": box(0.0, 0.0, 2.0, 2.0),
        "b": box(3.0, 0.0, 5.0, 2.0),
    }
    slabs = extract_slabs(polygons, space_elevations={"a": 0.0, "b": 0.0})

    assert len(slabs) == 1
    slab_area = sum(s.polygon.area for s in slabs)
    room_area = sum(p.area for p in polygons.values())
    assert slab_area >= room_area
    # Rotated rectangle has 4 edges (+ closing point).
    assert len(list(slabs[0].polygon.exterior.coords)) == 5


def test_extract_slabs_groups_by_elevation():
    polygons = {
        "l1": box(0.0, 0.0, 2.0, 2.0),
        "l2": box(0.0, 0.0, 2.0, 2.0),
    }
    slabs = extract_slabs(polygons, space_elevations={"l1": 0.0, "l2": 3.0})

    assert {s.elevation for s in slabs} == {0.0, 3.0}
