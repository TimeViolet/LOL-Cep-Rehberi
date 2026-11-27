"""İki Riot Data Dragon yama önbelleğini karşılaştırıp data/patch_diff.json ve data/patch_diff.md üretir."""

from __future__ import annotations

import argparse
import json
import re
from datetime import datetime, timezone
from html import unescape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHAMPIONS_JSON = ROOT / "data" / "champions.json"
ITEM_MAP_JSON = ROOT / "data" / "item_map.json"
CACHE_DIR = ROOT / "data" / "riot_cache"
DIFF_JSON = ROOT / "data" / "patch_diff.json"
DIFF_MD = ROOT / "data" / "patch_diff.md"
GLOBAL_DIFF_JSON = ROOT / "data" / "global_patch_diff.json"

STAT_LABELS: dict[str, str] = {
    "hp": "Taban Can",
    "hpperlevel": "Seviye Başı Can",
    "mp": "Taban Mana/Kaynak",
    "mpperlevel": "Seviye Başı Mana/Kaynak",
    "movespeed": "Hareket Hızı",
    "armor": "Taban Zırh",
    "armorperlevel": "Seviye Başı Zırh",
    "spellblock": "Taban Büyü Direnci",
    "spellblockperlevel": "Seviye Başı Büyü Direnci",
    "attackrange": "Saldırı Menzili",
    "hpregen": "Can Yenilenmesi",
    "hpregenperlevel": "Seviye Başı Can Yenilenmesi",
    "mpregen": "Mana Yenilenmesi",
    "mpregenperlevel": "Seviye Başı Mana Yenilenmesi",
    "crit": "Kritik Vuruş",
    "critperlevel": "Seviye Başı Kritik",
    "attackdamage": "Taban Saldırı Gücü",
    "attackdamageperlevel": "Seviye Başı Saldırı Gücü",
    "attackspeedperlevel": "Seviye Başı Saldırı Hızı (%)",
    "attackspeed": "Taban Saldırı Hızı",
}

SPELL_KEYS = ["Q", "W", "E", "R"]


def version_sort_key(ver: str) -> list[tuple[int, int | str]]:
    parts = re.split(r"[._-]", ver)
    return [(0, int(p)) if p.isdigit() else (1, p) for p in parts]


def clean_riot_text(raw: str) -> str:
    if not raw:
        return ""
    s = re.sub(r"<br\s*/?>", " | ", raw, flags=re.I)
    s = re.sub(r"</li>", " | ", s, flags=re.I)
    s = re.sub(r"<li>", "• ", s, flags=re.I)
    s = re.sub(r"<[^>]+>", "", s)
    s = re.sub(r"\{\{[^}]+\}\}", "", s)
    s = unescape(s)
    s = " ".join(s.split())
    s = re.sub(r"(\s*\|\s*)+", " | ", s).strip(" |")
    return s


def dd_version_to_guide_patch(dd_ver: str) -> str:
    parts = dd_ver.split(".")
    if len(parts) >= 2 and parts[0].isdigit() and parts[1].isdigit():
        major = int(parts[0])
        minor = int(parts[1])
        display_major = major + 10 if major >= 15 else major
        return f"{display_major}.{minor}"
    return dd_ver


def norm_tr_name(text: str) -> str:
    clean = re.sub(r"<[^>]+>", " ", text or "")
    clean = unescape(clean).replace("’", "'").replace("‘", "'").replace("`", "'")
    clean = clean.replace("İ", "i").replace("I", "ı").lower()
    return " ".join(clean.split())


def extract_numbers(val) -> list[float]:
    if isinstance(val, bool):
        return []
    if isinstance(val, (int, float)):
        return [float(val)]
    if isinstance(val, (list, tuple)):
        out: list[float] = []
        for item in val:
            out.extend(extract_numbers(item))
        return out
    if isinstance(val, str):
        return [float(m) for m in re.findall(r"-?\d+(?:\.\d+)?", val)]
    return []


def compare_num_series(
    before_val,
    after_val,
    lower_is_better: bool = False,
    allow_scalar_broadcast: bool = False,
) -> tuple[int, int]:
    b_nums = extract_numbers(before_val)
    a_nums = extract_numbers(after_val)
    if not b_nums or not a_nums:
        return (0, 0)
    if allow_scalar_broadcast:
        if len(b_nums) == 1 and 2 <= len(a_nums) <= 7:
            b_nums = b_nums * len(a_nums)
        elif len(a_nums) == 1 and 2 <= len(b_nums) <= 7:
            a_nums = a_nums * len(b_nums)
    buff_pts = 0
    nerf_pts = 0
    for bv, av in zip(b_nums, a_nums):
        if abs(av - bv) <= 1e-9:
            continue
        increased = av > bv
        if lower_is_better:
            if not increased:
                buff_pts += 1
            else:
                nerf_pts += 1
        else:
            if increased:
                buff_pts += 1
            else:
                nerf_pts += 1
    return (buff_pts, nerf_pts)


def classify_direction(buff_pts: int, nerf_pts: int) -> str:
    if buff_pts > 0 and nerf_pts == 0:
        return "buff"
    if nerf_pts > 0 and buff_pts == 0:
        return "nerf"
    return "adjustment"


def extract_item_stats_lines(item_obj: dict) -> list[str]:
    desc = item_obj.get("description", "")
    m = re.search(r"<stats>(.*?)</stats>", desc, flags=re.S | re.I)
    if not m:
        return []
    raw_lines = re.split(r"<br\s*/?>", m.group(1), flags=re.I)
    lines = [clean_riot_text(line) for line in raw_lines]
    return [line for line in lines if line]


