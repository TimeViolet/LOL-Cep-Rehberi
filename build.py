"""templates/base.html + data/*.json -> dist/index.html derleme ve DOM doğrulama betiği."""

from __future__ import annotations

import argparse
import json
import sys
from html import escape
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOURCE_HTML = ROOT / "source_v64.html"
TEMPLATE_PATH = ROOT / "templates" / "base.html"
CHAMPIONS_JSON = ROOT / "data" / "champions.json"
GLOSSARY_JSON = ROOT / "data" / "glossary.json"
GLOBAL_DIFF_JSON = ROOT / "data" / "global_patch_diff.json"
META_HISTORY_JSON = ROOT / "data" / "meta_history.json"
DIST_HTML = ROOT / "dist" / "index.html"

VALID_DIRECTIONS = {"buff", "nerf", "adjustment"}
REQUIRED_META_ROLES = ("top", "jungle", "mid", "bot", "support")
MAX_META_PATCHES = 10


EXPECTED_RIOT_IDS = [
    "DrMundo",
    "Mordekaiser",
    "Nasus",
    "Vi",
    "Viego",
    "Briar",
    "Diana",
    "Sylas",
    "Talon",
    "Jhin",
    "Samira",
    "Nilah",
    "Morgana",
]


def validate_data(
    champions_data: dict,
    glossary_data: dict,
    global_diff_data: dict,
    meta_history_data: dict,
) -> None:
    ban_items = champions_data.get("master_ban_pool", {}).get("items", [])
    if len(ban_items) != 4:
        raise ValueError(f"Ortak ban havuzu 4 madde olmalı, {len(ban_items)} bulundu.")

    champs = champions_data.get("champions", [])
    if len(champs) != 13:
        raise ValueError(f"13 şampiyon bekleniyor, {len(champs)} bulundu.")

    required_sections = ("select", "runes", "vamp", "items", "combos", "early", "win")
    for idx, ch in enumerate(champs, 1):
        if ch.get("id") != idx:
            raise ValueError(f"Şampiyon ID sırası bozuk: beklenen {idx}, gelen {ch.get('id')}")
        expected_riot_id = EXPECTED_RIOT_IDS[idx - 1]
        if ch.get("riot_id") != expected_riot_id:
            raise ValueError(
                f"{ch.get('name_html')} için riot_id uyuşmazlığı: beklenen {expected_riot_id!r}, gelen {ch.get('riot_id')!r}"
            )
        if len(ch.get("mini_tabs", [])) != 8:
            raise ValueError(f"{ch.get('name_html')} için 8 mini sekme bekleniyor.")
        secs = ch.get("sections", {})
        for key in required_sections:
            if not secs.get(key):
                raise ValueError(f"{ch.get('name_html')} için '{key}' bölümü eksik.")

    g_secs = glossary_data.get("sections", [])
    if len(g_secs) != 17:
        raise ValueError(f"Genel Sözlükte 17 bölüm (0-16) bekleniyor, {len(g_secs)} bulundu.")

    # Genel yama farkı doğrulaması
    if not isinstance(global_diff_data.get("meta"), dict):
        raise ValueError("global_patch_diff.json içinde 'meta' sözlüğü eksik.")
    for group_key in ("champions", "items"):
        entries = global_diff_data.get(group_key)
        if not isinstance(entries, list):
            raise ValueError(f"global_patch_diff.json içinde '{group_key}' listesi eksik.")
        for item in entries:
            if item.get("direction") not in VALID_DIRECTIONS:
                raise ValueError(f"Geçersiz yön değeri ({group_key}): {item.get('direction')!r}")

    # Meta arşivi doğrulaması
    patches = meta_history_data.get("patches")
    if not isinstance(patches, list) or not patches:
        raise ValueError("meta_history.json içinde en az 1 yama kaydı bulunmalıdır.")
    if len(patches) > MAX_META_PATCHES:
        raise ValueError(f"meta_history.json en fazla {MAX_META_PATCHES} yama tutabilir, {len(patches)} bulundu.")
    for p in patches:
        roles = p.get("roles", {})
        for rk in REQUIRED_META_ROLES:
            if rk not in roles:
                raise ValueError(f"Meta kaydında ({p.get('patch')}) '{rk}' rolü eksik.")
        for lk in ("winners", "losers", "item_class_shifts"):
            if not isinstance(p.get(lk), list) or not p[lk]:
                raise ValueError(f"Meta kaydında ({p.get('patch')}) '{lk}' listesi eksik/boş.")
        if not p.get("consecutive_trend"):
            raise ValueError(f"Meta kaydında ({p.get('patch')}) 'consecutive_trend' eksik.")


def render_ban_banner(ban_pool: dict) -> str:
    style_attr = f' style="{escape(ban_pool["toggle_style"], quote=True)}"' if ban_pool.get("toggle_style") else ""
    items_html = "\n".join(
        f'        <div class="{escape(item["class"], quote=True)}">{item["html"]}</div>'
        for item in ban_pool["items"]
    )
    return (
        '    <details class="master-ban-banner">\n'
        "      <summary>\n"
        f'        <span>{ban_pool["summary_title_html"]}</span>\n'
        f'        <span{style_attr}>{ban_pool["toggle_hint_html"]}</span>\n'
        "      </summary>\n"
        '      <div class="master-ban-grid">\n'
        f"{items_html}\n"
        "      </div>\n"
        "    </details>"
    )


