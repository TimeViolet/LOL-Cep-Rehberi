"""Riot Data Dragon API (tr_TR) senkronizasyonu ve Türkçe eşya eşleme (item_map.json) üreticisi."""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from html import unescape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHAMPIONS_JSON = ROOT / "data" / "champions.json"
GLOSSARY_JSON = ROOT / "data" / "glossary.json"
CACHE_DIR = ROOT / "data" / "riot_cache"
ITEM_MAP_JSON = ROOT / "data" / "item_map.json"

VERSIONS_URL = "https://ddragon.leagueoflegends.com/api/versions.json"
CHAMP_FULL_URL_TMPL = "https://ddragon.leagueoflegends.com/cdn/{version}/data/tr_TR/championFull.json"
ITEM_URL_TMPL = "https://ddragon.leagueoflegends.com/cdn/{version}/data/tr_TR/item.json"
CD_CHAMP_BIN_TMPL = "https://raw.communitydragon.org/{cd_ver}/game/data/characters/{slug}/{slug}.bin.json"
CD_ITEMS_BIN_TMPL = "https://raw.communitydragon.org/{cd_ver}/game/items.cdtb.bin.json"

IGNORED_MODE_TOKENS = ("cherry", "strawberry", "slime", "ultbook", "tutorial", "doombots", "tft", "aram")
IGNORED_SUBCHAR_TOKENS = ("minion", "ward", "turret", "dummy", "prop", "clone", "trinket")
NUMERIC_CALC_FIELDS = ("mCoefficient", "mNumber", "mValue", "mLevel1Value", "mInitialBonusPerLevel")

# Rehberde kullanılan doğal kısaltmalar -> Data Dragon tr_TR resmi eşya adları
GUIDE_ALIASES: dict[str, str] = {
    "Çelik Kaplamalı Çizmeler": "Çelik Kaplamalı Çizme",
    "Çelik Kaplamalı": "Çelik Kaplamalı Çizme",
    "Zırh Çizmesi": "Çelik Kaplamalı Çizme",
    "Merkür Çizmesi": "Merkür'ün Adımları",
    "Merkür": "Merkür'ün Adımları",
    "Ionia Çizmeleri": "Ionia Çizmeleri",
    "Ionia Çizmesi": "Ionia Çizmeleri",
    "Ionia": "Ionia Çizmeleri",
    "Atiklik Çizmesi": "Atiklik Çizmeleri",
    "Atiklik": "Atiklik Çizmeleri",
    "Savaşçı Çizmesi": "Savaşçı Çizmeleri",
    "Savaşçı": "Savaşçı Çizmeleri",
    "Sihirbaz Çizmesi": "Sihirbaz Pabuçları",
    "Sihirbaz": "Sihirbaz Pabuçları",
    "Obur Çizmeler": "Açgözlü Çizmeleri",
    "TEK Kılıcı": "T.E.K. Kılıcı",
    "Demir Solari": "Demir Solari'nin Broşu",
    "Solari": "Demir Solari'nin Broşu",
    "Dominik": "Dominik Efendi'nin Hürmetleri",
    "Mahvolmuş Kral": "Mahvolmuş Kralın Kılıcı",
    "Rylai": "Rylai'nin Kristal Asası",
    "Zhonya": "Zhonya'nın Kumsaati",
    "Liandry": "Liandry'nin Eziyeti",
    "Jak'Sho": "Şahbaz Jak'Sho",
    "Sterak": "Sterak'ın Güvencesi",
    "Randuin": "Randuin'in Alameti",
    "Günateşi": "Günateşi Kalkanı",
    "Ölü Adam": "Ölü Adamın Zırhı",
    "Serylda": "Serylda'nın Garezi",
    "Banshee": "Banshee'nin Duvağı",
    "Youmuu": "Youmuu'nun Hayaletkılıcı",
    "Nashor": "Nashor'un Dişi",
    "Hextech Roketkemer": "Hextech Füzekemer",
    "Roketkemer": "Hextech Füzekemer",
    "Malmortius": "Malmortius'un Ağzı",
    "Kan Dökücünün Laneti (Bloodletter's Curse)": "Kandöken'in Laneti",
    "Kan Dökücünün Laneti": "Kandöken'in Laneti",
    "Kan Dökücü": "Kandöken'in Laneti",
    "Bloodletter's Curse": "Kandöken'in Laneti",
    "Derebeyi'nin Kanlı Zırhı (Bloodmail)": "Savaş Beyinin Kanzırhı",
    "Derebeyi'nin Kanlı Zırhı": "Savaş Beyinin Kanzırhı",
    "Kana Susamış Şarkı": "Kan Şarkısı",
    "Kara Ateş Meşalesi": "Siyahateş Meşalesi",
    "Zak'Zak'ın Taşkını": "Zaz'Zak'ın Taşkını",
    "Rabadon'un Ölüm Şapkası": "Rabadon'un Şapkası",
    "Rabadon": "Rabadon'un Şapkası",
    "Karartma": "Umbra Mızrağı",
    "Voltaik Döngükılıç": "Elektrikli Devirkılıcı",
    "Buzul Örtü": "Buzul Kalkan",
    "Gölgealev (Shadowflame)": "Gölgealev",
    "Cıva Kuşak (QSS)": "Cıva Kuşak",
    "Yosuneten": "Yosuneten Yavrusu",
    "Yeşil Orman Yavrusu": "Yosuneten Yavrusu",
    "Yeşil Pet": "Yosuneten Yavrusu",
    "Alazpençe": "Alazpençe Yavrusu",
    "Kızıl Orman Yavrusu": "Alazpençe Yavrusu",
    "Rüzgârtilki": "Rüzgârtilki Yavrusu",
    "Mavi Orman Yavrusu": "Rüzgârtilki Yavrusu",
    "Kırmızı Tarayıcı": "Kâhin Merceği",
    "Mavi Küre": "Uzak Görüş Değişimi",
    "Sarı Totem": "Görünmez Totem",
    "Kâhin Merceği": "Kâhin Merceği",
    "Kontrol Totemi": "Kontrol Totemi",
    "Hiçlik": "Hiçlik Değneği",
    "Makber": "Makber Çiçeği",
    "Kozmik": "Kozmik Hızlandırıcı",
    "Çivili": "Çivili Zırh",
    "İksir": "Gazap İksiri",
}


