"""Build regional display layers from public Natural Earth, GeoNames and Mapzen data."""
from concurrent.futures import ThreadPoolExecutor
import csv
from io import BytesIO
from io import TextIOWrapper
import json
import math
import urllib.request
import zipfile

from PIL import Image, ImageDraw
import numpy as np
import shapefile
from shapely.geometry import Point, box, mapping, shape
from shapely.ops import unary_union
from shapely.validation import make_valid

from build_data import DATA, INPUT, separation, write
from historical_sources import add_gazetteer_references, dai_records, dai_site_features, syriac_records

EXTENT = (35.45, 32.19, 42.55, 37.48)


def feature(geometry, properties):
    return {"type": "Feature", "properties": properties, "geometry": geometry}


def save_geojson(name, features):
    write(name + ".json", {"type": "FeatureCollection", "features": features})


def heritage():
    def decimal(parts):
        return round(parts[0] + parts[1] / 60 + parts[2] / 3600, 6)

    sites = [
        ("دمشق القديمة", 20, (33,30,39), (36,18,35)),
        ("حلب القديمة", 21, (36,11,57), (37,9,46)),
        ("موقع تدمر الأثري", 23, (34,33,15), (38,16,0)),
        ("بصرى القديمة", 22, (32,31,26.34), (36,28,29.51)),
        ("قلعة الحصن", 1229, (34,45,24), (36,17,40)),
        ("قلعة صلاح الدين", 1229, (35,35,44), (36,3,25)),
    ]
    for title, index, lat, lon in sites:
        yield feature({"type":"Point", "coordinates":[decimal(lon), decimal(lat)]},
                      {"name":title, "url":f"https://whc.unesco.org/en/list/{index}/"})
    parks = [
        ("المتنزه ١، جبل سمعان", (36, 20, 3), (36, 50, 39)),
        ("المتنزه ٢، جبل سمعان", (36, 21, 36), (36, 54, 29)),
        ("المتنزه ٣، جبل سمعان", (36, 17, 51), (36, 54, 29)),
        ("المتنزه ٤، جبل الزاوية", (35, 40, 11), (36, 34, 7)),
        ("المتنزه ٥، جبل الزاوية", (35, 44, 18), (36, 41, 43)),
        ("المتنزه ٦، الجبل الأعلى", (36, 10, 9), (36, 34, 51)),
        ("المتنزه ٧، جبل باريشا", (36, 12, 38), (36, 39, 35)),
        ("المتنزه ٨، الجبل الوسطاني", (36, 2, 3), (36, 26, 26)),
    ]
    for title, lat, lon in parks:
        yield feature({"type":"Point", "coordinates":[decimal(lon), decimal(lat)]},
                      {"name":title, "url":"https://whc.unesco.org/en/list/1348/maps/"})


def ancient_sites(bounds, shown):
    accepted = {"archaeological-site", "settlement", "tell", "fort", "fort-2", "castle", "ruin"}
    excluded = {"settlement-modern", "region", "label", "findspot", "people"}
    arabic_names = {
        "668335": "أفاميا", "655074659": "أمّ المرا", "193113381": "بورمارينا",
        "10236664": "تل المريبط", "893990": "دورا أوروبوس", "869702586": "إيبلا",
        "223856813": "تل ليلان",
    }
    with zipfile.ZipFile(INPUT / "pleiades-gis.zip") as archive:
        def records(file):
            member = next(name for name in archive.namelist() if name.endswith("/" + file + ".csv"))
            with TextIOWrapper(archive.open(member), encoding="utf-8-sig") as stream:
                yield from csv.DictReader(stream)

        types = {}
        for row in records("places_place_types"):
            types.setdefault(row["place_id"], set()).add(row["place_type"])
        translated = {}
        for row in records("names"):
            if (row["language_tag"].split("-")[0] == "ar" and row["association_certainty"] == "certain"
                    and row["attested_form"] and any("\u0621" <= letter <= "\u064a" for letter in row["attested_form"])):
                translated.setdefault(row["place_id"], row["attested_form"])
        for row in records("places"):
            identifier = row["id"]
            categories = types.get(identifier, set())
            if not categories & accepted or categories & excluded or row["location_precision"] != "precise":
                continue
            if not row["representative_longitude"] or not row["representative_latitude"]:
                continue
            lon, lat = float(row["representative_longitude"]), float(row["representative_latitude"])
            if not bounds.covers(Point(lon, lat)):
                continue
            if any(abs(lon - x) < .003 and abs(lat - y) < .003 for x, y in shown):
                continue
            title = arabic_names.get(identifier) or translated.get(identifier) or row["title"]
            yield feature({"type":"Point", "coordinates":[round(lon, 6), round(lat, 6)]},
                          {"name":title, "url": f"https://pleiades.stoa.org/places/{identifier}",
                           "source":"Pleiades · CC BY 3.0"})


