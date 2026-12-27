"""Clip OSM roads and waters to the atlas boundary and pack one-degree map tiles."""
from collections import Counter, defaultdict
import json
import math
import os

import osmium
from shapely import set_precision
from shapely.geometry import LineString, Polygon, box, mapping, shape
from shapely.ops import unary_union
from shapely.validation import make_valid

from build_data import DATA, INPUT, write

ROADS = {"motorway", "trunk", "primary", "secondary", "tertiary",
         "motorway_link", "trunk_link", "primary_link", "secondary_link", "tertiary_link", "unclassified"}
WATER = {"river", "canal", "stream"}
LAKES = {"lake", "reservoir", "lagoon", "pond"}
AREA_FACTORY = osmium.geom.GeoJSONFactory()


def rounded(coordinates):
    if isinstance(coordinates, (tuple, list)):
        return [rounded(value) for value in coordinates]
    return round(coordinates, 5)


class Extract(osmium.SimpleHandler):
    def __init__(self, country):
        super().__init__()
        self.country = country
        self.tiles = defaultdict(list)
        self.seen = set()
        self.seen_lake_relations = set()
        self.major_lakes = []
        self.count = Counter()
        self.bbox = country.bounds

    def add(self, geometry, layer, props):
        west, south, east, north = geometry.bounds
        minx, miny, maxx, maxy = self.bbox
        if east < minx or west > maxx or north < miny or south > maxy:
            return False
        if not geometry.is_valid:
            geometry = make_valid(geometry)
        if not self.country.covers(geometry):
            geometry = geometry.intersection(self.country)
        if geometry.is_empty:
            return False
        if layer == "lakes" and geometry.area >= .002:
            self.major_lakes.append((geometry, props))
        geometry = geometry.simplify(.00025, preserve_topology=True)
        dimensions = {"rivers": {"LineString", "MultiLineString"},
                      "roads": {"LineString", "MultiLineString"},
                      "lakes": {"Polygon", "MultiPolygon"}}
        added = False
        west, south, east, north = geometry.bounds
        for x in range(math.floor(west), math.floor(east) + 1):
            for y in range(math.floor(south), math.floor(north) + 1):
                bounds = box(x, y, x + 1, y + 1)
                segment = geometry if bounds.covers(geometry) else geometry.intersection(bounds)
                chunks = list(segment.geoms) if segment.geom_type == "GeometryCollection" else [segment]
                for part in chunks:
                    if layer == "lakes" and "url" in props and part.geom_type in dimensions[layer]:
                        part = set_precision(part, .00001)
                    if part.is_empty or part.geom_type not in dimensions[layer]:
                        continue
                    coordinates = mapping(part)["coordinates"]
                    self.tiles[layer, x, y].append({
                        "type": "Feature", "properties": props,
                        "geometry": {"type": part.geom_type, "coordinates": rounded(coordinates)}
                    })
                    added = True
        return added

    def way(self, way):
        tags = way.tags
        road = tags.get("highway")
        water = tags.get("waterway")
        lake = tags.get("water")
        if road in ROADS:
            layer, category, min_nodes = "roads", road, 2
        elif water in WATER:
            layer, category, min_nodes = "rivers", water, 2
        elif lake in LAKES or tags.get("landuse") == "reservoir":
            layer, category, min_nodes = "lakes", lake or "reservoir", 4
        else:
            return
        if way.id in self.seen or len(way.nodes) < min_nodes:
            return
        points = [(node.lon, node.lat) for node in way.nodes if node.location.valid()]
        if len(points) < min_nodes or (layer == "lakes" and points[0] != points[-1]):
            return
        geometry = Polygon(points) if layer == "lakes" else LineString(points)
        props = {"category": category}
        name = tags.get("name:ar") or tags.get("name")
        if name:
            props["name"] = name
        if self.add(geometry, layer, props):
            self.seen.add(way.id)
            self.count[layer] += 1

    def area(self, area):
        if area.from_way() or area.orig_id() in self.seen_lake_relations:
            return
        tags = area.tags
        category = tags.get("water")
        if category not in LAKES and tags.get("landuse") != "reservoir":
            return
        geometry = shape(json.loads(AREA_FACTORY.create_multipolygon(area)))
        relation_id = area.orig_id()
        props = {"category": category if category in LAKES else "reservoir",
                 "url": f"https://www.openstreetmap.org/relation/{relation_id}",
                 "source": "مساهمو OpenStreetMap · ODbL"}
        name = tags.get("name:ar") or tags.get("name")
        if name:
            props["name"] = name
        if self.add(geometry, "lakes", props):
            self.seen_lake_relations.add(relation_id)
            self.count["lakes"] += 1


def write_overview_lakes(lakes):
    overview = json.loads((DATA / "lakes.json").read_text(encoding="utf-8"))
    existing = unary_union([shape(row["geometry"]) for row in overview["features"]])
    features = []
    for geometry, props in sorted(lakes, key=lambda row: -row[0].area):
        if geometry.intersection(existing).area >= geometry.area / 2:
            continue
        simplified = geometry.simplify(.001, preserve_topology=True)
        parts = list(simplified.geoms) if simplified.geom_type == "GeometryCollection" else [simplified]
        for part in parts:
            if part.geom_type in {"Polygon", "MultiPolygon"}:
                part = set_precision(part, .00001)
                if not part.is_empty:
                    coordinates = rounded(mapping(part)["coordinates"])
                    features.append({"type": "Feature", "properties": props,
                                     "geometry": {"type": part.geom_type, "coordinates": coordinates}})
        existing = existing.union(geometry)
    write("osm/lakes-overview.json", {"type": "FeatureCollection", "features": features})


def main():
    country = json.loads((DATA / "adm0.json").read_text(encoding="utf-8"))
    clip = unary_union([make_valid(shape(row["geometry"])) for row in country["features"]])
    processor = Extract(clip)
    os.chdir(INPUT)
    for name in ("syria-latest.osm.pbf", "neighbour-latest.osm.pbf"):
        with osmium.io.Reader(name) as reader:
            print(name, reader.header().get("osmosis_replication_timestamp"), flush=True)
        processor.apply_file(name, locations=True)
        print(dict(processor.count), flush=True)
    (DATA / "osm").mkdir(exist_ok=True)
    manifest = defaultdict(list)
    for (layer, x, y), features in sorted(processor.tiles.items()):
        tile = f"{layer}-{x}-{y}"
        write(f"osm/{tile}.json", {"type": "FeatureCollection", "features": features})
        manifest[layer].append([x, y, tile])
    write("osm/manifest.json", manifest)
    write_overview_lakes(processor.major_lakes)
    print(len(processor.tiles), "tiles", flush=True)


if __name__ == "__main__":
    main()