def fetch_json(url: str, timeout: int = 30) -> dict | list:
    retry_delays = (1, 2, 4, 8)
    last_exc: Exception | None = None
    for attempt in range(len(retry_delays) + 1):
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "LoL-Cep-Rehberi/6.4",
                "Accept": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            last_exc = exc
            if exc.code in (429, 500, 502, 503, 504) and attempt < len(retry_delays):
                time.sleep(retry_delays[attempt])
                continue
            raise
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_exc = exc
            if attempt < len(retry_delays):
                time.sleep(retry_delays[attempt])
                continue
            raise
    assert last_exc is not None
    raise last_exc


def norm_tr(text: str) -> str:
    clean = re.sub(r"<[^>]+>", " ", text)
    clean = unescape(clean)
    clean = clean.replace("’", "'").replace("‘", "'").replace("`", "'")
    clean = clean.replace("İ", "i").replace("I", "ı").lower()
    return " ".join(clean.split())


def loose_key(text: str) -> str:
    s = norm_tr(text)
    s = s.replace("î", "i").replace("â", "a").replace("û", "u")
    return re.sub(r"[^a-z0-9çğıöşü]", "", s)


def strip_html_to_text(raw_html: str) -> str:
    text = re.sub(r"<[^>]+>", " ", raw_html)
    text = unescape(text)
    text = text.replace("’", "'").replace("‘", "'")
    return " ".join(text.split())


def score_item(item_id: str, item_obj: dict) -> tuple[int, int]:
    score = 0
    maps = item_obj.get("maps", {})
    if maps.get("11") is True:
        score += 10000
    if not item_obj.get("requiredAlly") and not item_obj.get("requiredChampion"):
        score += 5000
    if item_id.isdigit() and 1000 <= int(item_id) <= 9999:
        score += 2000
    if item_obj.get("inStore", True) is not False:
        score += 500
    if item_obj.get("gold", {}).get("purchasable", True) is True:
        score += 250
    num_id = int(item_id) if item_id.isdigit() else 9999999
    return (score, -num_id)