def extract_item_passive_text(item_obj: dict) -> str:
    desc = item_obj.get("description", "")
    without_stats = re.sub(r"<stats>.*?</stats>", "", desc, flags=re.S | re.I)
    return clean_riot_text(without_stats)


def format_rank_values(vals, is_ult: bool = False) -> str:
    if not isinstance(vals, list):
        return str(vals)
    trimmed = vals[:3] if (is_ult and len(vals) >= 3) else vals
    if not trimmed:
        return ""
    normed = []
    for v in trimmed:
        if isinstance(v, float) and abs(v - round(v)) <= 1e-6:
            normed.append(str(int(round(v))))
        else:
            normed.append(str(v))
    if len(set(normed)) == 1:
        return normed[0]
    return "/".join(normed)


def _is_lower_better_field(field_name: str) -> bool:
    low = field_name.lower()
    return any(tok in low for tok in ("cooldown", "cd", "cost", "mana", "delay", "recharge"))


def diff_champion_bin(oc: dict, nc: dict) -> tuple[dict[str, list[dict]], list[dict], int, int]:
    """CommunityDragon .bin.json motor verilerini karşılaştırır."""
    obin = oc.get("bin_data", {})
    nbin = nc.get("bin_data", {})
    if not obin or not nbin:
        return {}, [], 0, 0

    slot_by_id: dict[str, str] = {}
    for slot, sp in zip(SPELL_KEYS, nc.get("spells", [])):
        if sp.get("id"):
            slot_by_id[sp["id"].lower()] = slot

    slot_bin_map: dict[str, list[dict]] = {}
    extra_changes: list[dict] = []
    extra_buff = 0
    extra_nerf = 0

    # 1) Alt karakter nitelikleri (ör. AnnieTibbers)
    o_subs = obin.get("sub_characters", {})
    n_subs = nbin.get("sub_characters", {})
    for sub_name in sorted(set(o_subs) & set(n_subs)):
        os_ = o_subs[sub_name]
        ns_ = n_subs[sub_name]
        for fld in sorted(set(os_) | set(ns_)):
            ov, nv = os_.get(fld), ns_.get(fld)
            if ov == nv:
                continue
            bp, np_ = compare_num_series(ov, nv, lower_is_better=False)
            extra_buff += bp
            extra_nerf += np_
            extra_changes.append({
                "group": sub_name,
                "field": STAT_LABELS.get(fld.lower(), fld),
                "before": str(ov),
                "after": str(nv),
            })

    # 2) Yetenek DataValues / mEffectAmount / mSpellCalculations
    o_sp = obin.get("spells", {})
    n_sp = nbin.get("spells", {})
    seen_slot_triples: set[tuple[str, str, str]] = set()
    unmapped_candidates: list[tuple[str, dict]] = []

    for sp_name in sorted(set(o_sp) & set(n_sp)):
        osp = o_sp[sp_name]
        nsp = n_sp[sp_name]
        mapped_slot = slot_by_id.get(sp_name.lower())
        is_ult = mapped_slot == "R"
        sp_entries: list[dict] = []

        for section_key in ("data_values", "effect_amounts", "calc_coeffs"):
            o_map = osp.get(section_key, {})
            n_map = nsp.get(section_key, {})
            for fname in sorted(set(o_map) | set(n_map)):
                ov = o_map.get(fname)
                nv = n_map.get(fname)
                if ov == nv:
                    continue
                b_str = format_rank_values(ov, is_ult=is_ult)
                a_str = format_rank_values(nv, is_ult=is_ult)
                if b_str == a_str:
                    continue
                lower_better = _is_lower_better_field(fname)
                bp, np_ = compare_num_series(
                    b_str,
                    a_str,
                    lower_is_better=lower_better,
                    allow_scalar_broadcast=(section_key != "calc_coeffs"),
                )
                sp_entries.append({
                    "field": fname,
                    "before": b_str,
                    "after": a_str,
                    "bp": bp,
                    "np": np_,
                })

        if sp_entries:
            if mapped_slot:
                slot_bin_map.setdefault(mapped_slot, []).extend(sp_entries)
                for ent in sp_entries:
                    seen_slot_triples.add((ent["field"], ent["before"], ent["after"]))
            else:
                for ent in sp_entries:
                    unmapped_candidates.append((sp_name, ent))

    for sp_name, ent in unmapped_candidates:
        triple = (ent["field"], ent["before"], ent["after"])
        if triple in seen_slot_triples:
            continue
        extra_buff += ent["bp"]
        extra_nerf += ent["np"]
        extra_changes.append({
            "group": sp_name,
            "field": ent["field"],
            "before": ent["before"],
            "after": ent["after"],
        })

    return slot_bin_map, extra_changes, extra_buff, extra_nerf