def natural_earth(name, bounds):
    with zipfile.ZipFile(INPUT / (name + ".zip")) as archive:
        base = next(item[:-4] for item in archive.namelist() if item.endswith(".shp"))
        with shapefile.Reader(
            shp=archive.open(base + ".shp"), shx=archive.open(base + ".shx"),
            dbf=archive.open(base + ".dbf"), encodingErrors="replace"
        ) as source:
            features = []
            for record in source.iterShapeRecords(bbox=bounds.bounds):
                geometry = make_valid(shape(record.shape.__geo_interface__)).intersection(bounds)
                if geometry.is_empty:
                    continue
                geometry = geometry.simplify(.0009, preserve_topology=True)
                attrs = {key.lower(): value for key, value in record.record.as_dict().items()}
                label = attrs.get("name_ar") or attrs.get("name") or attrs.get("label")
                features.append(feature(mapping(geometry), {"name": label} if label else {}))
            return features


def mountains(bounds):
    regions = [("SY", "geonames.zip"), ("IL", "geonames-il.zip")]
    for country, filename in regions:
        path = INPUT / filename
        if not path.exists():
            continue
        with zipfile.ZipFile(path) as archive, archive.open(country + ".txt") as source:
            for line in source:
                row = line.decode("utf-8").rstrip("\r\n").split("\t")
                if row[7] not in ("MT", "PK", "MTS", "HLL", "HLLS"):
                    continue
                lon, lat = float(row[5]), float(row[4])
                point = {"type": "Point", "coordinates": [lon, lat]}
                if not bounds.covers(shape(point)):
                    continue
                title = next((entry for entry in row[3].split(",") if any("ا" <= char <= "ي" for char in entry)), row[1])
                yield feature(point, {"name": title, "url": f"https://www.geonames.org/{row[0]}/"})


def tile_xy(lon, lat, zoom):
    side = 2 ** zoom
    return ((lon + 180) / 360 * side, (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * side)


def tile_position(x, y, zoom):
    side = 2 ** zoom
    return (math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / side)))), x / side * 360 - 180)


def tile(point, zoom):
    x, y = point
    destination = INPUT / f"terrain-{zoom}-{x}-{y}.png"
    if not destination.exists():
        url = f"https://elevation-tiles-prod.s3.amazonaws.com/terrarium/{zoom}/{x}/{y}.png"
        with urllib.request.urlopen(url, timeout=30) as response:
            payload = response.read()
        with Image.open(BytesIO(payload)) as image:
            image.verify()
        destination.write_bytes(payload)
    with Image.open(destination) as image:
        rgb = np.array(image.convert("RGB"), dtype=np.float32)
    return point, rgb[..., 0] * 256 + rgb[..., 1] + rgb[..., 2] / 256 - 32768