def select_best_items(items_dict: dict[str, dict]) -> tuple[dict[str, tuple[str, dict]], dict[str, tuple[str, dict]]]:
    by_norm: dict[str, tuple[str, dict, tuple[int, int]]] = {}
    for item_id, item_obj in items_dict.items():
        name = item_obj.get("name", "").strip()
        if not name:
            continue
        nk = norm_tr(name)
        sc = score_item(item_id, item_obj)
        if nk not in by_norm or sc > by_norm[nk][2]:
            by_norm[nk] = (item_id, item_obj, sc)

    norm_index: dict[str, tuple[str, dict]] = {k: (v[0], v[1]) for k, v in by_norm.items()}
    loose_index: dict[str, tuple[str, dict]] = {}
    for nk, (iid, obj) in norm_index.items():
        lk = loose_key(nk)
        if lk not in loose_index or score_item(iid, obj) > score_item(loose_index[lk][0], loose_index[lk][1]):
            loose_index[lk] = (iid, obj)
    return norm_index, loose_index


def collect_guide_texts(champions_data: dict, glossary_data: dict) -> tuple[dict[str, str], str]:
    champ_texts: dict[str, str] = {}

    def walk_strings(obj) -> list[str]:
        if isinstance(obj, str):
            return [obj]
        if isinstance(obj, list):
            res: list[str] = []
            for x in obj:
                res.extend(walk_strings(x))
            return res
        if isinstance(obj, dict):
            res = []
            for v in obj.values():
                res.extend(walk_strings(v))
            return res
        return []

    for ch in champions_data["champions"]:
        raw_parts = walk_strings(ch["sections"])
        champ_texts[ch["riot_id"]] = norm_tr(" ".join(strip_html_to_text(p) for p in raw_parts))

    gloss_parts = walk_strings(glossary_data["sections"])
    gloss_text = norm_tr(" ".join(strip_html_to_text(p) for p in gloss_parts))
    return champ_texts, gloss_text


def extract_build_slot_candidates(champions_data: dict) -> list[str]:
    candidates: set[str] = set()
    for ch in champions_data["champions"]:
        for b in ch["sections"]["select"]["builds"]:
            if b["row_class"].endswith("b-crisis") or b["row_class"].endswith("b-vamp"):
                continue
            txt = re.sub(r"<span class=\"slot-num\">\d+</span>", "|", b["html"])
            txt = strip_html_to_text(txt)
            # Başlık kısmını (":") at
            if ":" in txt:
                txt = txt.split(":", 1)[1]
            for seg in txt.split("|"):
                seg = seg.replace("→", "").replace("->", "").strip(" .•")
                if not seg:
                    continue
                # "(veya ...)" veya "/" ile ayrılmış parçaları ayır
                parts = re.split(r"\s*/\s*|\s*\(veya\s+|\s+veya\s+|\(|\)|:|,", seg)
                for p in parts:
                    p = p.strip(" .•;")
                    # "AD'ye:", "CC'ye:", "1'de aldıysan:" gibi ön ekleri temizle
                    if len(p) >= 4 and not any(
                        skip in p.lower()
                        for skip in ("esnek", "destek", "orman", "orta", "üst", "kritikte", "suikastta", "tanklara", "aldıysan")
                    ):
                        candidates.add(p)
    return sorted(candidates)


