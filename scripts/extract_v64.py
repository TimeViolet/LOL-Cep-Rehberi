"""source_v64.html dosyasından templates/base.html, data/champions.json ve data/glossary.json üretir."""

from __future__ import annotations

import json
import re
from html import escape
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE_HTML = ROOT / "source_v64.html"
TEMPLATE_PATH = ROOT / "templates" / "base.html"
CHAMPIONS_JSON = ROOT / "data" / "champions.json"
GLOSSARY_JSON = ROOT / "data" / "glossary.json"

RIOT_IDS = {
    1: "DrMundo",
    2: "Mordekaiser",
    3: "Nasus",
    4: "Vi",
    5: "Viego",
    6: "Briar",
    7: "Diana",
    8: "Sylas",
    9: "Talon",
    10: "Jhin",
    11: "Samira",
    12: "Nilah",
    13: "Morgana",
}


class Node:
    """Basit DOM düğümü (raw entity/metin korumalı)."""

    def __init__(self, tag: str, attrs: list[tuple[str, str | None]] | None = None, text: str = "") -> None:
        self.tag = tag
        self.attrs: dict[str, str | None] = dict(attrs or [])
        self.attr_order: list[str] = [k for k, _ in (attrs or [])]
        self.text = text
        self.children: list[Node] = []

    def is_text(self) -> bool:
        return self.tag == "#text"

    def attr(self, key: str, default: str = "") -> str:
        val = self.attrs.get(key)
        return default if val is None else val

    def has_class(self, cls_name: str) -> bool:
        return cls_name in self.attr("class").split()

    def elements(self) -> list[Node]:
        return [c for c in self.children if not c.is_text()]

    def find_all(self, pred) -> list[Node]:
        out: list[Node] = []
        if pred(self):
            out.append(self)
        for c in self.children:
            if not c.is_text():
                out.extend(c.find_all(pred))
        return out

    def find_first(self, pred) -> Node | None:
        if pred(self):
            return self
        for c in self.children:
            if not c.is_text():
                found = c.find_first(pred)
                if found is not None:
                    return found
        return None