def terrain(country):
    zoom = 8
    west, south, east, north = EXTENT
    x0, y0 = (math.floor(n) for n in tile_xy(west, north, zoom))
    x1, y1 = (math.ceil(n) for n in tile_xy(east, south, zoom))
    elevations = np.zeros(((y1 - y0) * 256, (x1 - x0) * 256), dtype=np.float32)
    keys = [(x, y) for y in range(y0, y1) for x in range(x0, x1)]
    with ThreadPoolExecutor(max_workers=7) as pool:
        for (x, y), values in pool.map(lambda point: tile(point, zoom), keys):
            left, top = (x - x0) * 256, (y - y0) * 256
            elevations[top:top+256, left:left+256] = values
    slope_y, slope_x = np.gradient(elevations / 525)
    shade = np.clip((.66 - .38 * slope_y + .46 * slope_x) / np.sqrt(1 + slope_y**2 + slope_x**2), .10, .98)
    alt = np.clip(elevations / 2500, 0, 1)
    rgb = np.empty((*elevations.shape, 3), np.uint8)
    for channel, rock, lo in [(0, 44, 245), (1, 52, 239), (2, 40, 216)]:
        rgb[..., channel] = np.clip(lo - rock * alt + (shade - .66) * 110, 0, 255).astype(np.uint8)
    relief = Image.fromarray(rgb).convert("RGBA")
    mask = Image.new("L", relief.size)
    draw = ImageDraw.Draw(mask)

    def pixels(ring):
        return [((x - x0) * 256, (y - y0) * 256)
                for x, y in (tile_xy(lon, lat, zoom) for lon, lat in ring.coords)]

    for polygon in country.geoms if country.geom_type == "MultiPolygon" else [country]:
        draw.polygon(pixels(polygon.exterior), fill=255)
        for ring in polygon.interiors:
            draw.polygon(pixels(ring), fill=0)
    relief.putalpha(mask)
    relief.save(DATA / "terrain.png", optimize=True)
    ne_lat, west = tile_position(x0, y0, zoom)
    sw_lat, east = tile_position(x1, y1, zoom)
    write("terrain.json", {"bounds": [[sw_lat, west], [ne_lat, east]]})
    return elevations, zoom, x0, y0


def enrich_directory(features, grid, zoom, x0, y0, *, dai, syriac):
    directory = json.loads((DATA / "directory.json").read_text(encoding="utf-8"))
    sites = [(row["geometry"]["coordinates"], row["properties"]) for row in features]
    elevation_count = 0
    site_count = 0
    for record in directory["places"]:
        lat, lon = record.get("lat"), record.get("lon")
        if lat is None or lon is None or record["type"] == "context":
            continue
        if record.get("elevation") is None and not record.get("approximateCoordinates"):
            x, y = tile_xy(lon, lat, zoom)
            col, row = int((x - x0) * 256), int((y - y0) * 256)
            if 0 <= row < grid.shape[0] and 0 <= col < grid.shape[1]:
                record["elevation"] = round(float(grid[row, col]) / 10) * 10
                record["elevationModel"] = True
                elevation_count += 1
        neighbours = []
        for (site_lon, site_lat), site in sites:
            if abs(lat - site_lat) > .029 or abs(lon - site_lon) > .035:
                continue
            distance = separation(lat, lon, site_lat, site_lon)
            if distance <= 3:
                neighbours.append({"name":site["name"], "url":site["url"],
                                   "distanceKm":round(distance, 1)})
        if neighbours:
            record["nearbyHeritage"] = sorted(neighbours, key=lambda row: (row["distanceKm"], row["name"]))[:3]
            site_count += 1
        else:
            record.pop("nearbyHeritage", None)
    reference_count = add_gazetteer_references(directory["places"], dai, syriac, separation)
    write("directory.json", directory)
    print(elevation_count, "elevations derived from terrain")
    print(site_count, "places with linked heritage sites within 3 km")
    metadata = json.loads((DATA / "metadata.json").read_text(encoding="utf-8"))
    metadata["gazetteerLinks"] = reference_count
    metadata["heritageSites"] = len(features)
    write("metadata.json", metadata)
    print(reference_count, "places with matched historical gazetteer entries")


def main():
    data = json.loads((DATA / "adm0.json").read_text(encoding="utf-8"))
    bounds = unary_union([make_valid(shape(row["geometry"])) for row in data["features"]])
    for name in ("roads", "lakes", "rivers"):
        features = natural_earth(name, bounds)
        save_geojson(name, features)
        print(name, len(features))
    peaks = list(mountains(bounds))
    save_geojson("mountains", peaks)
    print("mountains", len(peaks))
    curated = list(heritage())
    shown = [row["geometry"]["coordinates"] for row in curated]
    features = curated + list(ancient_sites(bounds, shown))
    dai = list(dai_records(INPUT / "dainst-syria-public.json", bounds))
    syriac = list(syriac_records(INPUT / "syriaca-site-records.zip", bounds))
    features.extend(dai_site_features(dai, features, separation))
    save_geojson("heritage", features)
    print("heritage", len(features))
    enrich_directory(features, *terrain(bounds), dai=dai, syriac=syriac)
    print("terrain rendered")


if __name__ == "__main__":
    main()