def build_item_map(version: str, items_dict: dict[str, dict], champions_data: dict, glossary_data: dict) -> dict:
    norm_index, loose_index = select_best_items(items_dict)
    champ_texts, gloss_text = collect_guide_texts(champions_data, glossary_data)

    # Sihirdar Vadisi eşya isimlerini rehberde ara
    sv_candidates = [
        (iid, obj)
        for iid, obj in items_dict.items()
        if norm_index.get(norm_tr(obj.get("name", "")), (None,))[0] == iid
        and obj.get("maps", {}).get("11") is True
    ]

    mapped_items: dict[str, dict] = {}
    by_guide_name: dict[str, str] = {}

    def register_match(iid: str, obj: dict, guide_label: str) -> None:
        if iid not in mapped_items:
            mapped_items[iid] = {
                "item_id": iid,
                "official_name": obj["name"],
                "guide_names": [],
                "gold_total": obj.get("gold", {}).get("total", 0),
                "purchasable": obj.get("gold", {}).get("purchasable", False),
                "maps_11": obj.get("maps", {}).get("11", False),
                "used_by_champions": [],
                "in_glossary": False,
            }
        if guide_label not in mapped_items[iid]["guide_names"]:
            mapped_items[iid]["guide_names"].append(guide_label)
        by_guide_name[guide_label] = iid

    # 1. Resmi adların doğrudan eşleşmesi
    for iid, obj in sv_candidates:
        official_name = obj["name"].strip()
        nk = norm_tr(official_name)
        if len(nk) < 4:
            continue
        pattern = re.compile(rf"(?<![a-zçğıöşü0-9]){re.escape(nk)}(?![a-zçğıöşü0-9])")
        found_any = False
        for riot_id, ctext in champ_texts.items():
            if pattern.search(ctext):
                found_any = True
                register_match(iid, obj, official_name)
                if riot_id not in mapped_items[iid]["used_by_champions"]:
                    mapped_items[iid]["used_by_champions"].append(riot_id)
        if pattern.search(gloss_text):
            found_any = True
            register_match(iid, obj, official_name)
            mapped_items[iid]["in_glossary"] = True
        if found_any:
            pass

    # 2. Doğal Türkçe kısaltmalar (GUIDE_ALIASES)
    for alias, official_target in GUIDE_ALIASES.items():
        nk_alias = norm_tr(alias)
        nk_target = norm_tr(official_target)
        match = norm_index.get(nk_target) or loose_index.get(loose_key(official_target))
        if not match:
            continue
        iid, obj = match
        pattern = re.compile(rf"(?<![a-zçğıöşü0-9]){re.escape(nk_alias)}(?![a-zçğıöşü0-9])")
        for riot_id, ctext in champ_texts.items():
            if pattern.search(ctext):
                register_match(iid, obj, alias)
                if riot_id not in mapped_items[iid]["used_by_champions"]:
                    mapped_items[iid]["used_by_champions"].append(riot_id)
        if pattern.search(gloss_text):
            register_match(iid, obj, alias)
            mapped_items[iid]["in_glossary"] = True

    # 3. Build satırlarındaki aday ifadelerden hâlâ eşleşmeyen varsa kontrol et
    unmatched: list[str] = []
    for cand in extract_build_slot_candidates(champions_data):
        nk_cand = norm_tr(cand)
        if cand in by_guide_name or any(norm_tr(g) == nk_cand for g in by_guide_name):
            continue
        match = norm_index.get(nk_cand) or loose_index.get(loose_key(cand))
        if match:
            iid, obj = match
            register_match(iid, obj, cand)
            pattern = re.compile(rf"(?<![a-zçğıöşü0-9]){re.escape(nk_cand)}(?![a-zçğıöşü0-9])")
            for riot_id, ctext in champ_texts.items():
                if pattern.search(ctext) and riot_id not in mapped_items[iid]["used_by_champions"]:
                    mapped_items[iid]["used_by_champions"].append(riot_id)
        else:
            # Sadece birden fazla eşyayı birleştiren metin parçası değilse bildir
            if not any(norm_tr(g) in nk_cand for g in by_guide_name):
                unmatched.append(cand)

    # Sıralama: sayısal ID'ye göre
    sorted_items = dict(sorted(mapped_items.items(), key=lambda kv: int(kv[0]) if kv[0].isdigit() else 999999))
    sorted_aliases = dict(sorted(by_guide_name.items(), key=lambda kv: kv[0]))

    return {
        "version": version,
        "locale": "tr_TR",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "total_mapped_items": len(sorted_items),
        "by_guide_name": sorted_aliases,
        "items": sorted_items,
        "unmatched_terms": unmatched,
    }


