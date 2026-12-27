"""Match published 2004 census counts to OCHA settlement and neighbourhood codes."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from html import unescape
from pathlib import Path
import re
import unicodedata

from openpyxl import load_workbook


CENSUS_SOURCE = "syria-census-2004"
PRIMARY_CORRECTIONS = {
    ("إدلب", "أريحا", "مركز أريحا", "سرجة"): (0, 3845, "syria-census-2004-ariha"),
}
SUBDISTRICT_ALIASES = {
    ("SY02", "جبل سمعان", "تل ضمان"): "SY020002",
    ("SY02", "عين العرب", "شيوخ تحتاني"): "SY020601",
    ("SY04", "مركز حمص", "تلدو"): "SY040101",
    ("SY05", "السلمية", "بري شرقي"): "SY050301",
    ("SY06", "مركز اللاذقية", "عين البيضة"): "SY060003",
    ("SY07", "مركز إدلب", "معرتمصرين"): "SY070005",
    ("SY08", "مركز الحسكة", "شدادة"): "SY080002",
    ("SY10", "مركز طرطوس", "سودا خوابي"): "SY100004",
    ("SY11", "الثورة", "مركز الثورة"): "SY110300",
    ("SY13", "مركز السويداء", "المزرعة (السجن)"): "SY130001",
    ("SY14", "فيق زوية", "مركز فيق زوية"): "SY140200",
}


def key(label):
    label = unicodedata.normalize("NFKD", label or "").replace("ـ", "")
    return "".join(char for char in label if char.isalnum()).replace("ى", "ي").replace("ة", "ه")


def admin_key(label):
    return key(label).removeprefix("مركز").removeprefix("ال")


def place_keys(label):
    label = label or ""
    # OCHA suffixes can identify a district rather than being part of the name.
    variants = [label, *label.split("_"), re.split(r"\s*[-–/]\s*", label, maxsplit=1)[0]]
    return {key(variant) for variant in variants if key(variant)}


def without_article(label):
    label = label.removeprefix("ال")
    return label if len(label) >= 4 else ""


@dataclass(frozen=True)
class CensusPlace:
    province: str
    district: str
    subdistrict: str
    name: str
    population: int
    city: str | None
    source: str = CENSUS_SOURCE


def read_census(path):
    provinces = set()
    districts, subdistricts = 0, 0
    subtotals = {}
    population_sums = Counter()
    places = []
    for line in Path(path).read_text(encoding="utf-8-sig").splitlines():
        if not line.startswith("<tr>"):
            continue
        _, title, value = re.split(r"<t[dh](?:\s[^>]*)?>", line)
        title, value = [unescape(re.sub(r"<[^>]+>", "", cell)).strip() for cell in (title, value)]
        if not value.isdecimal():
            continue
        total = int(value)
        if "<a>" in line:
            if title.strip("\u200e") == "سوريا":
                continue
            province = title
            provinces.add(province)
        elif line.startswith("<tr><th>"):
            district = title
            districts += 1
        elif "<b>" in line:
            subdistrict = title
            subdistricts += 1
            subtotals[province, district, subdistrict] = total
        elif "<i>" in line:
            places.append(CensusPlace(province, district, subdistrict, title, total, last_place))
        else:
            last_place = title
            source = CENSUS_SOURCE
            correction = PRIMARY_CORRECTIONS.get((province, district, subdistrict, title))
            if correction and total == correction[0]:
                _, total, source = correction
            places.append(CensusPlace(province, district, subdistrict, title, total, None, source))
            population_sums[province, district, subdistrict] += total
    if (len(provinces), districts, subdistricts, len(places)) != (14, 61, 270, 6538):
        raise ValueError("The census snapshot does not have the expected administrative and settlement rows")
    if population_sums != subtotals:
        differences = sorted(area for area, total in subtotals.items() if population_sums[area] != total)
        raise ValueError(f"Census locality counts do not agree with the subdistrict totals: {differences}")
    return places


def ocha_rows(workbook_path):
    results = []
    workbook = load_workbook(workbook_path, read_only=True, data_only=True)
    try:
        for name in ("Location", "city_neighbourhoods"):
            rows = iter(workbook[name].values)
            fields = next(rows)
            results.append([dict(zip(fields, row)) for row in rows])
    finally:
        workbook.close()
    return results


def match_subdistrict(place, province, subdistricts):
    alias = SUBDISTRICT_ALIASES.get((province, place.district, place.subdistrict))
    if alias:
        return alias
    same_name = [(code, district) for name, district, code in subdistricts[province]
                 if admin_key(name) == admin_key(place.subdistrict)]
    same_district = {code for code, district in same_name
                     if admin_key(district) == admin_key(place.district)}
    if len(same_district) == 1:
        return next(iter(same_district))
    named_codes = {code for code, _ in same_name}
    if len(named_codes) == 1:
        return next(iter(named_codes))
    return None


def matching_counts(census_path, locations, neighbourhoods, units, rows, reviewed=None, *, supplemental=None):
    census = read_census(census_path)
    official = {row["code"]: row for row in rows if row.get("code")}
    provinces = {admin_key(unit["ar"]): unit["code"] for unit in units if unit["type"] == "governorate"}
    subdistricts = defaultdict(set)
    location_index, neighbourhood_index, direct_index = defaultdict(set), defaultdict(set), defaultdict(set)
    alias_index, article_index = defaultdict(set), defaultdict(set)

    def index_alternatives(scope, code, labels):
        aliases = official[code].get("aliases", [])
        for alias in aliases:
            alias_index[scope, key(alias)].add(code)
        if reviewed and code in reviewed:
            alias_index[scope, key(reviewed[code])].add(code)
        for label in (*labels, *aliases):
            for variant in place_keys(label):
                normalized = without_article(variant)
                if normalized:
                    article_index[scope, normalized].add(code)

    for geo in locations:
        province, subdistrict = geo["admin1Pcode"], geo["admin3Pcode"]
        subdistricts[province].add((geo["admin3Name_ar"], geo["admin2Name_ar"], subdistrict))
        code = geo["Location_Pcode"]
        if code not in official or code.startswith("N"):
            continue
        for label in (geo["LocationName_ar"], official[code].get("ar")):
            direct_index[subdistrict, key(label)].add(code)
        labels = (geo["LocationName_ar"], geo["admin4Name_ar"], official[code].get("ar"))
        for label in labels:
            for variant in place_keys(label):
                location_index[subdistrict, variant].add(code)
        index_alternatives(subdistrict, code, labels)
    for geo in neighbourhoods:
        code = geo["Neighbourhood_Pcode"]
        if code not in official:
            continue
        for label in (geo["Neighbourhood_Name_ar"], official[code].get("ar")):
            direct_index[geo["admin4Pcode"], key(label)].add(code)
        labels = (geo["Neighbourhood_Name_ar"], geo["Neighbourhood_RefName_ar"], official[code].get("ar"))
        for label in labels:
            for variant in place_keys(label):
                neighbourhood_index[geo["admin4Pcode"], variant].add(code)
        index_alternatives(geo["admin4Pcode"], code, labels)

    if supplemental:
        unit_codes = {unit["id"]: unit["code"] for unit in units if unit["type"] == "subdistrict" and unit.get("code")}
        mapped_places = {row["id"]: row for row in rows if row["id"] in supplemental and not row.get("code")}
        for reference, name in supplemental.items():
            scope = unit_codes[mapped_places[reference]["n"]]
            direct_index[scope, key(name)].add(reference)

    counts, unresolved, city_codes, unmatched_names = defaultdict(list), [], {}, []
    for place in census:
        province = provinces[admin_key(place.province)]
        subdistrict = match_subdistrict(place, province, subdistricts)
        area = (subdistrict, place.city, place.province)
        if not subdistrict:
            unresolved.append(("subdistrict", place, ()))
            continue
        if place.city:
            scope = city_codes.get(area)
            records = neighbourhood_index
        else:
            scope = subdistrict
            records = location_index
        name_key = key(place.name)
        candidates = direct_index[scope, name_key] or records[scope, name_key]
        if not candidates:
            candidates = set().union(*(records[scope, variant] for variant in place_keys(place.name)))
        if not candidates:
            unmatched_names.append((scope, place))
            continue
        if len(candidates) > 1:
            unresolved.append(("name", place, tuple(sorted(candidates))))
            continue
        code = next(iter(candidates))
        if place.city is None:
            city_codes[subdistrict, place.name, place.province] = code
        counts[code].append(place)

    alternatives = defaultdict(list)
    for scope, place in unmatched_names:
        name_key = key(place.name)
        candidates = alias_index[scope, name_key] or article_index[scope, without_article(name_key)]
        if len(candidates) == 1 and not candidates.intersection(counts):
            alternatives[next(iter(candidates))].append(place)
        else:
            unresolved.append(("name", place, tuple(sorted(candidates))))
    counts.update(alternatives)
    matched = {}
    for code, possible in counts.items():
        if len(possible) != 1:
            unresolved.extend(("collision", place, (code,)) for place in possible)
            continue
        matched[code] = possible[0]
    if supplemental and (missing := supplemental.keys() - matched.keys()):
        raise ValueError(f"Reviewed census places could not be matched: {sorted(missing)}")
    audit = Counter("neighbourhoods" if place.city else "localities" for place in matched.values())
    audit["unmatched"] = len(unresolved)
    return matched, dict(audit), unresolved
