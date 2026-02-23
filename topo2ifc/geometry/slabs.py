"""Slab (floor) geometry utilities.

v0.1: One IfcSlab per space (or one for the entire storey).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from shapely.geometry import Polygon
from shapely.ops import unary_union

_MIN_RECT_FILL_RATIO = 0.9


@dataclass
class SlabSpec:
    """Specification for a single floor slab."""

    space_id: str  # owning space (or "__floor__" for storey-wide slab)
    polygon: Polygon
    elevation: float = 0.0
    thickness: float = 0.15


def extract_slabs(
    polygons: dict[str, Polygon],
    elevation: float = 0.0,
    slab_thickness: float = 0.15,
    space_elevations: Optional[dict[str, float]] = None,
) -> list[SlabSpec]:
    """Return slab footprints per elevation group.

    For each connected footprint component, prefer a rectangularized footprint
    (minimum rotated rectangle) when it has good fill efficiency. If the
    rectangularization introduces too much void area, keep the original
    component polygon.
    """
    space_elevations = space_elevations or {}
    grouped: dict[float, list[Polygon]] = {}
    for sid, poly in polygons.items():
        elev = round(space_elevations.get(sid, elevation), 3)
        grouped.setdefault(elev, []).append(poly)

    def _select_component_polygon(component):
        slab_poly = component.minimum_rotated_rectangle
        if not isinstance(slab_poly, Polygon):
            slab_poly = component.envelope
        rect_area = float(slab_poly.area)
        comp_area = float(component.area)
        fill_ratio = comp_area / rect_area if rect_area > 1e-9 else 1.0
        if fill_ratio < _MIN_RECT_FILL_RATIO and isinstance(component, Polygon):
            slab_poly = component
        return slab_poly

    slabs: list[SlabSpec] = []
    merged_by_elev: dict[float, object] = {}
    for elev, polys in grouped.items():
        merged = unary_union(polys)
        if merged.is_empty:
            continue
        merged_by_elev[elev] = merged

    # For multi-storey outputs, normalize all floors to a common footprint so
    # slab areas remain consistent across storeys.
    if len(merged_by_elev) >= 2:
        common = unary_union(list(merged_by_elev.values()))
        common_components = list(getattr(common, "geoms", [common]))
        normalized_polys = [
            _select_component_polygon(component)
            for component in common_components
            if not component.is_empty
        ]
        for elev in sorted(merged_by_elev):
            for idx, slab_poly in enumerate(normalized_polys):
                slabs.append(
                    SlabSpec(
                        space_id=f"__floor__{elev:.3f}_{idx}",
                        polygon=slab_poly,
                        elevation=elev,
                        thickness=slab_thickness,
                    )
                )
        return slabs

    for elev, merged in merged_by_elev.items():
        components = list(getattr(merged, "geoms", [merged]))
        for idx, component in enumerate(components):
            if component.is_empty:
                continue
            slab_poly = _select_component_polygon(component)
            slabs.append(
                SlabSpec(
                    space_id=f"__floor__{elev:.3f}_{idx}",
                    polygon=slab_poly,
                    elevation=elev,
                    thickness=slab_thickness,
                )
            )
    return slabs


def merge_slabs(slabs: list[SlabSpec]) -> SlabSpec | None:
    """Merge all per-space slabs into a single storey slab."""
    if not slabs:
        return None
    from shapely.ops import unary_union

    merged = unary_union([s.polygon for s in slabs])
    elevation = slabs[0].elevation
    thickness = slabs[0].thickness
    return SlabSpec(
        space_id="__floor__",
        polygon=merged,
        elevation=elevation,
        thickness=thickness,
    )