def diff_item_bin(oi: dict, ni: dict) -> tuple[list[dict], int, int]:
    """CommunityDragon eşya .bin.json motor verilerini karşılaştırır."""
    obin = oi.get("bin_data", {})
    nbin = ni.get("bin_data", {})
    if not obin or not nbin:
        return [], 0, 0

    diffs: list[dict] = []
    buff_pts = 0
    nerf_pts = 0
    for section_key in ("data_values", "calc_coeffs"):
        o_map = obin.get(section_key, {})
        n_map = nbin.get(section_key, {})
        for fname in sorted(set(o_map) | set(n_map)):
            ov = o_map.get(fname)
            nv = n_map.get(fname)
            if ov == nv:
                continue
            b_str = format_rank_values(ov) if isinstance(ov, list) else str(ov)
            a_str = format_rank_values(nv) if isinstance(nv, list) else str(nv)
            if b_str == a_str:
                continue
            lower_better = _is_lower_better_field(fname)
            bp, np_ = compare_num_series(
                b_str,
                a_str,
                lower_is_better=lower_better,
                allow_scalar_broadcast=(section_key != "calc_coeffs"),
            )
            buff_pts += bp
            nerf_pts += np_
            diffs.append({
                "field": fname,
                "before": b_str,
                "after": a_str,
            })
    return diffs, buff_pts, nerf_pts


def diff_champions(old_cache: dict, new_cache: dict, guide_champs: list[dict]) -> list[dict]:
    changes: list[dict] = []
    old_champs = old_cache.get("champions", {})
    new_champs = new_cache.get("champions", {})

    for ch in guide_champs:
        rid = ch["riot_id"]
        display_name = clean_riot_text(ch["name_html"])
        oc = old_champs.get(rid)
        nc = new_champs.get(rid)
        if not oc or not nc:
            continue

        stat_diffs: list[dict] = []
        o_stats = oc.get("stats", {})
        n_stats = nc.get("stats", {})
        for key in sorted(set(o_stats) | set(n_stats)):
            ov = o_stats.get(key)
            nv = n_stats.get(key)
            if isinstance(ov, (int, float)) and isinstance(nv, (int, float)):
                if abs(ov - nv) <= 1e-9:
                    continue
            elif ov == nv:
                continue
            stat_diffs.append({
                "field": key,
                "label": STAT_LABELS.get(key, key),
                "before": ov,
                "after": nv,
            })

        passive_diffs: dict | None = None
        o_pas = oc.get("passive", {})
        n_pas = nc.get("passive", {})
        o_p_name = o_pas.get("name", "")
        n_p_name = n_pas.get("name", "")
        o_p_desc = clean_riot_text(o_pas.get("description", ""))
        n_p_desc = clean_riot_text(n_pas.get("description", ""))
        if o_p_name != n_p_name or o_p_desc != n_p_desc:
            if o_p_name != n_p_name or extract_numbers(o_p_desc) != extract_numbers(n_p_desc):
                passive_diffs = {
                    "name": {"before": o_p_name, "after": n_p_name},
                    "description": {"before": o_p_desc, "after": n_p_desc},
                }

        slot_bin_map, extra_bin_changes, _, _ = diff_champion_bin(oc, nc)

        spell_diffs: list[dict] = []
        o_spells = oc.get("spells", [])
        n_spells = nc.get("spells", [])
        for idx, slot in enumerate(SPELL_KEYS):
            if idx >= len(o_spells) or idx >= len(n_spells):
                continue
            os_ = o_spells[idx]
            ns_ = n_spells[idx]
            s_changes: dict = {}
            for field in ("name", "cooldownBurn", "costBurn", "rangeBurn"):
                if os_.get(field) != ns_.get(field):
                    s_changes[field] = {"before": os_.get(field), "after": ns_.get(field)}

            o_eff = os_.get("effectBurn", [])
            n_eff = ns_.get("effectBurn", [])
            if o_eff != n_eff:
                eff_diffs = []
                max_len = max(len(o_eff), len(n_eff))
                for ei in range(1, max_len):
                    ov = o_eff[ei] if ei < len(o_eff) else None
                    nv = n_eff[ei] if ei < len(n_eff) else None
                    if ov != nv:
                        eff_diffs.append({"index": f"e{ei}", "before": ov, "after": nv})
                if eff_diffs:
                    s_changes["effectBurn"] = eff_diffs

            o_desc = clean_riot_text(os_.get("description", ""))
            n_desc = clean_riot_text(ns_.get("description", ""))
            if o_desc != n_desc:
                s_changes["description"] = {"before": o_desc, "after": n_desc}

            o_tip = clean_riot_text(os_.get("tooltip", ""))
            n_tip = clean_riot_text(ns_.get("tooltip", ""))
            if o_tip != n_tip:
                s_changes["tooltip"] = {"before": o_tip, "after": n_tip}

            if slot in slot_bin_map:
                eff_triples = {
                    (e["index"], str(e["before"]), str(e["after"]))
                    for e in s_changes.get("effectBurn", [])
                }
                filtered_bin = [
                    x for x in slot_bin_map[slot]
                    if (x["field"], x["before"], x["after"]) not in eff_triples
                ]
                if filtered_bin:
                    s_changes["bin_values"] = [
                        {"field": x["field"], "before": x["before"], "after": x["after"]}
                        for x in filtered_bin
                    ]

            if set(s_changes.keys()) <= {"description", "tooltip"} and all(
                extract_numbers(s_changes[k]["before"]) == extract_numbers(s_changes[k]["after"])
                for k in s_changes
            ):
                continue

            if s_changes:
                spell_diffs.append({
                    "slot": slot,
                    "name": ns_.get("name", os_.get("name", slot)),
                    "changes": s_changes,
                })

        if stat_diffs or passive_diffs or spell_diffs or extra_bin_changes:
            entry = {
                "id": ch["id"],
                "riot_id": rid,
                "display_name": display_name,
                "stats": stat_diffs,
                "passive": passive_diffs,
                "spells": spell_diffs,
            }
            if extra_bin_changes:
                entry["bin_changes"] = extra_bin_changes
            changes.append(entry)

    return changes


