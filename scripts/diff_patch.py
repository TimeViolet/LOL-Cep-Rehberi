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
    s = unescape(s)
    s = " ".join(s.split())
    s = re.sub(r"(\s*\|\s*)+", " | ", s).strip(" |")
    return s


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
            passive_diffs = {
                "name": {"before": o_p_name, "after": n_p_name},
                "description": {"before": o_p_desc, "after": n_p_desc},
            }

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

            if s_changes:
                spell_diffs.append({
                    "slot": slot,
                    "name": ns_.get("name", os_.get("name", slot)),
                    "changes": s_changes,
                })

        if stat_diffs or passive_diffs or spell_diffs:
            changes.append({
                "id": ch["id"],
                "riot_id": rid,
                "display_name": display_name,
                "stats": stat_diffs,
                "passive": passive_diffs,
                "spells": spell_diffs,
            })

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
                if "description" in sc:
                    lines.append(f"  - Açıklama (Eski): {sc['description']['before']}")
                    lines.append(f"  - Açıklama (Yeni): {sc['description']['after']}")
                if "tooltip" in sc:
                    lines.append(f"  - Ayrıntı (Eski): {sc['tooltip']['before']}")
                    lines.append(f"  - Ayrıntı (Yeni): {sc['tooltip']['after']}")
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

    diff_report = {
        "meta": {
            "old_version": old_ver,
            "new_version": new_ver,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "checked_champions": len(champions_data["champions"]),
            "changed_champions": len(champ_changes),
            "checked_items": len(item_map.get("items", {})),
            "changed_items": len(item_changes),
        },
        "champions": champ_changes,
        "items": item_changes,
    }

    md_text = render_markdown(diff_report, champions_data["champions"])

    DIFF_JSON.write_text(json.dumps(diff_report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    DIFF_MD.write_text(md_text, encoding="utf-8")

    print(
        f"Karşılaştırma tamamlandı: {old_ver} -> {new_ver} | "
        f"Değişen şampiyon: {len(champ_changes)}/13 | "
        f"Değişen eşya: {len(item_changes)}/{len(item_map.get('items', {}))}"
    )
    print(f"Yazıldı: {DIFF_JSON.relative_to(ROOT)} ve {DIFF_MD.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