def render_champion_card(ch: dict) -> str:
    radios = []
    labels = []
    for tab in ch["mini_tabs"]:
        checked = " checked" if tab.get("checked") else ""
        radios.append(
            f'      <input type="radio" name="{escape(tab["name"], quote=True)}" '
            f'id="{escape(tab["id"], quote=True)}" class="{escape(tab["input_class"], quote=True)}"{checked} />'
        )
        labels.append(
            f'        <label for="{escape(tab.get("label_for", tab["id"]), quote=True)}" '
            f'class="{escape(tab["label_class"], quote=True)}">{tab["label_html"]}</label>'
        )

    pills = "\n".join(
        f'          <span class="{escape(p["class"], quote=True)}">{p["html"]}</span>'
        for p in ch["quick_meta"]
    )

    secs = ch["sections"]
    sel = secs["select"]
    rune_rows = []
    for row in sel["rune_scenarios"]:
        b_style = f' style="{escape(row["badge_style"], quote=True)}"' if row.get("badge_style") else ""
        rune_rows.append(
            f'              <div class="{escape(row["row_class"], quote=True)}">'
            f'<span class="{escape(row["badge_class"], quote=True)}"{b_style}>{row["badge_html"]}</span>'
            f'{row["rest_html"]}</div>'
        )
    builds_html = "\n".join(
        f'            <div class="{escape(b["row_class"], quote=True)}">{b["html"]}</div>'
        for b in sel["builds"]
    )

    run = secs["runes"]
    run_items = "\n".join(
        f'            <div class="{escape(it["box_class"], quote=True)}">{it["html"]}</div>'
        for it in run["items"]
    )

    vmp = secs["vamp"]
    vmp_items = "\n".join(
        f'            <div class="{escape(it["box_class"], quote=True)}">{it["html"]}</div>'
        for it in vmp["items"]
    )

    itm = secs["items"]
    itm_boxes = "\n".join(
        f'            <div class="{escape(b["box_class"], quote=True)}">{b["html"]}</div>'
        for b in itm["boxes"]
    )

    cmb = secs["combos"]
    cmb_rows = "\n".join(
        f'            <div>{c["label_html"]}<div class="combo-box">{c["combo_html"]}</div></div>'
        for c in cmb["combos"]
    )

    ear = secs["early"]
    win = secs["win"]

    return "\n".join([
        f'    <article class="{escape(ch["card_class"], quote=True)}">',
        *radios,
        '      <div class="card-header">',
        '        <div class="champ-title-group">',
        f'          <span class="role-badge">{ch["role_badge_html"]}</span>',
        f'          <h2 class="champ-name">{ch["name_html"]}</h2>',
        '        </div>',
        '        <div class="quick-meta">',
        pills,
        '        </div>',
        '      </div>',
        '      <div class="card-mini-tabs">',
        *labels,
        '      </div>',
        '      <div class="card-body">',
        f'        <div class="{escape(sel["section_class"], quote=True)}">',
        f'          <div class="{escape(sel["title_class"], quote=True)}">{sel["title_html"]}</div>',
        '          <div class="info-grid">',
        f'            <div class="draft-rule-box">{sel["draft_rule_html"]}</div>',
        '            <div class="rune-scen-group">',
        *rune_rows,
        '            </div>',
        builds_html,
        '          </div>',
        '        </div>',
        f'        <div class="{escape(run["section_class"], quote=True)}">',
        f'          <div class="{escape(run["title_class"], quote=True)}">{run["title_html"]}</div>',
        '          <div class="rune-why-list">',
        run_items,
        '          </div>',
        '        </div>',
        f'        <div class="{escape(vmp["section_class"], quote=True)}">',
        f'          <div class="{escape(vmp["title_class"], quote=True)}">{vmp["title_html"]}</div>',
        '          <div class="vamp-why-list">',
        vmp_items,
        '          </div>',
        '        </div>',
        f'        <div class="{escape(itm["section_class"], quote=True)}">',
        f'          <div class="{escape(itm["title_class"], quote=True)}">{itm["title_html"]}</div>',
        '          <div class="item-why-list">',
        itm_boxes,
        '          </div>',
        '        </div>',
        f'        <div class="{escape(cmb["section_class"], quote=True)}">',
        f'          <div class="{escape(cmb["title_class"], quote=True)}">{cmb["title_html"]}</div>',
        '          <div class="info-grid">',
        cmb_rows,
        f'            <div class="info-row">{cmb["note_html"]}</div>',
        f'            <div class="wall-box">{cmb["wall_html"]}</div>',
        '          </div>',
        '        </div>',
        f'        <div class="{escape(ear["section_class"], quote=True)}">',
        f'          <div class="{escape(ear["title_class"], quote=True)}">{ear["title_html"]}</div>',
        '          <div class="info-grid">',
        f'            <div class="spike-box">{ear["spike_html"]}</div>',
        f'            <div class="gold-box">{ear["gold_html"]}</div>',
        f'            <div class="wave-box">{ear["wave_html"]}</div>',
        f'            <div class="vision-box">{ear["vision_html"]}</div>',
        '            <div class="early-grid">',
        f'              <div class="do-box">{ear["do_html"]}</div>',
        f'              <div class="dont-box">{ear["dont_html"]}</div>',
        '            </div>',
        '          </div>',
        '        </div>',
        f'        <div class="{escape(win["section_class"], quote=True)}">',
        f'          <div class="{escape(win["title_class"], quote=True)}">{win["title_html"]}</div>',
        '          <div class="win-box">',
        f'            <span class="win-role-tag">{win["role_tag_html"]}</span>',
        f'            <div>{win["points"][0]}</div>',
        f'            <div>{win["points"][1]}</div>',
        f'            <div class="bounty-box">{win["bounty_html"]}</div>',
        '          </div>',
        '        </div>',
        '      </div>',
        '    </article>',
    ])