def format_from_ids(ids: list[str], items_dict: dict[str, dict]) -> list[str]:
    out = []
    for iid in ids:
        name = items_dict.get(iid, {}).get("name")
        out.append(f"{name} ({iid})" if name else str(iid))
    return out


def diff_items(old_cache: dict, new_cache: dict, item_map: dict) -> list[dict]:
    changes: list[dict] = []
    old_items = old_cache.get("items", {})
    new_items = new_cache.get("items", {})

    for iid, meta in item_map.get("items", {}).items():
        oi = old_items.get(iid)
        ni = new_items.get(iid)

        if oi is None and ni is None:
            continue
        if oi is None and ni is not None:
            changes.append({
                "item_id": iid,
                "official_name": ni.get("name", meta["official_name"]),
                "status": "added",
                "used_by_champions": meta.get("used_by_champions", []),
                "in_glossary": meta.get("in_glossary", False),
                "changes": {"gold_total": {"before": None, "after": ni.get("gold", {}).get("total")}},
            })
            continue
        if oi is not None and ni is None:
            changes.append({
                "item_id": iid,
                "official_name": oi.get("name", meta["official_name"]),
                "status": "removed",
                "used_by_champions": meta.get("used_by_champions", []),
                "in_glossary": meta.get("in_glossary", False),
                "changes": {"gold_total": {"before": oi.get("gold", {}).get("total"), "after": None}},
            })
            continue

        assert oi is not None and ni is not None
        item_changes: dict = {}

        if oi.get("name") != ni.get("name"):
            item_changes["name"] = {"before": oi.get("name"), "after": ni.get("name")}

        o_gold = oi.get("gold", {})
        n_gold = ni.get("gold", {})
        gold_diffs = {}
        for gk in ("total", "base", "sell"):
            if o_gold.get(gk) != n_gold.get(gk):
                gold_diffs[gk] = {"before": o_gold.get(gk), "after": n_gold.get(gk)}
        if gold_diffs:
            item_changes["gold"] = gold_diffs

        o_from = oi.get("from", [])
        n_from = ni.get("from", [])
        if o_from != n_from:
            item_changes["recipe_from"] = {
                "before": format_from_ids(o_from, old_items),
                "after": format_from_ids(n_from, new_items),
            }

        o_stats = oi.get("stats", {})
        n_stats = ni.get("stats", {})
        if o_stats != n_stats:
            item_changes["raw_stats"] = {"before": o_stats, "after": n_stats}

        o_stat_lines = extract_item_stats_lines(oi)
        n_stat_lines = extract_item_stats_lines(ni)
        if o_stat_lines != n_stat_lines:
            item_changes["stat_lines"] = {"before": o_stat_lines, "after": n_stat_lines}

        o_passive = extract_item_passive_text(oi)
        n_passive = extract_item_passive_text(ni)
        if o_passive != n_passive:
            item_changes["passive_text"] = {"before": o_passive, "after": n_passive}

        bin_item_diffs, _, _ = diff_item_bin(oi, ni)
        if bin_item_diffs:
            item_changes["bin_values"] = bin_item_diffs

        if set(item_changes.keys()) == {"passive_text"} and extract_numbers(o_passive) == extract_numbers(n_passive):
            item_changes = {}

        if item_changes:
            changes.append({
                "item_id": iid,
                "official_name": ni.get("name", meta["official_name"]),
                "status": "modified",
                "used_by_champions": meta.get("used_by_champions", []),
                "in_glossary": meta.get("in_glossary", False),
                "changes": item_changes,
            })

    return changes


