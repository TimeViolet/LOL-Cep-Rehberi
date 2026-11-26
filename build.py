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
DIST_HTML = ROOT / "dist" / "index.html"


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


def validate_data(champions_data: dict, glossary_data: dict) -> None:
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


def build_html() -> str:
    template = TEMPLATE_PATH.read_text(encoding="utf-8")
    champions_data = json.loads(CHAMPIONS_JSON.read_text(encoding="utf-8"))
    glossary_data = json.loads(GLOSSARY_JSON.read_text(encoding="utf-8"))

    validate_data(champions_data, glossary_data)

    ban_html = render_ban_banner(champions_data["master_ban_pool"])
    champs_html = "\n\n".join(render_champion_card(ch) for ch in champions_data["champions"])
    glossary_html = render_glossary_card(glossary_data)

    output = (
        template
        .replace("{{MASTER_BAN_BANNER}}", ban_html)
        .replace("{{CHAMPION_CARDS}}", champs_html)
        .replace("{{GLOSSARY_CARD}}", glossary_html)
    )

    if "<script" in output.lower():
        raise ValueError("Çıktıda yasaklı <script> etiketi bulundu.")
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
    dst_hdr_labels = [(n[1].get("for"), n[1].get("class")) for n in iter_elements(dst_header) if n[0] == "label"]
    if src_hdr_labels != dst_hdr_labels:
        return "Üst menü (<header>) filtre etiketleri kaynak şablonla uyuşmuyor."
    for for_id, _ in dst_hdr_labels:
        if for_id not in dst_state_ids:
            return f"<header> içinde geçersiz label for='{for_id}' bulundu."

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

    # 6. Görünür metin hacmi (veri kaybı / kısaltma koruması)
    min_chars = int(src_chars * 0.95)
    if dst_chars < min_chars:
        return f"Görünür metin uzunluğu eşik altında ({dst_chars} < {min_chars}, kaynak: {src_chars})."

    return None


def verify_against_source(dist_html: str, exact_only: bool = False) -> None:
    source_html = SOURCE_HTML.read_text(encoding="utf-8")
    src_dom, src_chars, _ = parse_semantic_dom(source_html)
    dst_dom, dst_chars, dst_errors = parse_semantic_dom(dist_html)

    diff = compare_dom(src_dom, dst_dom)
    src_nodes = count_nodes(src_dom)
    dst_nodes = count_nodes(dst_dom)

    if diff is None and not dst_errors:
        print("DOM Doğrulaması BAŞARILI: 0 fark!")
        print(f"  Toplam DOM düğümü : {dst_nodes} (kaynak: {src_nodes})")
        print(f"  Görünür metin krk.: {dst_chars} (kaynak: {src_chars})")
        return

    if exact_only:
        err_msg = "; ".join(dst_errors) if dst_errors else diff
        print("DOM DOĞRULAMA HATASI:\n" + str(err_msg), file=sys.stderr)
        sys.exit(1)

    struct_err = verify_dom_structure(src_dom, dst_dom, src_chars, dst_chars, dst_errors)
    if struct_err:
        print("DOM YAPISAL DOĞRULAMA HATASI:\n" + struct_err, file=sys.stderr)
        sys.exit(1)

    print("DOM Yapısal Doğrulaması BAŞARILI: CSS/radyo/kart iskeleti korundu!")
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