def render_glossary_card(glossary: dict) -> str:
    sec_blocks = []
    for sec in glossary["sections"]:
        item_lines = []
        for it in sec["items"]:
            cls_attr = f' class="{escape(it["class"], quote=True)}"' if it.get("class") else ""
            sty_attr = f' style="{escape(it["style"], quote=True)}"' if it.get("style") else ""
            tag = it["tag"]
            item_lines.append(f'            <{tag}{cls_attr}{sty_attr}>{it["html"]}</{tag}>')
        sec_blocks.append("\n".join([
            f'        <div class="{escape(sec["section_class"], quote=True)}">',
            f'          <div class="{escape(sec["title_class"], quote=True)}">{sec["title_html"]}</div>',
            f'          <div class="{escape(sec["container_class"], quote=True)}">',
            *item_lines,
            '          </div>',
            '        </div>',
        ]))

    return "\n".join([
        f'    <article class="{escape(glossary["card_class"], quote=True)}">',
        '      <div class="card-header">',
        '        <div class="champ-title-group">',
        f'          <span class="role-badge">{glossary["role_badge_html"]}</span>',
        f'          <h2 class="champ-name">{glossary["title_html"]}</h2>',
        '        </div>',
        '      </div>',
        '      <div class="card-body">',
        "\n\n".join(sec_blocks),
        '      </div>',
        '    </article>',
    ])


def _norm_search(text: str) -> str:
    return " ".join(text.replace("İ", "i").replace("I", "ı").lower().split())


def _dir_badge_html(direction: str) -> str:
    labels = {
        "buff": ("dir-badge-buff", "🟢 Buff"),
        "nerf": ("dir-badge-nerf", "🔴 Nerf"),
        "adjustment": ("dir-badge-adjustment", "🟡 Düzenleme"),
    }
    cls, txt = labels.get(direction, ("dir-badge-adjustment", "🟡 Düzenleme"))
    return f'<span class="dir-badge {cls}">{txt}</span>'