class RawTreeParser(HTMLParser):
    VOID = {"input", "br", "meta", "hr", "img", "link"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.root = Node("root")
        self.stack: list[Node] = [self.root]

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        node = Node(tag, attrs)
        self.stack[-1].children.append(node)
        if tag not in self.VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        node = Node(tag, attrs)
        self.stack[-1].children.append(node)

    def handle_endtag(self, tag: str) -> None:
        if tag not in self.VOID and len(self.stack) > 1 and self.stack[-1].tag == tag:
            self.stack.pop()

    def handle_data(self, data: str) -> None:
        if data:
            self.stack[-1].children.append(Node("#text", text=data))

    def handle_entityref(self, name: str) -> None:
        self.stack[-1].children.append(Node("#text", text=f"&{name};"))

    def handle_charref(self, name: str) -> None:
        self.stack[-1].children.append(Node("#text", text=f"&#{name};"))


def serialize_node(node: Node) -> str:
    if node.is_text():
        return node.text
    attrs_str = ""
    for k in node.attr_order:
        v = node.attrs[k]
        if v is None:
            attrs_str += f" {k}"
        else:
            attrs_str += f' {k}="{escape(v, quote=True)}"'
    if node.tag in RawTreeParser.VOID:
        return f"<{node.tag}{attrs_str} />"
    inner = "".join(serialize_node(c) for c in node.children)
    return f"<{node.tag}{attrs_str}>{inner}</{node.tag}>"


def inner_html(node: Node) -> str:
    return "".join(serialize_node(c) for c in node.children).strip()


def extract_template(raw_html: str) -> str:
    main_start = raw_html.index("<main>")
    main_end = raw_html.index("</main>") + len("</main>")
    top = raw_html[:main_start]
    bottom = raw_html[main_end:]
    middle = (
        "<main>\n"
        "    <!-- AÇILIR/KAPANIR ORTAK BAN HAVUZU -->\n"
        "{{MASTER_BAN_BANNER}}\n\n"
        "{{CHAMPION_CARDS}}\n\n"
        "{{GLOSSARY_CARD}}\n"
        "  </main>"
    )
    return top + middle + bottom


def extract_ban_pool(root: Node) -> dict:
    banner = root.find_first(lambda n: n.tag == "details" and n.has_class("master-ban-banner"))
    assert banner is not None, "master-ban-banner bulunamadı"
    summary = banner.find_first(lambda n: n.tag == "summary")
    assert summary is not None
    spans = [c for c in summary.elements() if c.tag == "span"]
    grid = banner.find_first(lambda n: n.has_class("master-ban-grid"))
    assert grid is not None
    items = [
        {"class": item.attr("class"), "html": inner_html(item)}
        for item in grid.elements()
    ]
    return {
        "summary_title_html": inner_html(spans[0]),
        "toggle_hint_html": inner_html(spans[1]),
        "toggle_style": spans[1].attr("style"),
        "items": items,
    }


def extract_champion(card: Node, idx: int) -> dict:
    card_class = card.attr("class")
    classes = card_class.split()
    role_class = next(c for c in classes if c.startswith("role-"))
    champ_class = next(c for c in classes if c.startswith("c-"))
    pick_class = next(c for c in classes if c.startswith("p-"))

    inputs = [c for c in card.elements() if c.tag == "input"]
    tabs_div = card.find_first(lambda n: n.has_class("card-mini-tabs"))
    assert tabs_div is not None
    labels = [c for c in tabs_div.elements() if c.tag == "label"]
    assert len(inputs) == 8 and len(labels) == 8

    mini_tabs = []
    for inp, lbl in zip(inputs, labels):
        mini_tabs.append({
            "id": inp.attr("id"),
            "name": inp.attr("name"),
            "input_class": inp.attr("class"),
            "checked": "checked" in inp.attrs,
            "label_for": lbl.attr("for"),
            "label_class": lbl.attr("class"),
            "label_html": inner_html(lbl),
        })

    header = card.find_first(lambda n: n.has_class("card-header"))
    assert header is not None
    role_badge = header.find_first(lambda n: n.has_class("role-badge"))
    champ_name = header.find_first(lambda n: n.has_class("champ-name"))
    quick_meta_div = header.find_first(lambda n: n.has_class("quick-meta"))
    assert role_badge and champ_name and quick_meta_div

    quick_meta = [
        {"class": pill.attr("class"), "html": inner_html(pill)}
        for pill in quick_meta_div.elements()
    ]

    body = card.find_first(lambda n: n.has_class("card-body"))
    assert body is not None
    sec_nodes = body.elements()
    assert len(sec_nodes) == 7

    # 1. sec-select
    s_sel = sec_nodes[0]
    s_sel_title = s_sel.elements()[0]
    s_sel_grid = s_sel.elements()[1]
    sel_children = s_sel_grid.elements()
    draft_rule = sel_children[0]
    rune_group = sel_children[1]
    build_rows = sel_children[2:]

    rune_scenarios = []
    for row in rune_group.elements():
        row_elems = row.elements()
        badge = row_elems[0]
        badge_raw = serialize_node(badge)
        row_full = inner_html(row)
        assert row_full.startswith(badge_raw), f"Badge prefix uyuşmazlığı: {row_full[:60]}"
        rest_html = row_full[len(badge_raw):]
        rune_scenarios.append({
            "row_class": row.attr("class"),
            "badge_class": badge.attr("class"),
            "badge_style": badge.attr("style"),
            "badge_html": inner_html(badge),
            "rest_html": rest_html,
        })

    sec_select = {
        "section_class": s_sel.attr("class"),
        "title_class": s_sel_title.attr("class"),
        "title_html": inner_html(s_sel_title),
        "draft_rule_html": inner_html(draft_rule),
        "rune_scenarios": rune_scenarios,
        "builds": [
            {"row_class": b.attr("class"), "html": inner_html(b)}
            for b in build_rows
        ],
    }

    # 2. sec-runes
    s_run = sec_nodes[1]
    s_run_title, s_run_list = s_run.elements()
    sec_runes = {
        "section_class": s_run.attr("class"),
        "title_class": s_run_title.attr("class"),
        "title_html": inner_html(s_run_title),
        "items": [
            {"box_class": b.attr("class"), "html": inner_html(b)}
            for b in s_run_list.elements()
        ],
    }

    # 3. sec-vamp
    s_vmp = sec_nodes[2]
    s_vmp_title, s_vmp_list = s_vmp.elements()
    sec_vamp = {
        "section_class": s_vmp.attr("class"),
        "title_class": s_vmp_title.attr("class"),
        "title_html": inner_html(s_vmp_title),
        "items": [
            {"box_class": b.attr("class"), "html": inner_html(b)}
            for b in s_vmp_list.elements()
        ],
    }

    # 4. sec-items
    s_itm = sec_nodes[3]
    s_itm_title, s_itm_list = s_itm.elements()
    sec_items = {
        "section_class": s_itm.attr("class"),
        "title_class": s_itm_title.attr("class"),
        "title_html": inner_html(s_itm_title),
        "boxes": [
            {"box_class": b.attr("class"), "html": inner_html(b)}
            for b in s_itm_list.elements()
        ],
    }

    # 5. sec-combos
    s_cmb = sec_nodes[4]
    s_cmb_title, s_cmb_grid = s_cmb.elements()
    cmb_children = s_cmb_grid.elements()
    combo_list = []
    for cdiv in cmb_children[:2]:
        cbox = cdiv.find_first(lambda n: n.has_class("combo-box"))
        assert cbox is not None
        cbox_raw = serialize_node(cbox)
        cdiv_full = inner_html(cdiv)
        assert cdiv_full.endswith(cbox_raw)
        label_html = cdiv_full[: len(cdiv_full) - len(cbox_raw)]
        combo_list.append({
            "label_html": label_html,
            "combo_html": inner_html(cbox),
        })
    sec_combos = {
        "section_class": s_cmb.attr("class"),
        "title_class": s_cmb_title.attr("class"),
        "title_html": inner_html(s_cmb_title),
        "combos": combo_list,
        "note_html": inner_html(cmb_children[2]),
        "wall_html": inner_html(cmb_children[3]),
    }

    # 6. sec-early
    s_ear = sec_nodes[5]
    s_ear_title, s_ear_grid = s_ear.elements()
    ear_children = s_ear_grid.elements()
    early_grid = ear_children[4].elements()
    sec_early = {
        "section_class": s_ear.attr("class"),
        "title_class": s_ear_title.attr("class"),
        "title_html": inner_html(s_ear_title),
        "spike_html": inner_html(ear_children[0]),
        "gold_html": inner_html(ear_children[1]),
        "wave_html": inner_html(ear_children[2]),
        "vision_html": inner_html(ear_children[3]),
        "do_html": inner_html(early_grid[0]),
        "dont_html": inner_html(early_grid[1]),
    }

    # 7. sec-win
    s_win = sec_nodes[6]
    s_win_title, s_win_box = s_win.elements()
    win_children = s_win_box.elements()
    sec_win = {
        "section_class": s_win.attr("class"),
        "title_class": s_win_title.attr("class"),
        "title_html": inner_html(s_win_title),
        "role_tag_html": inner_html(win_children[0]),
        "points": [inner_html(win_children[1]), inner_html(win_children[2])],
        "bounty_html": inner_html(win_children[3]),
    }

    return {
        "id": idx,
        "riot_id": RIOT_IDS[idx],
        "card_class": card_class,
        "role_class": role_class,
        "champ_class": champ_class,
        "pick_class": pick_class,
        "tab_prefix": f"tc{idx}",
        "role_badge_html": inner_html(role_badge),
        "name_html": inner_html(champ_name),
        "quick_meta": quick_meta,
        "mini_tabs": mini_tabs,
        "sections": {
            "select": sec_select,
            "runes": sec_runes,
            "vamp": sec_vamp,
            "items": sec_items,
            "combos": sec_combos,
            "early": sec_early,
            "win": sec_win,
        },
    }


def extract_glossary(root: Node) -> dict:
    card = root.find_first(lambda n: n.tag == "article" and n.has_class("dict-card"))
    assert card is not None, "dict-card bulunamadı"
    role_badge = card.find_first(lambda n: n.has_class("role-badge"))
    title_node = card.find_first(lambda n: n.has_class("champ-name"))
    body = card.find_first(lambda n: n.has_class("card-body"))
    assert role_badge and title_node and body

    sections = []
    for idx, sec in enumerate(body.elements()):
        sec_title, container = sec.elements()
        items = []
        for child in container.elements():
            items.append({
                "tag": child.tag,
                "class": child.attr("class"),
                "style": child.attr("style"),
                "html": inner_html(child),
            })
        sections.append({
            "id": idx,
            "section_class": sec.attr("class"),
            "title_class": sec_title.attr("class"),
            "title_html": inner_html(sec_title),
            "container_class": container.attr("class"),
            "items": items,
        })

    return {
        "card_class": card.attr("class"),
        "role_badge_html": inner_html(role_badge),
        "title_html": inner_html(title_node),
        "sections": sections,
    }


def main() -> None:
    raw_html = SOURCE_HTML.read_text(encoding="utf-8")
    parser = RawTreeParser()
    parser.feed(raw_html)
    parser.close()

    title_node = parser.root.find_first(lambda n: n.tag == "title")
    title_text = inner_html(title_node) if title_node else ""

    champ_cards = parser.root.find_all(lambda n: n.tag == "article" and n.has_class("champ-card"))
    assert len(champ_cards) == 13, f"13 şampiyon bekleniyordu, {len(champ_cards)} bulundu"

    champions_data = {
        "meta": {
            "version": "v6.4",
            "patch": "26.23",
            "title": title_text,
        },
        "master_ban_pool": extract_ban_pool(parser.root),
        "champions": [extract_champion(card, i) for i, card in enumerate(champ_cards, 1)],
    }

    glossary_data = extract_glossary(parser.root)

    TEMPLATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    CHAMPIONS_JSON.parent.mkdir(parents=True, exist_ok=True)

    TEMPLATE_PATH.write_text(extract_template(raw_html), encoding="utf-8")
    CHAMPIONS_JSON.write_text(json.dumps(champions_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    GLOSSARY_JSON.write_text(json.dumps(glossary_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"Yazıldı: {TEMPLATE_PATH.relative_to(ROOT)}")
    print(f"Yazıldı: {CHAMPIONS_JSON.relative_to(ROOT)} ({len(champions_data['champions'])} şampiyon)")
    print(f"Yazıldı: {GLOSSARY_JSON.relative_to(ROOT)} ({len(glossary_data['sections'])} sözlük bölümü)")


if __name__ == "__main__":
    main()