def slim_champion(ch: dict) -> dict:
    """Önbellek boyutunu düşük tutmak için yalnızca yama farkında kullanılan alanları saklar."""
    pas = ch.get("passive", {})
    slim_spells = []
    for sp in ch.get("spells", []):
        slim_spells.append({
            "id": sp.get("id", ""),
            "name": sp.get("name", ""),
            "description": sp.get("description", ""),
            "tooltip": sp.get("tooltip", ""),
            "cooldownBurn": sp.get("cooldownBurn", ""),
            "costBurn": sp.get("costBurn", ""),
            "rangeBurn": sp.get("rangeBurn", ""),
            "effectBurn": sp.get("effectBurn", []),
            "datavalues": sp.get("datavalues", {}),
            "vars": sp.get("vars", []),
        })
    return {
        "id": ch.get("id", ""),
        "key": ch.get("key", ""),
        "name": ch.get("name", ""),
        "title": ch.get("title", ""),
        "tags": ch.get("tags", []),
        "partype": ch.get("partype", ""),
        "stats": ch.get("stats", {}),
        "passive": {
            "name": pas.get("name", ""),
            "description": pas.get("description", ""),
        },
        "spells": slim_spells,
    }


def slim_item(it: dict) -> dict:
    """Önbellek boyutunu düşük tutmak için yalnızca yama ve eşya haritası alanlarını saklar."""
    out = {
        "name": it.get("name", ""),
        "description": it.get("description", ""),
        "plaintext": it.get("plaintext", ""),
        "from": it.get("from", []),
        "into": it.get("into", []),
        "gold": it.get("gold", {}),
        "tags": it.get("tags", []),
        "maps": it.get("maps", {}),
        "stats": it.get("stats", {}),
    }
    if "inStore" in it:
        out["inStore"] = it["inStore"]
    if it.get("requiredAlly"):
        out["requiredAlly"] = it["requiredAlly"]
    if it.get("requiredChampion"):
        out["requiredChampion"] = it["requiredChampion"]
    return out


def dd_to_cdragon_ver(dd_ver: str) -> str:
    parts = dd_ver.split(".")
    if len(parts) >= 2:
        return f"{parts[0]}.{parts[1]}"
    return dd_ver


def _is_ignored_bin_key(key_or_name: str) -> bool:
    low = (key_or_name or "").lower()
    return any(tok in low for tok in IGNORED_MODE_TOKENS)


def _clean_num(val: float | int) -> int | float:
    r = round(float(val), 4)
    if abs(r - round(r)) <= 1e-9:
        return int(round(r))
    return r


def _collect_calc_numbers_recursive(node, out: list[int | float]) -> None:
    if isinstance(node, dict):
        for fld in NUMERIC_CALC_FIELDS:
            v = node.get(fld)
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                out.append(_clean_num(v))
        for k, v in node.items():
            if k not in NUMERIC_CALC_FIELDS and isinstance(v, (dict, list)):
                _collect_calc_numbers_recursive(v, out)
    elif isinstance(node, list):
        for item in node:
            _collect_calc_numbers_recursive(item, out)


def extract_calc_numbers(calc_dict: dict) -> dict[str, list[int | float]]:
    if not isinstance(calc_dict, dict):
        return {}
    result: dict[str, list[int | float]] = {}
    for calc_name in sorted(calc_dict):
        if _is_ignored_bin_key(calc_name):
            continue
        nums: list[int | float] = []
        _collect_calc_numbers_recursive(calc_dict[calc_name], nums)
        if nums and any(n != 0 for n in nums):
            result[calc_name] = nums
    return result