def render_patch_notes_panel(global_diff: dict) -> str:
    meta = global_diff.get("meta", {})
    champs = global_diff.get("champions", [])
    items = global_diff.get("items", [])
    guide_patch = escape(str(meta.get("guide_patch", meta.get("new_version", ""))))
    old_ver = escape(str(meta.get("old_version", "")))
    new_ver = escape(str(meta.get("new_version", "")))
    total_count = len(champs) + len(items)

    cards_html: list[str] = []
    for ch in champs:
        direction = ch.get("direction", "adjustment")
        lines: list[str] = []
        for st in ch.get("stats", []):
            lines.append(
                f'<div><strong>{escape(str(st.get("label", st.get("field", ""))))}:</strong> '
                f'<span class="pec-val-old">{escape(str(st.get("before")))}</span> &rarr; '
                f'<span class="pec-val-new">{escape(str(st.get("after")))}</span></div>'
            )
        if ch.get("passive"):
            pas = ch["passive"]
            p_name = escape(str(pas.get("name", {}).get("after") or pas.get("name", {}).get("before") or "Pasif"))
            lines.append(
                f'<div><strong>Pasif ({p_name}):</strong> '
                f'<span class="pec-val-old">{escape(str(pas.get("description", {}).get("before", ""))[:180])}</span> &rarr; '
                f'<span class="pec-val-new">{escape(str(pas.get("description", {}).get("after", ""))[:180])}</span></div>'
            )
        for sp in ch.get("spells", []):
            sc = sp.get("changes", {})
            parts: list[str] = []
            if "cooldownBurn" in sc:
                parts.append(f'BS: <span class="pec-val-old">{escape(str(sc["cooldownBurn"]["before"]))}</span> &rarr; <span class="pec-val-new">{escape(str(sc["cooldownBurn"]["after"]))}</span>')
            if "costBurn" in sc:
                parts.append(f'Bedel: <span class="pec-val-old">{escape(str(sc["costBurn"]["before"]))}</span> &rarr; <span class="pec-val-new">{escape(str(sc["costBurn"]["after"]))}</span>')
            if "rangeBurn" in sc:
                parts.append(f'Menzil: <span class="pec-val-old">{escape(str(sc["rangeBurn"]["before"]))}</span> &rarr; <span class="pec-val-new">{escape(str(sc["rangeBurn"]["after"]))}</span>')
            if "effectBurn" in sc:
                eff_txt = ", ".join(
                    f'{escape(str(e["index"]))}: <span class="pec-val-old">{escape(str(e["before"]))}</span> &rarr; <span class="pec-val-new">{escape(str(e["after"]))}</span>'
                    for e in sc["effectBurn"]
                )
                parts.append(eff_txt)
            if "bin_values" in sc:
                bv_txt = ", ".join(
                    f'{escape(str(bv["field"]))}: <span class="pec-val-old">{escape(str(bv["before"]))}</span> &rarr; <span class="pec-val-new">{escape(str(bv["after"]))}</span>'
                    for bv in sc["bin_values"]
                )
                parts.append(bv_txt)
            if not parts and "tooltip" in sc:
                parts.append(
                    f'<span class="pec-val-old">{escape(str(sc["tooltip"]["before"])[:140])}</span> &rarr; '
                    f'<span class="pec-val-new">{escape(str(sc["tooltip"]["after"])[:140])}</span>'
                )
            elif not parts and "description" in sc:
                parts.append("Yetenek açıklaması güncellendi.")
            lines.append(f'<div><strong>{escape(str(sp.get("slot", "")))} — {escape(str(sp.get("name", "")))}:</strong> {" | ".join(parts)}</div>')
        for bc in ch.get("bin_changes", []):
            lines.append(
                f'<div><strong>{escape(str(bc.get("group", "")))} ({escape(str(bc.get("field", "")))}):</strong> '
                f'<span class="pec-val-old">{escape(str(bc.get("before")))}</span> &rarr; '
                f'<span class="pec-val-new">{escape(str(bc.get("after")))}</span></div>'
            )

        pool_badge = '<span class="pool-badge">⭐ Havuzda</span>' if ch.get("in_personal_pool") else ""
        tags_txt = " ".join(ch.get("tags", []))
        search_key = _norm_search(f"{ch.get('name', '')} {ch.get('riot_id', '')} {tags_txt} {' '.join(sp.get('name', '') for sp in ch.get('spells', []))}")
        cards_html.append(
            "\n".join([
                f'        <div class="patch-entry-card pec-champ dir-{escape(direction, quote=True)}" data-search="{escape(search_key, quote=True)}">',
                '          <div class="pec-head">',
                f'            <span class="pec-title">⚔️ {escape(str(ch.get("name", ch.get("riot_id", ""))))}</span>',
                f'            <div class="pec-badges"><span class="pool-badge">Şampiyon</span>{pool_badge}{_dir_badge_html(direction)}</div>',
                '          </div>',
                '          <div class="pec-lines">',
                *[f"            {ln}" for ln in lines],
                '          </div>',
                '        </div>',
            ])
        )

    for it in items:
        direction = it.get("direction", "adjustment")
        ic = it.get("changes", {})
        lines = []
        if it.get("status") != "modified" and "gold_total" in ic:
            lines.append(
                f'<div><strong>Durum ({escape(str(it.get("status")))}):</strong> '
                f'<span class="pec-val-old">{escape(str(ic["gold_total"]["before"]))}</span> &rarr; '
                f'<span class="pec-val-new">{escape(str(ic["gold_total"]["after"]))}</span></div>'
            )
        if "gold" in ic:
            g_parts = [
                f'{escape(k)}: <span class="pec-val-old">{escape(str(v["before"]))}</span> &rarr; <span class="pec-val-new">{escape(str(v["after"]))}</span>'
                for k, v in ic["gold"].items()
            ]
            lines.append(f'<div><strong>Altın:</strong> {", ".join(g_parts)}</div>')
        if "stat_lines" in ic:
            lines.append(
                f'<div><strong>Nitelikler:</strong> '
                f'<span class="pec-val-old">{escape(" / ".join(ic["stat_lines"]["before"]) or "Yok")}</span> &rarr; '
                f'<span class="pec-val-new">{escape(" / ".join(ic["stat_lines"]["after"]) or "Yok")}</span></div>'
            )
        if "recipe_from" in ic:
            lines.append(
                f'<div><strong>Tarif:</strong> '
                f'<span class="pec-val-old">{escape(", ".join(ic["recipe_from"]["before"]) or "Yok")}</span> &rarr; '
                f'<span class="pec-val-new">{escape(", ".join(ic["recipe_from"]["after"]) or "Yok")}</span></div>'
            )
        if "passive_text" in ic:
            lines.append(
                f'<div><strong>Pasif / Aktif:</strong> '
                f'<span class="pec-val-old">{escape(str(ic["passive_text"]["before"])[:180])}</span> &rarr; '
                f'<span class="pec-val-new">{escape(str(ic["passive_text"]["after"])[:180])}</span></div>'
            )
        if "bin_values" in ic:
            bv_parts = [
                f'{escape(str(bv["field"]))}: <span class="pec-val-old">{escape(str(bv["before"]))}</span> &rarr; <span class="pec-val-new">{escape(str(bv["after"]))}</span>'
                for bv in ic["bin_values"]
            ]
            lines.append(f'<div><strong>Motor Değerleri:</strong> {", ".join(bv_parts)}</div>')

        pool_badge = '<span class="pool-badge">⭐ Havuzda</span>' if it.get("in_personal_pool") else ""
        search_key = _norm_search(f"{it.get('name', '')} {it.get('item_id', '')} esya item")
        cards_html.append(
            "\n".join([
                f'        <div class="patch-entry-card pec-item dir-{escape(direction, quote=True)}" data-search="{escape(search_key, quote=True)}">',
                '          <div class="pec-head">',
                f'            <span class="pec-title">🎒 {escape(str(it.get("name", it.get("item_id", ""))))}</span>',
                f'            <div class="pec-badges"><span class="pool-badge">Eşya</span>{pool_badge}{_dir_badge_html(direction)}</div>',
                '          </div>',
                '          <div class="pec-lines">',
                *[f"            {ln}" for ln in lines],
                '          </div>',
                '        </div>',
            ])
        )

    empty_notice = (
        '        <div class="patch-entry-card dir-adjustment"><div class="pec-lines">Bu yama geçişinde genel şampiyon veya eşya değişikliği kaydedilmedi.</div></div>'
        if not cards_html
        else "\n".join(cards_html)
    )

    return "\n".join([
        '    <section class="patch-notes-panel" aria-label="Genel Yama Notları">',
        '      <input type="radio" name="pf-cat" id="pf-cat-all" class="global-ctrl" checked />',
        '      <input type="radio" name="pf-cat" id="pf-cat-champ" class="global-ctrl" />',
        '      <input type="radio" name="pf-cat" id="pf-cat-item" class="global-ctrl" />',
        '      <input type="radio" name="pf-dir" id="pf-dir-all" class="global-ctrl" checked />',
        '      <input type="radio" name="pf-dir" id="pf-dir-buff" class="global-ctrl" />',
        '      <input type="radio" name="pf-dir" id="pf-dir-nerf" class="global-ctrl" />',
        '      <input type="radio" name="pf-dir" id="pf-dir-adj" class="global-ctrl" />',
        '      <div class="global-panel-card">',
        '        <div class="global-panel-head">',
        f'          <h2 class="global-panel-title">📜 Genel Yama Notları ({guide_patch} • {old_ver} &rarr; {new_ver})</h2>',
        f'          <span id="patch-match-count" class="pool-badge">{total_count} kayıt gösteriliyor</span>',
        '        </div>',
        '        <input type="search" id="patch-search-input" class="patch-search-box" placeholder="Şampiyon, eşya veya yetenek ara (ör. Mundo, Kanzırhı, Q)..." aria-label="Yama notlarında ara" />',
        '        <div class="patch-filter-bar">',
        '          <label for="pf-cat-all" class="pf-chip">Tümü</label>',
        f'          <label for="pf-cat-champ" class="pf-chip">Şampiyonlar ({len(champs)})</label>',
        f'          <label for="pf-cat-item" class="pf-chip">Eşyalar ({len(items)})</label>',
        '          <label for="pf-dir-all" class="pf-chip">Tüm Yönler</label>',
        f'          <label for="pf-dir-buff" class="pf-chip">🟢 Buff ({meta.get("buff_champions", 0) + meta.get("buff_items", 0)})</label>',
        f'          <label for="pf-dir-nerf" class="pf-chip">🔴 Nerf ({meta.get("nerf_champions", 0) + meta.get("nerf_items", 0)})</label>',
        f'          <label for="pf-dir-adj" class="pf-chip">🟡 Düzenleme ({meta.get("adjustment_champions", 0) + meta.get("adjustment_items", 0)})</label>',
        '        </div>',
        '      </div>',
        '      <div class="patch-list">',
        empty_notice,
        '      </div>',
        '    </section>',
    ])