def diff_all_champions(old_cache: dict, new_cache: dict, personal_riot_ids: set[str]) -> tuple[int, list[dict]]:
    old_champs = old_cache.get("champions", {})
    new_champs = new_cache.get("champions", {})
    common_ids = sorted(set(old_champs) & set(new_champs), key=lambda r: norm_tr_name(new_champs[r].get("name", r)))

    changes: list[dict] = []
    for rid in common_ids:
        oc = old_champs[rid]
        nc = new_champs[rid]
        total_buff = 0
        total_nerf = 0

        stat_diffs: list[dict] = []
        o_stats = oc.get("stats", {})
        n_stats = nc.get("stats", {})
        for key in sorted(set(o_stats) | set(n_stats)):
            ov = o_stats.get(key)
            nv = n_stats.get(key)
            if isinstance(ov, (int, float)) and isinstance(nv, (int, float)):
                if abs(ov - nv) <= 1e-9:
                    continue
            elif ov == nv:
                continue
            bp, np_ = compare_num_series(ov, nv, lower_is_better=False)
            total_buff += bp
            total_nerf += np_
            stat_diffs.append({
                "field": key,
                "label": STAT_LABELS.get(key, key),
                "before": ov,
                "after": nv,
            })

        passive_diffs: dict | None = None
        o_pas = oc.get("passive", {})
        n_pas = nc.get("passive", {})
        o_p_name = o_pas.get("name", "")
        n_p_name = n_pas.get("name", "")
        o_p_desc = clean_riot_text(o_pas.get("description", ""))
        n_p_desc = clean_riot_text(n_pas.get("description", ""))
        if o_p_name != n_p_name or o_p_desc != n_p_desc:
            if o_p_name != n_p_name or extract_numbers(o_p_desc) != extract_numbers(n_p_desc):
                bp, np_ = compare_num_series(o_p_desc, n_p_desc, lower_is_better=False)
                total_buff += bp
                total_nerf += np_
                passive_diffs = {
                    "name": {"before": o_p_name, "after": n_p_name},
                    "description": {"before": o_p_desc, "after": n_p_desc},
                }

        slot_bin_map, extra_bin_changes, bin_buff, bin_nerf = diff_champion_bin(oc, nc)
        total_buff += bin_buff
        total_nerf += bin_nerf

        spell_diffs: list[dict] = []
        o_spells = oc.get("spells", [])
        n_spells = nc.get("spells", [])
        for idx, slot in enumerate(SPELL_KEYS):
            if idx >= len(o_spells) or idx >= len(n_spells):
                continue
            os_ = o_spells[idx]
            ns_ = n_spells[idx]
            s_changes: dict = {}
            sp_buff = 0
            sp_nerf = 0

            for field in ("name", "cooldownBurn", "costBurn", "rangeBurn"):
                if os_.get(field) != ns_.get(field):
                    s_changes[field] = {"before": os_.get(field), "after": ns_.get(field)}
                    if field in ("cooldownBurn", "costBurn"):
                        bp, np_ = compare_num_series(
                            os_.get(field),
                            ns_.get(field),
                            lower_is_better=True,
                            allow_scalar_broadcast=True,
                        )
                    elif field == "rangeBurn":
                        bp, np_ = compare_num_series(
                            os_.get(field),
                            ns_.get(field),
                            lower_is_better=False,
                            allow_scalar_broadcast=True,
                        )
                    else:
                        bp, np_ = (0, 0)
                    sp_buff += bp
                    sp_nerf += np_

            o_eff = os_.get("effectBurn", [])
            n_eff = ns_.get("effectBurn", [])
            if o_eff != n_eff:
                eff_diffs = []
                max_len = max(len(o_eff), len(n_eff))
                for ei in range(1, max_len):
                    ov = o_eff[ei] if ei < len(o_eff) else None
                    nv = n_eff[ei] if ei < len(n_eff) else None
                    if ov != nv:
                        eff_diffs.append({"index": f"e{ei}", "before": ov, "after": nv})
                        bp, np_ = compare_num_series(
                            ov,
                            nv,
                            lower_is_better=False,
                            allow_scalar_broadcast=True,
                        )
                        sp_buff += bp
                        sp_nerf += np_
                if eff_diffs:
                    s_changes["effectBurn"] = eff_diffs

            if os_.get("datavalues") != ns_.get("datavalues"):
                s_changes["datavalues"] = {"before": os_.get("datavalues"), "after": ns_.get("datavalues")}

            if os_.get("vars") != ns_.get("vars"):
                s_changes["vars"] = {"before": os_.get("vars"), "after": ns_.get("vars")}

            o_desc = clean_riot_text(os_.get("description", ""))
            n_desc = clean_riot_text(ns_.get("description", ""))
            if o_desc != n_desc:
                s_changes["description"] = {"before": o_desc, "after": n_desc}

            o_tip = clean_riot_text(os_.get("tooltip", ""))
            n_tip = clean_riot_text(ns_.get("tooltip", ""))
            if o_tip != n_tip:
                s_changes["tooltip"] = {"before": o_tip, "after": n_tip}
                if "effectBurn" not in s_changes:
                    bp, np_ = compare_num_series(o_tip, n_tip, lower_is_better=False)
                    sp_buff += bp
                    sp_nerf += np_

            if slot in slot_bin_map:
                eff_triples = {
                    (e["index"], str(e["before"]), str(e["after"]))
                    for e in s_changes.get("effectBurn", [])
                }
                filtered_bin = [
                    x for x in slot_bin_map[slot]
                    if (x["field"], x["before"], x["after"]) not in eff_triples
                ]
                if filtered_bin:
                    s_changes["bin_values"] = [
                        {"field": x["field"], "before": x["before"], "after": x["after"]}
                        for x in filtered_bin
                    ]
                    sp_buff += sum(x["bp"] for x in filtered_bin)
                    sp_nerf += sum(x["np"] for x in filtered_bin)

            if set(s_changes.keys()) <= {"description", "tooltip"} and all(
                extract_numbers(s_changes[k]["before"]) == extract_numbers(s_changes[k]["after"])
                for k in s_changes
            ):
                continue

            if s_changes:
                total_buff += sp_buff
                total_nerf += sp_nerf
                spell_diffs.append({
                    "slot": slot,
                    "name": ns_.get("name", os_.get("name", slot)),
                    "direction": classify_direction(sp_buff, sp_nerf),
                    "changes": s_changes,
                })

        if stat_diffs or passive_diffs or spell_diffs or extra_bin_changes:
            entry = {
                "riot_id": rid,
                "name": nc.get("name", oc.get("name", rid)),
                "title": nc.get("title", ""),
                "tags": nc.get("tags", []),
                "direction": classify_direction(total_buff, total_nerf),
                "in_personal_pool": rid in personal_riot_ids,
                "stats": stat_diffs,
                "passive": passive_diffs,
                "spells": spell_diffs,
            }
            if extra_bin_changes:
                entry["bin_changes"] = extra_bin_changes
            changes.append(entry)

    return len(common_ids), changes