def extract_champion_bin_data(bin_json: dict, riot_id: str) -> dict:
    sub_chars: dict[str, dict] = {}
    spells_out: dict[str, dict] = {}
    sub_fields = ("baseHP", "hpPerLevel", "baseDamage", "baseArmor", "baseSpellBlock", "baseMoveSpeed", "attackSpeed")

    for key in sorted(bin_json):
        if _is_ignored_bin_key(key):
            continue
        obj = bin_json[key]
        if not isinstance(obj, dict):
            continue

        obj_type = obj.get("__type")
        if obj_type == "CharacterRecord" and not key.endswith("/CharacterRecords/Root"):
            low_k = key.lower()
            if any(tok in low_k for tok in IGNORED_SUBCHAR_TOKENS):
                continue
            sub_name = obj.get("mCharacterName") or key.split("/")[-2] if "/" in key else key
            stats = {fld: _clean_num(obj[fld]) for fld in sub_fields if isinstance(obj.get(fld), (int, float)) and not isinstance(obj.get(fld), bool)}
            if stats:
                sub_chars[str(sub_name)] = stats
            continue

        if obj_type == "SpellObject" or "mSpell" in obj:
            sp_short = key.split("/")[-1]
            if "basicattack" in sp_short.lower() or "critattack" in sp_short.lower():
                continue
            ms = obj.get("mSpell")
            if not isinstance(ms, dict):
                continue

            dv_map: dict[str, list[int | float]] = {}
            for dv in ms.get("DataValues") or ms.get("mDataValues") or []:
                if not isinstance(dv, dict):
                    continue
                dv_name = dv.get("name") or dv.get("mName") or ""
                if not dv_name or dv_name.startswith("Unnamed") or _is_ignored_bin_key(dv_name):
                    continue
                vals = dv.get("values") or dv.get("mValues") or []
                if isinstance(vals, list) and len(vals) >= 2:
                    ranks = [_clean_num(v) for v in vals[1:6] if isinstance(v, (int, float)) and not isinstance(v, bool)]
                    if ranks and any(v != 0 for v in ranks):
                        dv_map[dv_name] = ranks

            eff_map: dict[str, list[int | float]] = {}
            for idx, eff in enumerate(ms.get("mEffectAmount") or [], 1):
                if not isinstance(eff, dict):
                    continue
                vals = eff.get("value") or []
                if isinstance(vals, list) and len(vals) >= 2:
                    ranks = [_clean_num(v) for v in vals[1:6] if isinstance(v, (int, float)) and not isinstance(v, bool)]
                    if ranks and any(v != 0 for v in ranks):
                        eff_map[f"e{idx}"] = ranks

            calc_map = extract_calc_numbers(ms.get("mSpellCalculations") or {})

            if dv_map or eff_map or calc_map:
                entry: dict = {}
                if dv_map:
                    entry["data_values"] = dv_map
                if eff_map:
                    entry["effect_amounts"] = eff_map
                if calc_map:
                    entry["calc_coeffs"] = calc_map
                spells_out[sp_short] = entry

    out: dict = {}
    if sub_chars:
        out["sub_characters"] = sub_chars
    if spells_out:
        out["spells"] = spells_out
    return out


def extract_items_bin_data(items_bin_json: dict) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for key, obj in items_bin_json.items():
        if not isinstance(obj, dict):
            continue
        if not (key.startswith("Items/") and key.count("/") == 1):
            continue
        iid = key.split("/", 1)[1]
        if not iid.isdigit():
            continue

        dv_map: dict[str, int | float] = {}
        for dv in obj.get("mDataValues") or []:
            if not isinstance(dv, dict):
                continue
            name = dv.get("mName") or dv.get("name") or ""
            val = dv.get("mValue")
            if name and not _is_ignored_bin_key(name) and isinstance(val, (int, float)) and not isinstance(val, bool):
                dv_map[name] = _clean_num(val)

        calc_map = extract_calc_numbers(obj.get("mSpellCalculations") or {})
        if dv_map or calc_map:
            item_bin: dict = {}
            if dv_map:
                item_bin["data_values"] = dv_map
            if calc_map:
                item_bin["calc_coeffs"] = calc_map
            out[iid] = item_bin
    return out


def version_sort_key(ver: str) -> list[tuple[int, int | str]]:
    parts = re.split(r"[._-]", ver)
    return [(0, int(p)) if p.isdigit() else (1, p) for p in parts]