def render_meta_shift_panel(meta_history: dict) -> str:
    patches = meta_history.get("patches", [])
    options_html: list[str] = []
    views_html: list[str] = []

    role_order = (
        ("top", "🛡️ Üst Koridor"),
        ("jungle", "🐾 Orman"),
        ("mid", "⚡ Orta Koridor"),
        ("bot", "🏹 Alt Koridor"),
        ("support", "👁️ Destek"),
    )

    for idx, p in enumerate(patches):
        patch_code = str(p.get("patch", ""))
        riot_ver = str(p.get("riot_version", ""))
        selected = " selected" if idx == 0 else ""
        options_html.append(
            f'          <option value="{escape(patch_code, quote=True)}"{selected}>{escape(patch_code)} Yaması ({escape(riot_ver)})</option>'
        )

        counts = p.get("counts", {})
        role_cards: list[str] = []
        roles = p.get("roles", {})
        for rk, default_title in role_order:
            robj = roles.get(rk, {})
            rising = ", ".join(robj.get("rising_archetypes", [])) or "Belirgin artış yok"
            falling = ", ".join(robj.get("falling_archetypes", [])) or "Belirgin düşüş yok"
            role_cards.append(
                "\n".join([
                    '          <div class="meta-role-card">',
                    f'            <div class="meta-role-name">{escape(str(robj.get("role_label") or default_title))}</div>',
                    f'            <div><strong>📈 Güçlenen:</strong> {escape(rising)}</div>',
                    f'            <div><strong>📉 Zayıflayan:</strong> {escape(falling)}</div>',
                    f'            <div>{escape(str(robj.get("summary", "")))}</div>',
                    '          </div>',
                ])
            )

        winners_li = "\n".join(
            f'            <div><strong>• {escape(str(w.get("name", "")))}</strong> ({escape(str(w.get("category", "")))}): {escape(str(w.get("reason", "")))}</div>'
            for w in p.get("winners", [])
        )
        losers_li = "\n".join(
            f'            <div><strong>• {escape(str(l.get("name", "")))}</strong> ({escape(str(l.get("category", "")))}): {escape(str(l.get("reason", "")))}</div>'
            for l in p.get("losers", [])
        )
        shifts_li = "\n".join(
            f'          <div class="patch-entry-card dir-{escape(str(sh.get("direction", "adjustment")), quote=True)}"><div class="pec-head"><span class="pec-title">{escape(str(sh.get("class_name", "")))}</span>{_dir_badge_html(str(sh.get("direction", "adjustment")))}</div><div class="pec-lines">{escape(str(sh.get("summary", "")))}</div></div>'
            for sh in p.get("item_class_shifts", [])
        )

        hidden_attr = "" if idx == 0 else " hidden"
        views_html.append(
            "\n".join([
                f'      <div class="meta-patch-view global-panel-card" data-patch="{escape(patch_code, quote=True)}"{hidden_attr}>',
                '        <div class="global-panel-head">',
                f'          <div class="global-panel-title">🔥 {escape(str(p.get("headline", "")))}</div>',
                f'          <div class="pec-badges"><span class="pool-badge">{escape(str(p.get("date", "")))}</span><span class="dir-badge dir-badge-buff">Buff: {counts.get("buff_champions", 0)}</span><span class="dir-badge dir-badge-nerf">Nerf: {counts.get("nerf_champions", 0)}</span><span class="pool-badge">Eşya: {counts.get("changed_items", 0)}</span></div>',
                '        </div>',
                f'        <div class="pec-lines">{escape(str(p.get("overview", "")))}</div>',
                f'        <div class="meta-trend-box"><strong>🔄 Ardışık Yama Eğilimi:</strong> {escape(str(p.get("consecutive_trend", "")))}</div>',
                '        <div class="meta-role-grid">',
                *role_cards,
                '        </div>',
                '        <div class="meta-wl-grid">',
                '          <div class="meta-wl-box">',
                '            <div class="section-title title-gold">🏆 Öne Çıkan Kazananlar</div>',
                winners_li,
                '          </div>',
                '          <div class="meta-wl-box is-loser">',
                '            <div class="section-title title-vamp">📉 Öne Çıkan Kaybedenler</div>',
                losers_li,
                '          </div>',
                '        </div>',
                '        <div class="section-title title-purple">🎒 Sistem &amp; Eşya Sınıfı Özeti</div>',
                '        <div class="patch-list">',
                shifts_li,
                '        </div>',
                '      </div>',
            ])
        )

    return "\n".join([
        '    <section class="meta-shift-panel" aria-label="Meta Değişimi">',
        '      <div class="global-panel-card">',
        '        <div class="global-panel-head">',
        '          <h2 class="global-panel-title">📊 Meta Değişimi ve Yama Arşivi (Son 10 Yama)</h2>',
        '          <select id="meta-patch-select" class="meta-select" aria-label="Yama seçin">',
        *options_html,
        '          </select>',
        '        </div>',
        '      </div>',
        *views_html,
        '    </section>',
    ])