def _score_sr_item(item_id: str, item_obj: dict) -> tuple[int, int]:
    score = 0
    if item_obj.get("maps", {}).get("11") is True:
        score += 10000
    if not item_obj.get("requiredAlly") and not item_obj.get("requiredChampion"):
        score += 5000
    if item_id.isdigit() and 1000 <= int(item_id) <= 9999:
        score += 2000
    if item_obj.get("inStore", True) is not False:
        score += 500
    if item_obj.get("gold", {}).get("purchasable", False) is True:
        score += 250
    num_id = int(item_id) if item_id.isdigit() else 9999999
    return (score, -num_id)


def _select_sr_items(items_dict: dict[str, dict]) -> dict[str, tuple[str, dict]]:
    best_by_name: dict[str, tuple[str, dict, tuple[int, int]]] = {}
    for iid, obj in items_dict.items():
        if obj.get("maps", {}).get("11") is not True:
            continue
        if obj.get("requiredAlly") or obj.get("requiredChampion"):
            continue
        if obj.get("inStore", True) is False:
            continue
        if obj.get("gold", {}).get("purchasable", False) is not True:
            continue
        name = obj.get("name", "").strip()
        if not name:
            continue
        nk = norm_tr_name(name)
        sc = _score_sr_item(iid, obj)
        if nk not in best_by_name or sc > best_by_name[nk][2]:
            best_by_name[nk] = (iid, obj, sc)
    return {iid: (nk, obj) for nk, (iid, obj, _) in best_by_name.items()}


def diff_all_sr_items(old_cache: dict, new_cache: dict, personal_item_ids: set[str]) -> tuple[int, list[dict]]:
    old_items = old_cache.get("items", {})
    new_items = new_cache.get("items", {})

    old_sr = _select_sr_items(old_items)
    new_sr = _select_sr_items(new_items)
    all_ids = sorted(set(old_sr) | set(new_sr), key=lambda iid: int(iid) if iid.isdigit() else 9999999)

    changes: list[dict] = []
    for iid in all_ids:
        oi = old_sr.get(iid, (None, None))[1]
        ni = new_sr.get(iid, (None, None))[1]
        if oi is None and ni is None:
            continue
        if oi is None and ni is not None:
            changes.append({
                "item_id": iid,
                "name": ni.get("name", iid),
                "status": "added",
                "direction": "adjustment",
                "in_personal_pool": iid in personal_item_ids,
                "changes": {"gold_total": {"before": None, "after": ni.get("gold", {}).get("total")}},
            })
            continue
        if oi is not None and ni is None:
            changes.append({
                "item_id": iid,
                "name": oi.get("name", iid),
                "status": "removed",
                "direction": "adjustment",
                "in_personal_pool": iid in personal_item_ids,
                "changes": {"gold_total": {"before": oi.get("gold", {}).get("total"), "after": None}},
            })
            continue

        assert oi is not None and ni is not None
        item_changes: dict = {}
        buff_pts = 0
        nerf_pts = 0

        if oi.get("name") != ni.get("name"):
            item_changes["name"] = {"before": oi.get("name"), "after": ni.get("name")}

        o_gold = oi.get("gold", {})
        n_gold = ni.get("gold", {})
        gold_diffs = {}
        for gk in ("total", "base", "sell"):
            if o_gold.get(gk) != n_gold.get(gk):
                gold_diffs[gk] = {"before": o_gold.get(gk), "after": n_gold.get(gk)}
                if gk == "total":
                    bp, np_ = compare_num_series(o_gold.get(gk), n_gold.get(gk), lower_is_better=True)
                    buff_pts += bp
                    nerf_pts += np_
        if gold_diffs:
            item_changes["gold"] = gold_diffs

        o_from = oi.get("from", [])
        n_from = ni.get("from", [])
        if o_from != n_from:
            item_changes["recipe_from"] = {
                "before": format_from_ids(o_from, old_items),
                "after": format_from_ids(n_from, new_items),
            }

        o_stats = oi.get("stats", {})
        n_stats = ni.get("stats", {})
        if o_stats != n_stats:
            item_changes["raw_stats"] = {"before": o_stats, "after": n_stats}
            for sk in set(o_stats) | set(n_stats):
                bp, np_ = compare_num_series(o_stats.get(sk, 0), n_stats.get(sk, 0), lower_is_better=False)
                buff_pts += bp
                nerf_pts += np_

        o_stat_lines = extract_item_stats_lines(oi)
        n_stat_lines = extract_item_stats_lines(ni)
        if o_stat_lines != n_stat_lines:
            item_changes["stat_lines"] = {"before": o_stat_lines, "after": n_stat_lines}

        o_passive = extract_item_passive_text(oi)
        n_passive = extract_item_passive_text(ni)
        if o_passive != n_passive:
            item_changes["passive_text"] = {"before": o_passive, "after": n_passive}
            bp, np_ = compare_num_series(o_passive, n_passive, lower_is_better=False)
            buff_pts += bp
            nerf_pts += np_

        bin_item_diffs, b_bp, b_np = diff_item_bin(oi, ni)
        if bin_item_diffs:
            item_changes["bin_values"] = bin_item_diffs
            buff_pts += b_bp
            nerf_pts += b_np

        if set(item_changes.keys()) == {"passive_text"} and extract_numbers(o_passive) == extract_numbers(n_passive):
            item_changes = {}

        if item_changes:
            changes.append({
                "item_id": iid,
                "name": ni.get("name", iid),
                "status": "modified",
                "direction": classify_direction(buff_pts, nerf_pts),
                "in_personal_pool": iid in personal_item_ids,
                "changes": item_changes,
            })

    changes.sort(key=lambda c: norm_tr_name(c["name"]))
    return len(new_sr), changes