def sync_version(version: str, force: bool) -> dict:
    cache_path = CACHE_DIR / f"{version}.json"
    if cache_path.exists() and not force:
        existing = json.loads(cache_path.read_text(encoding="utf-8"))
        if len(existing.get("champions", {})) >= 100 and existing.get("cdragon_bin") is True:
            print(f"Önbellekten okundu: {cache_path.relative_to(ROOT)}")
            return existing
        print(f"Önbellek eksik/eski; CommunityDragon .bin.json ile yükseltiliyor: {version}")

    cd_ver = dd_to_cdragon_ver(version)
    print(f"İndiriliyor (tr_TR, Data Dragon + CDragon {cd_ver} .bin): yama {version} ...")
    full_champs = fetch_json(CHAMP_FULL_URL_TMPL.format(version=version))["data"]
    champions_payload = {rid: slim_champion(ch) for rid, ch in sorted(full_champs.items())}

    raw_items = fetch_json(ITEM_URL_TMPL.format(version=version))["data"]
    items_payload = {iid: slim_item(it) for iid, it in raw_items.items()}

    # CommunityDragon şampiyon .bin.json dosyalarını paralel indir
    def _fetch_champ_bin(rid: str) -> tuple[str, dict]:
        slug = rid.lower()
        url = CD_CHAMP_BIN_TMPL.format(cd_ver=cd_ver, slug=slug)
        raw_bin = fetch_json(url, timeout=30)
        return rid, extract_champion_bin_data(raw_bin, rid)

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as executor:
        for rid, bin_data in executor.map(_fetch_champ_bin, sorted(champions_payload)):
            if bin_data:
                champions_payload[rid]["bin_data"] = bin_data

    # CommunityDragon eşya .bin.json dosyasını indir ve eşyalara göm
    items_bin_raw = fetch_json(CD_ITEMS_BIN_TMPL.format(cd_ver=cd_ver), timeout=45)
    items_bin_map = extract_items_bin_data(items_bin_raw)
    for iid, bin_data in items_bin_map.items():
        if iid in items_payload:
            items_payload[iid]["bin_data"] = bin_data

    cache_obj = {
        "version": version,
        "locale": "tr_TR",
        "cdragon_bin": True,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "champions": champions_payload,
        "items": items_payload,
    }
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps(cache_obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        f"Kaydedildi: {cache_path.relative_to(ROOT)} "
        f"({len(champions_payload)} şampiyon, {len(items_payload)} eşya, {len(items_bin_map)} eşya .bin)"
    )
    return cache_obj


def main() -> None:
    parser = argparse.ArgumentParser(description="Riot Data Dragon tr_TR senkronizasyonu")
    parser.add_argument("--latest", type=int, default=1, help="versions.json listesinden son N yamayı indir")
    parser.add_argument("--versions", nargs="+", help="İndirilecek açık yama sürümleri")
    parser.add_argument("--force", action="store_true", help="Önbellekte olsa bile yeniden indir")
    args = parser.parse_args()

    champions_data = json.loads(CHAMPIONS_JSON.read_text(encoding="utf-8"))
    glossary_data = json.loads(GLOSSARY_JSON.read_text(encoding="utf-8"))

    if args.versions:
        target_versions = args.versions
    else:
        all_versions = [v for v in fetch_json(VERSIONS_URL) if isinstance(v, str) and not v.startswith("lolpatch_")]
        target_versions = all_versions[: args.latest]

    print(f"Hedef sürümler: {target_versions}")

    latest_cache: dict | None = None
    for ver in target_versions:
        cache_obj = sync_version(ver, args.force)
        if latest_cache is None or version_sort_key(ver) > version_sort_key(latest_cache["version"]):
            latest_cache = cache_obj

    assert latest_cache is not None
    item_map = build_item_map(latest_cache["version"], latest_cache["items"], champions_data, glossary_data)
    ITEM_MAP_JSON.write_text(json.dumps(item_map, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        f"Yazıldı: {ITEM_MAP_JSON.relative_to(ROOT)} "
        f"({item_map['total_mapped_items']} eşya eşleşti, {len(item_map['unmatched_terms'])} eşleşmeyen terim)"
    )
    if item_map["unmatched_terms"]:
        print("Eşleşmeyen terimler:", item_map["unmatched_terms"])


if __name__ == "__main__":
    try:
        main()
    except urllib.error.URLError as exc:
        print(f"AĞ HATASI: {exc}", file=sys.stderr)
        sys.exit(2)