def build_html() -> str:
    template = TEMPLATE_PATH.read_text(encoding="utf-8")
    champions_data = json.loads(CHAMPIONS_JSON.read_text(encoding="utf-8"))
    glossary_data = json.loads(GLOSSARY_JSON.read_text(encoding="utf-8"))
    global_diff_data = json.loads(GLOBAL_DIFF_JSON.read_text(encoding="utf-8"))
    meta_history_data = json.loads(META_HISTORY_JSON.read_text(encoding="utf-8"))

    validate_data(champions_data, glossary_data, global_diff_data, meta_history_data)

    ban_html = render_ban_banner(champions_data["master_ban_pool"])
    champs_html = "\n\n".join(render_champion_card(ch) for ch in champions_data["champions"])
    glossary_html = render_glossary_card(glossary_data)
    patch_notes_html = render_patch_notes_panel(global_diff_data)
    meta_shift_html = render_meta_shift_panel(meta_history_data)

    for block_name, block in (
        ("master_ban_pool", ban_html),
        ("champions", champs_html),
        ("glossary", glossary_html),
        ("global_patch_diff", patch_notes_html),
        ("meta_history", meta_shift_html),
    ):
        if "<script" in block.lower():
            raise ValueError(f"Veri bloğunda ({block_name}) yasaklı <script> etiketi bulundu.")

    output = (
        template
        .replace("{{MASTER_BAN_BANNER}}", ban_html)
        .replace("{{CHAMPION_CARDS}}", champs_html)
        .replace("{{GLOSSARY_CARD}}", glossary_html)
        .replace("{{GLOBAL_PATCH_NOTES_PANEL}}", patch_notes_html)
        .replace("{{META_SHIFT_PANEL}}", meta_shift_html)
    )

    if output.lower().count("<script") > 1:
        raise ValueError("Çıktıda beklenmeyen ekstra <script> etiketi bulundu.")
    if "http://" in output.lower() or "https://" in output.lower():
        raise ValueError("Çıktıda harici ağ bağlantısı (http/https) bulundu.")

    DIST_HTML.parent.mkdir(parents=True, exist_ok=True)
    DIST_HTML.write_text(output, encoding="utf-8")
    return output