def render_markdown(diff_report: dict, guide_champs: list[dict]) -> str:
    meta = diff_report["meta"]
    champ_changes = diff_report["champions"]
    item_changes = diff_report["items"]
    changed_rids = {c["riot_id"] for c in champ_changes}

    lines: list[str] = [
        f"# Yama Fark Raporu: {meta['old_version']} → {meta['new_version']}",
        "",
        f"- **Oluşturulma:** `{meta['generated_at']}`",
        f"- **İncelenen Şampiyon:** {meta['checked_champions']} | **Değişen Şampiyon:** {meta['changed_champions']}",
        f"- **İncelenen Rehber Eşyası:** {meta['checked_items']} | **Değişen Eşya:** {meta['changed_items']}",
        "",
        "## 1. 13 Şampiyonluk Havuz Değişiklikleri",
        "",
    ]

    if not champ_changes:
        lines.append(f"> `{meta['old_version']} → {meta['new_version']}` geçişinde havuzdaki 13 şampiyonda değişiklik bulunmadı.")
        lines.append("")
    else:
        for ch in champ_changes:
            lines.append(f"### {ch['display_name']} (`{ch['riot_id']}`)")
            lines.append("")
            if ch["stats"]:
                lines.append("- **Taban Nitelikler:**")
                for st in ch["stats"]:
                    lines.append(f"  - {st['label']} (`{st['field']}`): `{st['before']}` → `{st['after']}`")
            if ch["passive"]:
                p = ch["passive"]
                lines.append(f"- **Pasif ({p['name']['after']}):**")
                if p["name"]["before"] != p["name"]["after"]:
                    lines.append(f"  - İsim: `{p['name']['before']}` → `{p['name']['after']}`")
                if p["description"]["before"] != p["description"]["after"]:
                    lines.append(f"  - Eski: {p['description']['before']}")
                    lines.append(f"  - Yeni: {p['description']['after']}")
            for sp in ch["spells"]:
                lines.append(f"- **{sp['slot']} — {sp['name']}:**")
                sc = sp["changes"]
                if "cooldownBurn" in sc:
                    lines.append(f"  - Bekleme Süresi: `{sc['cooldownBurn']['before']}` → `{sc['cooldownBurn']['after']}`")
                if "costBurn" in sc:
                    lines.append(f"  - Bedel: `{sc['costBurn']['before']}` → `{sc['costBurn']['after']}`")
                if "rangeBurn" in sc:
                    lines.append(f"  - Menzil: `{sc['rangeBurn']['before']}` → `{sc['rangeBurn']['after']}`")
                if "effectBurn" in sc:
                    eff_str = ", ".join(f"{e['index']}: `{e['before']}` → `{e['after']}`" for e in sc["effectBurn"])
                    lines.append(f"  - Sayısal Değerler (`effectBurn`): {eff_str}")
                if "bin_values" in sc:
                    bv_str = ", ".join(f"{bv['field']}: `{bv['before']}` → `{bv['after']}`" for bv in sc["bin_values"])
                    lines.append(f"  - Motor Değerleri (`bin`): {bv_str}")
                if "description" in sc:
                    lines.append(f"  - Açıklama (Eski): {sc['description']['before']}")
                    lines.append(f"  - Açıklama (Yeni): {sc['description']['after']}")
                if "tooltip" in sc:
                    lines.append(f"  - Ayrıntı (Eski): {sc['tooltip']['before']}")
                    lines.append(f"  - Ayrıntı (Yeni): {sc['tooltip']['after']}")
            if ch.get("bin_changes"):
                bc_str = ", ".join(f"{bc['group']}.{bc['field']}: `{bc['before']}` → `{bc['after']}`" for bc in ch["bin_changes"])
                lines.append(f"- **Alt Karakter / Ek Motor Değerleri:** {bc_str}")
            lines.append("")

    lines.append("## 2. Rehber Eşyaları Değişiklikleri")
    lines.append("")

    if not item_changes:
        lines.append(f"> `{meta['old_version']} → {meta['new_version']}` geçişinde rehberde geçen eşyalarda değişiklik bulunmadı.")
        lines.append("")
    else:
        for it in item_changes:
            champs_str = ", ".join(it["used_by_champions"]) if it["used_by_champions"] else "Genel Sözlük"
            lines.append(f"### {it['official_name']} (`{it['item_id']}`) — Etkilenenler: {champs_str}")
            lines.append("")
            ic = it["changes"]
            if it["status"] != "modified":
                lines.append(f"- **Durum:** `{it['status']}` (`{ic['gold_total']['before']}` → `{ic['gold_total']['after']}`)")
            if "name" in ic:
                lines.append(f"- **İsim:** `{ic['name']['before']}` → `{ic['name']['after']}`")
            if "gold" in ic:
                g_parts = [f"{k}: `{v['before']}` → `{v['after']}`" for k, v in ic["gold"].items()]
                lines.append(f"- **Altın:** {', '.join(g_parts)}")
            if "recipe_from" in ic:
                lines.append(f"- **Tarif (Eski):** {', '.join(ic['recipe_from']['before']) or 'Yok'}")
                lines.append(f"- **Tarif (Yeni):** {', '.join(ic['recipe_from']['after']) or 'Yok'}")
            if "stat_lines" in ic:
                lines.append(f"- **Nitelikler (Eski):** {' / '.join(ic['stat_lines']['before']) or 'Yok'}")
                lines.append(f"- **Nitelikler (Yeni):** {' / '.join(ic['stat_lines']['after']) or 'Yok'}")
            elif "raw_stats" in ic:
                lines.append(f"- **Ham Nitelikler:** `{ic['raw_stats']['before']}` → `{ic['raw_stats']['after']}`")
            if "passive_text" in ic:
                lines.append(f"- **Pasif/Aktif (Eski):** {ic['passive_text']['before']}")
                lines.append(f"- **Pasif/Aktif (Yeni):** {ic['passive_text']['after']}")
            if "bin_values" in ic:
                bv_str = ", ".join(f"{bv['field']}: `{bv['before']}` → `{bv['after']}`" for bv in ic["bin_values"])
                lines.append(f"- **Motor Değerleri (`bin`):** {bv_str}")
            lines.append("")

    unchanged = [clean_riot_text(ch["name_html"]) for ch in guide_champs if ch["riot_id"] not in changed_rids]
    lines.append("## 3. Değişiklik Olmayan Havuz Şampiyonları")
    lines.append("")
    lines.append(", ".join(unchanged) if unchanged else "Yok (tüm şampiyonlar değişti).")
    lines.append("")
    return "\n".join(lines)


