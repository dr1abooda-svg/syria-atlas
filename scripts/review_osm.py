"""Extract source evidence for the settlement candidates in the Jihat snapshot."""
from collections import Counter
import json
import os
import zipfile

import osmium

from build_data import INPUT


class PlaceEvidence(osmium.SimpleHandler):
    def __init__(self, candidates):
        super().__init__()
        self.candidates = candidates
        self.evidence = {}

    def capture(self, item, category, coordinates):
        key = f"{category}/{item.id}"
        if key not in self.candidates or not coordinates:
            return
        tags = item.tags
        if tags.get("place") not in {"city", "town", "village", "hamlet", "isolated_dwelling",
                                    "suburb", "quarter", "neighbourhood", "locality"}:
            return
        self.evidence[key] = {
            "name": tags.get("name", ""),
            "ar": tags.get("name:ar", ""),
            "en": tags.get("name:en", ""),
            "place": tags["place"],
            "abandoned": tags.get("abandoned") == "yes" or tags.get("disused") == "yes",
            "coordinates": coordinates,
        }

    def node(self, item):
        if f"node/{item.id}" in self.candidates and item.location.valid():
            self.capture(item, "node", [item.lat, item.lon])

    def way(self, item):
        if f"way/{item.id}" not in self.candidates:
            return
        points = [(node.lat, node.lon) for node in item.nodes if node.location.valid()]
        if len(points) > 1 and points[0] == points[-1]:
            points.pop()
        if not points:
            return
        centroid = [round(sum(axis) / len(points), 7) for axis in zip(*points)]
        self.capture(item, "way", centroid)


def main():
    with zipfile.ZipFile(INPUT / "jihat.zip") as archive:
        name = next(name for name in archive.namelist() if name.endswith(".json"))
        rows = json.loads(archive.read(name))["settlements"]
    candidates = {source["source_id"] for row in rows if row["status"] == "added_osm_not_in_ocha"
                  for source in row["sources"] if source["source"] == "OpenStreetMap (HOT/HDX)"}
    handler = PlaceEvidence(candidates)
    snapshots = {}
    os.chdir(INPUT)
    for name in ("syria-latest.osm.pbf", "neighbour-latest.osm.pbf"):
        with osmium.io.Reader(name) as reader:
            snapshots[name] = reader.header().get("osmosis_replication_timestamp")
        handler.apply_file(name, locations=True)
    evidence = {"snapshots": snapshots, "places": handler.evidence}
    with open("osm-place-evidence.json", "w", encoding="utf-8") as output:
        json.dump(evidence, output, ensure_ascii=False, separators=(",", ":"))
    print(snapshots)
    print(f"Found {len(handler.evidence)} tagged places for {len(candidates)} source objects.")
    print(dict(Counter(item["place"] for item in handler.evidence.values())))


if __name__ == "__main__":
    main()
