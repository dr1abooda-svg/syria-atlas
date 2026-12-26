"""Read open historical gazetteers and match attestations to atlas places."""

from collections import defaultdict
from math import isfinite
from pathlib import Path
import argparse
import json
import re
from urllib.parse import urlencode
from urllib.request import urlopen
from xml.etree import ElementTree as ET
import zipfile

from shapely.geometry import Point

from match_census import key


DAI_API = "https://gazetteer.dainst.org/search.json"
DAI_QUERY = "ancestors:2086499"
ARABIC = re.compile(r"[\u0621-\u064a]")
TEI = {"t": "http://www.tei-c.org/ns/1.0", "xml": "http://www.w3.org/XML/1998/namespace"}
XML_LANG = f"{{{TEI['xml']}}}lang"


def save_dai_snapshot(path):
    """Download the public Syrian branch while omitting non-public coordinates."""
    result = []
    offset = 0
    page_size = 600
    seen = set()
    while True:
        query = urlencode({"q": DAI_QUERY, "limit": page_size, "offset": offset})
        with urlopen(f"{DAI_API}?{query}", timeout=40) as response:
            page = json.load(response)
        batch = page["result"]
        if not batch or any(record["gazId"] in seen for record in batch):
            raise ValueError("Gazetteer pagination did not return a complete, distinct set")
        for record in batch:
            seen.add(record["gazId"])
            point = record.get("prefLocation") or {}
            coordinates = point.get("coordinates") or ()
            if point.get("publicSite") is not True or len(coordinates) != 2:
                continue
            result.append({
                "id": record["gazId"],
                "names": [record.get("prefName", {}), *record.get("names", [])],
                "types": record.get("types", []),
                "identifiers": record.get("identifiers", []),
                "coords": coordinates,
                "confidence": point.get("confidence"),
            })
        offset += len(batch)
        if offset == page["total"]:
            break
        if offset > page["total"]:
            raise ValueError("Gazetteer total changed while downloading")
    path.write_text(json.dumps({"query": DAI_QUERY, "records": result},
                               ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")


def dai_records(path, bounds):
    snapshot = json.loads(path.read_text(encoding="utf-8"))
    if snapshot["query"] != DAI_QUERY:
        raise ValueError("Expected the public Syrian branch of iDAI.gazetteer")
    for row in snapshot["records"]:
        coordinates = row.get("coords")
        if coordinates and len(coordinates) == 2 and all(isfinite(n) for n in coordinates):
            if bounds.covers(Point(*coordinates)):
                yield row


def labels_from_dai(row):
    return [name["title"].strip() for name in row["names"] if name.get("title", "").strip()]


def arabic_first(labels):
    return next((label for label in labels if ARABIC.search(label)), labels[0] if labels else "")


def dai_title(row, labels):
    arabic = [name["title"].strip() for name in row["names"] if name.get("language") == "ara"
              and ARABIC.search(name.get("title", ""))]
    return arabic[0] if arabic else labels[0]


def dai_site_features(records, existing, separation):
    pleiades = {site["properties"]["url"].rstrip("/").split("/")[-1]
                for site in existing if "pleiades.stoa.org/places/" in site["properties"]["url"]}
    mapped = [(site["geometry"]["coordinates"], {key(site["properties"]["name"])}) for site in existing]
    for row in records:
        if "archaeological-site" not in row["types"]:
            continue
        labels = labels_from_dai(row)
        if not labels:
            continue
        references = {link["value"] for link in row["identifiers"] if link.get("context") == "pleiades"}
        if references & pleiades:
            continue
        lon, lat = row["coords"]
        aliases = {key(label) for label in labels}
        if any(aliases & names and abs(lon - x) < .013 and abs(lat - y) < .011
               and separation(lat, lon, y, x) < 1 for (x, y), names in mapped):
            continue
        mapped.append((row["coords"], aliases))
        yield {
            "type": "Feature", "geometry": {"type": "Point", "coordinates": [lon, lat]},
            "properties": {"name": dai_title(row, labels), "url": f"https://gazetteer.dainst.org/place/{row['id']}",
                           "source": "iDAI.gazetteer · CC BY", "referencePoint": True},
        }


def text(node):
    return "".join(node.itertext()).strip() if node is not None else ""


def syriac_records(path, bounds):
    with zipfile.ZipFile(path) as archive:
        for member in sorted(archive.namelist()):
            if not member.endswith(".xml") or not Path(member).stem.isdecimal():
                continue
            document = ET.fromstring(archive.read(member))
            place = document.find("t:text/t:body//t:place", TEI)
            if place is None or place.get("type") != "settlement":
                continue
            gps = place.findall("t:location[@type='gps']/t:geo", TEI)
            if len(gps) != 1:
                continue
            coordinates = text(gps[0]).split()
            if len(coordinates) != 2:
                continue
            try:
                lat, lon = map(float, coordinates)
            except ValueError:
                continue
            if not (isfinite(lat) and isfinite(lon) and bounds.covers(Point(lon, lat))):
                continue
            labels = [text(node) for node in place.findall("t:placeName", TEI)
                      if node.get(XML_LANG, "").split("-")[0] in {"ar", "en"} and text(node)]
            if not labels:
                continue
            entry = {"source": "syriaca", "title": arabic_first(labels),
                     "url": f"https://syriaca.org/place/{Path(member).stem}"}
            for event in place.findall("t:event[@type='attestation']", TEI):
                description = event.find("t:desc", TEI)
                if "Muʿjam al-buldān" not in text(description):
                    continue
                name = text(description.find("t:foreign[@xml:lang='ar']", TEI))
                if ARABIC.search(name):
                    entry["attestedName"] = name
                    break
            yield [lon, lat], labels, entry


def add_gazetteer_references(places, dai, syriac, separation):
    settlements = defaultdict(list)
    for row in places:
        row.pop("gazetteerReferences", None)
        if row["type"] in {"context", "neighbourhood"} or row.get("lon") is None or row.get("lat") is None:
            continue
        for label in {key(row.get("ar")), key(row.get("en"))} - {""}:
            settlements[label].append(row)

    def attach(coordinates, names, reference):
        lon, lat = coordinates
        found = {}
        for label in names:
            for row in settlements[key(label)]:
                distance = separation(lat, lon, row["lat"], row["lon"])
                if distance <= (4 if row["type"] == "city" else 1.7):
                    found[row["id"]] = row
        if len(found) == 1:
            row = next(iter(found.values()))
            row.setdefault("gazetteerReferences", []).append(reference)

    for coords, names, reference in syriac:
        attach(coords, names, reference)
    for row in dai:
        if "populated-place" not in row["types"] or "archaeological-site" not in row["types"]:
            continue
        labels = labels_from_dai(row)
        ancient = [name["title"] for name in row["names"] if name.get("ancient") and name.get("title")
                   and name.get("language") in {"ara", "eng", "grc", "lat"}]
        if labels:
            reference = {"source": "dainst", "title": dai_title(row, labels),
                         "url": f"https://gazetteer.dainst.org/place/{row['id']}"}
            if ancient:
                reference["historicName"] = ancient[0]
            attach(row["coords"], labels, reference)
    return sum(bool(row.get("gazetteerReferences")) for row in places)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("dai_snapshot", type=Path)
    save_dai_snapshot(parser.parse_args().dai_snapshot)