def pick_default_versions() -> tuple[str, str]:
    files = sorted(CACHE_DIR.glob("*.json"), key=lambda p: version_sort_key(p.stem))
    if len(files) < 2:
        raise FileNotFoundError("Karşılaştırma için data/riot_cache altında en az 2 yama dosyası bulunmalıdır.")
    return files[-2].stem, files[-1].stem


def main() -> None:
    parser = argparse.ArgumentParser(description="İki yama önbelleğini karşılaştır")
    parser.add_argument("--old", help="Eski yama sürümü (ör. 16.22.1)")
    parser.add_argument("--new", help="Yeni yama sürümü (ör. 16.23.1)")
    args = parser.parse_args()

    if args.old and args.new:
        old_ver, new_ver = args.old, args.new
    else:
        old_ver, new_ver = pick_default_versions()

    old_cache = json.loads((CACHE_DIR / f"{old_ver}.json").read_text(encoding="utf-8"))
    new_cache = json.loads((CACHE_DIR / f"{new_ver}.json").read_text(encoding="utf-8"))
    champions_data = json.loads(CHAMPIONS_JSON.read_text(encoding="utf-8"))
    item_map = json.loads(ITEM_MAP_JSON.read_text(encoding="utf-8"))

    champ_changes = diff_champions(old_cache, new_cache, champions_data["champions"])
    item_changes = diff_items(old_cache, new_cache, item_map)
    has_personal = bool(champ_changes or item_changes)

    personal_rids = {ch["riot_id"] for ch in champions_data["champions"]}
    personal_iids = set(item_map.get("items", {}).keys())
    checked_all_champs, global_champs = diff_all_champions(old_cache, new_cache, personal_rids)
    checked_all_items, global_items = diff_all_sr_items(old_cache, new_cache, personal_iids)
    has_global = bool(global_champs or global_items)

    now_iso = datetime.now(timezone.utc).isoformat()
    diff_report = {
        "meta": {
            "old_version": old_ver,
            "new_version": new_ver,
            "generated_at": now_iso,
            "checked_champions": len(champions_data["champions"]),
            "changed_champions": len(champ_changes),
            "checked_items": len(item_map.get("items", {})),
            "changed_items": len(item_changes),
            "has_personal_changes": has_personal,
        },
        "champions": champ_changes,
        "items": item_changes,
    }

    global_report = {
        "meta": {
            "old_version": old_ver,
            "new_version": new_ver,
            "guide_patch": dd_version_to_guide_patch(new_ver),
            "generated_at": now_iso,
            "checked_champions": checked_all_champs,
            "changed_champions": len(global_champs),
            "buff_champions": sum(1 for c in global_champs if c["direction"] == "buff"),
            "nerf_champions": sum(1 for c in global_champs if c["direction"] == "nerf"),
            "adjustment_champions": sum(1 for c in global_champs if c["direction"] == "adjustment"),
            "checked_items": checked_all_items,
            "changed_items": len(global_items),
            "buff_items": sum(1 for i in global_items if i["direction"] == "buff"),
            "nerf_items": sum(1 for i in global_items if i["direction"] == "nerf"),
            "adjustment_items": sum(1 for i in global_items if i["direction"] == "adjustment"),
            "has_global_changes": has_global,
        },
        "champions": global_champs,
        "items": global_items,
    }

    md_text = render_markdown(diff_report, champions_data["champions"])

    DIFF_JSON.write_text(json.dumps(diff_report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    DIFF_MD.write_text(md_text, encoding="utf-8")
    GLOBAL_DIFF_JSON.write_text(json.dumps(global_report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(
        f"Karşılaştırma tamamlandı: {old_ver} -> {new_ver} | "
        f"Kişisel: {len(champ_changes)}/13 şampiyon, {len(item_changes)}/{len(item_map.get('items', {}))} eşya | "
        f"Genel: {len(global_champs)}/{checked_all_champs} şampiyon, {len(global_items)}/{checked_all_items} eşya"
    )
    print(f"Yazıldı: {DIFF_JSON.relative_to(ROOT)}, {DIFF_MD.relative_to(ROOT)} ve {GLOBAL_DIFF_JSON.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