class SemanticDOMParser(HTMLParser):
    VOID = {"input", "br", "meta", "hr", "img", "link"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root: list = ["root", {}, []]
        self.stack: list[list] = [self.root]
        self.text_chars = 0
        self.errors: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        norm_attrs = {k: ("" if v is None else v) for k, v in attrs}
        node = [tag, norm_attrs, []]
        self.stack[-1][2].append(node)
        if tag not in self.VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        norm_attrs = {k: ("" if v is None else v) for k, v in attrs}
        self.stack[-1][2].append([tag, norm_attrs, []])

    def handle_endtag(self, tag: str) -> None:
        if tag in self.VOID:
            return
        if len(self.stack) <= 1:
            self.errors.append(f"Açılmamış kapanış etiketi: </{tag}>")
            return
        if self.stack[-1][0] != tag:
            self.errors.append(f"Etiket uyuşmazlığı: beklenen </{self.stack[-1][0]}>, gelen </{tag}>")
            return
        self.stack.pop()

    def handle_data(self, data: str) -> None:
        # Yalnızca etiketler arası saf girinti/satır sonunu yok say; metin içini birebir koru.
        if not data or data.strip() == "":
            return
        # Satır başı/sonu girinti boşluklarını normalize et
        cleaned = " ".join(data.split())
        children = self.stack[-1][2]
        if children and isinstance(children[-1], str):
            children[-1] = f"{children[-1]} {cleaned}".strip()
        else:
            children.append(cleaned)
        self.text_chars += len(cleaned)


def parse_semantic_dom(html_text: str) -> tuple[list, int, list[str]]:
    p = SemanticDOMParser()
    p.feed(html_text)
    p.close()
    if len(p.stack) != 1:
        unclosed = [node[0] for node in p.stack[1:]]
        p.errors.append(f"Kapatılmamış etiket(ler): {', '.join(unclosed)}")
    return p.root, p.text_chars, p.errors


def count_nodes(node) -> int:
    if isinstance(node, str):
        return 1
    return 1 + sum(count_nodes(c) for c in node[2])


def iter_elements(node):
    if isinstance(node, str):
        return
    if node[0] != "root":
        yield node
    for child in node[2]:
        if not isinstance(child, str):
            yield from iter_elements(child)


def has_class(node, cls_name: str) -> bool:
    return cls_name in node[1].get("class", "").split()


def compare_dom(a, b, path: str = "root") -> str | None:
    if isinstance(a, str) or isinstance(b, str):
        if a != b:
            return f"Metin farkı @ {path}:\n  kaynak: {a!r}\n  çıktı : {b!r}"
        return None
    if a[0] != b[0]:
        return f"Etiket farkı @ {path}: {a[0]} != {b[0]}"
    if a[1] != b[1]:
        return f"Öznitelik farkı @ {path} <{a[0]}>:\n  kaynak: {a[1]}\n  çıktı : {b[1]}"
    if len(a[2]) != len(b[2]):
        return f"Alt düğüm sayısı farkı @ {path} <{a[0]}>: {len(a[2])} != {len(b[2])}"
    for i, (ca, cb) in enumerate(zip(a[2], b[2])):
        child_tag = ca[0] if not isinstance(ca, str) else "#text"
        diff = compare_dom(ca, cb, f"{path}/{child_tag}[{i}]")
        if diff:
            return diff
    return None


def verify_dom_structure(
    src_dom: list,
    dst_dom: list,
    src_chars: int,
    dst_chars: int,
    dst_errors: list[str],
) -> str | None:
    if dst_errors:
        return "HTML etiket dengesi hatası: " + "; ".join(dst_errors)

    src_els = list(iter_elements(src_dom))
    dst_els = list(iter_elements(dst_dom))

    # 1. Üst seviye state-ctrl radyo girdileri
    src_state = [
        (n[1].get("id"), n[1].get("name"), n[1].get("class"), "checked" in n[1])
        for n in src_els
        if n[0] == "input" and has_class(n, "state-ctrl")
    ]
    dst_state = [
        (n[1].get("id"), n[1].get("name"), n[1].get("class"), "checked" in n[1])
        for n in dst_els
        if n[0] == "input" and has_class(n, "state-ctrl")
    ]
    if src_state != dst_state:
        return f"Üst seviye state-ctrl radyo girdileri değişti: {len(src_state)} != {len(dst_state)}"

    dst_state_ids = {item[0] for item in dst_state}

    # 2. <header> etiketleri ve geçerli for <-> id eşleşmesi
    src_header = next((n for n in src_els if n[0] == "header"), None)
    dst_header = next((n for n in dst_els if n[0] == "header"), None)
    if src_header is None or dst_header is None:
        return "<header> elementi bulunamadı."

    src_hdr_labels = [(n[1].get("for"), n[1].get("class")) for n in iter_elements(src_header) if n[0] == "label"]
    dst_hdr_labels = [
        (n[1].get("for"), n[1].get("class"))
        for n in iter_elements(dst_header)
        if n[0] == "label" and not has_class(n, "global-tab-chip")
    ]
    if src_hdr_labels != dst_hdr_labels:
        return "Üst menü (<header>) kişisel filtre etiketleri kaynak şablonla uyuşmuyor."
    for for_id, _ in dst_hdr_labels:
        if for_id not in dst_state_ids:
            return f"<header> içinde geçersiz kişisel label for='{for_id}' bulundu."

    # 3. Ortak ban havuzu
    dst_ban = next((n for n in dst_els if n[0] == "details" and has_class(n, "master-ban-banner")), None)
    if dst_ban is None:
        return "master-ban-banner bulunamadı."
    ban_items = [n for n in iter_elements(dst_ban) if has_class(n, "ban-role-item")]
    if len(ban_items) != 4:
        return f"Ortak ban havuzu 4 madde olmalı, {len(ban_items)} bulundu."

    # 4. 13 Şampiyon kartı ve iç iskeleti
    src_cards = [n for n in src_els if n[0] == "article" and has_class(n, "champ-card")]
    dst_cards = [n for n in dst_els if n[0] == "article" and has_class(n, "champ-card")]
    if len(dst_cards) != 13:
        return f"13 şampiyon kartı bekleniyor, {len(dst_cards)} bulundu."

    for idx, (sc, dc) in enumerate(zip(src_cards, dst_cards), 1):
        if sc[1].get("class") != dc[1].get("class"):
            return f"Şampiyon #{idx} kart sınıfı değişti: {sc[1].get('class')!r} != {dc[1].get('class')!r}"

        sc_inputs = [
            (n[1].get("id"), n[1].get("name"), n[1].get("class"), "checked" in n[1])
            for n in iter_elements(sc)
            if n[0] == "input" and has_class(n, "ct-ctrl")
        ]
        dc_inputs = [
            (n[1].get("id"), n[1].get("name"), n[1].get("class"), "checked" in n[1])
            for n in iter_elements(dc)
            if n[0] == "input" and has_class(n, "ct-ctrl")
        ]
        if sc_inputs != dc_inputs or len(dc_inputs) != 8:
            return f"Şampiyon #{idx} mini-tab radyo girdileri bozuldu."

        sc_labels = [(n[1].get("for"), n[1].get("class")) for n in iter_elements(sc) if n[0] == "label" and has_class(n, "m-tab")]
        dc_labels = [(n[1].get("for"), n[1].get("class")) for n in iter_elements(dc) if n[0] == "label" and has_class(n, "m-tab")]
        if sc_labels != dc_labels or len(dc_labels) != 8:
            return f"Şampiyon #{idx} mini-tab etiketleri bozuldu."

        sc_secs = [n[1].get("class") for n in iter_elements(sc) if has_class(n, "section-block")]
        dc_secs = [n[1].get("class") for n in iter_elements(dc) if has_class(n, "section-block")]
        if sc_secs != dc_secs or len(dc_secs) != 7:
            return f"Şampiyon #{idx} bölüm blokları (7 adet) bozuldu."

        sc_slots = sum(1 for n in iter_elements(sc) if n[0] == "span" and has_class(n, "slot-num"))
        dc_slots = sum(1 for n in iter_elements(dc) if n[0] == "span" and has_class(n, "slot-num"))
        if sc_slots != dc_slots:
            return f"Şampiyon #{idx} .slot-num sayısı değişti: {sc_slots} -> {dc_slots}"

    # 5. Genel Sözlük kartı (17 bölüm)
    dst_dicts = [n for n in dst_els if n[0] == "article" and has_class(n, "dict-card")]
    if len(dst_dicts) != 1:
        return f"1 adet dict-card bekleniyor, {len(dst_dicts)} bulundu."
    dict_secs = [n for n in iter_elements(dst_dicts[0]) if has_class(n, "section-block")]
    if len(dict_secs) != 17:
        return f"Genel Sözlükte 17 bölüm bekleniyor, {len(dict_secs)} bulundu."

    # 6. Görünür metin hacmi (yalnızca kişisel bölüm üzerinden veri kaybı / kısaltma koruması)
    src_personal_nodes = _extract_personal_main_nodes(src_dom)
    src_personal_chars = sum(
        len(" ".join(c.split()))
        for el in src_personal_nodes
        for c in _iter_text_nodes(el)
    )
    dst_personal_chars = sum(
        len(" ".join(c.split()))
        for el in ([dst_ban] + dst_cards + dst_dicts)
        for c in _iter_text_nodes(el)
    )
    min_chars = int(src_personal_chars * 0.95)
    if dst_personal_chars < min_chars:
        return f"Kişisel bölüm metin uzunluğu eşik altında ({dst_personal_chars} < {min_chars}, kaynak: {src_personal_chars})."

    # 7. Yeni eklenen 2 sekmenin DOM ve veri bütünlüğü
    global_radios = {
        n[1].get("id"): n
        for n in dst_els
        if n[0] == "input" and has_class(n, "global-ctrl")
    }
    for req_id in ("v-patch", "v-meta", "pf-cat-all", "pf-cat-champ", "pf-cat-item", "pf-dir-all", "pf-dir-buff", "pf-dir-nerf", "pf-dir-adj"):
        if req_id not in global_radios:
            return f"Genel sekme/filtre radyosu eksik: #{req_id}"

    global_labels = {
        n[1].get("for")
        for n in iter_elements(dst_header)
        if n[0] == "label" and has_class(n, "global-tab-chip")
    }
    if not {"v-patch", "v-meta"}.issubset(global_labels):
        return "Üst menüde v-patch veya v-meta sekme etiketi eksik."

    patch_panel = next((n for n in dst_els if n[0] == "section" and has_class(n, "patch-notes-panel")), None)
    meta_panel = next((n for n in dst_els if n[0] == "section" and has_class(n, "meta-shift-panel")), None)
    if patch_panel is None or meta_panel is None:
        return "patch-notes-panel veya meta-shift-panel bulunamadı."

    if not any(n[0] == "input" and n[1].get("id") == "patch-search-input" for n in iter_elements(patch_panel)):
        return "#patch-search-input arama kutusu bulunamadı."

    global_diff_data = json.loads(GLOBAL_DIFF_JSON.read_text(encoding="utf-8"))
    expected_entries = len(global_diff_data.get("champions", [])) + len(global_diff_data.get("items", []))
    actual_entries = sum(1 for n in iter_elements(patch_panel) if has_class(n, "patch-entry-card"))
    if expected_entries > 0 and actual_entries != expected_entries:
        return f"Genel Yama Notları kart sayısı uyuşmuyor: beklenen {expected_entries}, bulunan {actual_entries}"

    meta_history_data = json.loads(META_HISTORY_JSON.read_text(encoding="utf-8"))
    expected_patches = len(meta_history_data.get("patches", []))
    select_el = next((n for n in iter_elements(meta_panel) if n[0] == "select" and n[1].get("id") == "meta-patch-select"), None)
    if select_el is None:
        return "#meta-patch-select yama seçici bulunamadı."
    option_count = sum(1 for n in iter_elements(select_el) if n[0] == "option")
    view_els = [n for n in iter_elements(meta_panel) if has_class(n, "meta-patch-view")]
    if option_count != expected_patches or len(view_els) != expected_patches:
        return f"Meta Değişimi yama sayısı uyuşmuyor: {option_count} option / {len(view_els)} view (beklenen {expected_patches})"
    for vw in view_els:
        if sum(1 for n in iter_elements(vw) if has_class(n, "meta-role-card")) != 5:
            return f"Meta görünümünde ({vw[1].get('data-patch')}) 5 rol kartı bekleniyor."

    scripts = [n for n in dst_els if n[0] == "script"]
    if len(scripts) != 1 or scripts[0][1].get("id") != "local-ui-helper" or "src" in scripts[0][1]:
        return "Yerel #local-ui-helper betiği eksik veya beklenmeyen <script> etiketi var."

    return None


def _iter_text_nodes(node):
    if isinstance(node, str):
        yield node
        return
    for ch in node[2]:
        yield from _iter_text_nodes(ch)


def _extract_personal_main_nodes(dom_root: list) -> list:
    return [
        n
        for n in iter_elements(dom_root)
        if (n[0] == "details" and has_class(n, "master-ban-banner"))
        or (n[0] == "article" and (has_class(n, "champ-card") or has_class(n, "dict-card")))
    ]


def verify_against_source(dist_html: str, exact_only: bool = False) -> None:
    source_html = SOURCE_HTML.read_text(encoding="utf-8")
    src_dom, src_chars, _ = parse_semantic_dom(source_html)
    dst_dom, dst_chars, dst_errors = parse_semantic_dom(dist_html)

    src_nodes = count_nodes(src_dom)
    dst_nodes = count_nodes(dst_dom)

    if exact_only:
        src_personal = ["personal", {}, _extract_personal_main_nodes(src_dom)]
        dst_personal = ["personal", {}, _extract_personal_main_nodes(dst_dom)]
        diff = compare_dom(src_personal, dst_personal, "personal_main")
        if diff is not None or dst_errors:
            err_msg = "; ".join(dst_errors) if dst_errors else diff
            print("KİŞİSEL DOM DOĞRULAMA HATASI:\n" + str(err_msg), file=sys.stderr)
            sys.exit(1)
        print("Kişisel Bölüm Birebir DOM Doğrulaması BAŞARILI: 0 fark!")
        print(f"  Toplam DOM düğümü : {dst_nodes} (kaynak: {src_nodes})")
        print(f"  Görünür metin krk.: {dst_chars} (kaynak: {src_chars})")
        return

    struct_err = verify_dom_structure(src_dom, dst_dom, src_chars, dst_chars, dst_errors)
    if struct_err:
        print("DOM YAPISAL DOĞRULAMA HATASI:\n" + struct_err, file=sys.stderr)
        sys.exit(1)

    print("DOM Yapısal Doğrulaması BAŞARILI: Kişisel iskelet + Genel Yama Notları + Meta Değişimi doğrulandı!")
    print(f"  Toplam DOM düğümü : {dst_nodes} (kaynak: {src_nodes})")
    print(f"  Görünür metin krk.: {dst_chars} (kaynak: {src_chars})")


def main() -> None:
    parser = argparse.ArgumentParser(description="LoL Cep Rehberi build script")
    parser.add_argument("--verify", action="store_true", help="DOM ve CSS/radyo/kart iskeleti bütünlüğünü doğrula")
    parser.add_argument("--verify-exact", action="store_true", help="source_v64.html ile harfi harfine DOM eşdeğerliğini doğrula")
    args = parser.parse_args()

    dist_html = build_html()
    print(f"Derlendi: {DIST_HTML.relative_to(ROOT)} ({len(dist_html.encode('utf-8'))} bayt)")

    if args.verify or args.verify_exact:
        verify_against_source(dist_html, exact_only=args.verify_exact)


if __name__ == "__main__":
    main()
