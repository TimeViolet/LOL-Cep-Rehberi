"""Faz 3: patch_diff.json çıktısını kullanarak rehberi Gemini API ile parça parça güncelleyen betik."""

from __future__ import annotations

import argparse
import difflib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from html import unescape
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DIFF_PATH = ROOT / "data" / "patch_diff.json"
DEFAULT_MODEL = "gemini-4-hydrogen"
DEPRECATED_MODEL_PREFIXES = ("gemini-2.5-", "gemini-2.0-", "gemini-1.5-")

INTERACTIONS_URL = "https://generativelanguage.googleapis.com/v1/interactions"
GENERATE_CONTENT_URL_TMPL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

PROTECTED_BADGE_CLASSES = (
    "slot-num",
    "gold-tag",
    "item-tag",
    "rune-tag",
    "vamp-tag",
    "shield-tag",
    "pen-tag",
    "wall-tag",
    "vision-tag",
    "bounty-tag",
)

CHAMPION_SEARCH_ALIASES: dict[str, tuple[str, ...]] = {
    "DrMundo": ("mundo", "dr. mundo"),
    "Mordekaiser": ("mordekaiser", "morde"),
    "Nasus": ("nasus",),
    "Vi": ("vi",),
    "Viego": ("viego",),
    "Briar": ("briar",),
    "Diana": ("diana",),
    "Sylas": ("sylas",),
    "Talon": ("talon",),
    "Jhin": ("jhin",),
    "Samira": ("samira",),
    "Nilah": ("nilah",),
    "Morgana": ("morgana",),
}

UPDATE_JSON_SCHEMA = {
    "type": "object",
    "properties": {
        "updates": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Güncellenen alanın birebir path anahtarı.",
                    },
                    "updated_html": {
                        "type": "string",
                        "description": "HTML etiketleri korunmuş tam güncel Türkçe metin.",
                    },
                    "reason": {
                        "type": "string",
                        "description": "Yapılan sayısal/taktiksel değişikliğin kısa Türkçe açıklaması.",
                    },
                },
                "required": ["path", "updated_html", "reason"],
            },
        }
    },
    "required": ["updates"],
}

SYSTEM_PROMPT = """Sen League of Legends Türkçe Cep Rehberi için uzman bir yama güncelleyicisisin.
Sana verilen yama farkı (patch_diff) ve rehberdeki ilgili HTML metin yaprakları (leaves) üzerinden YALNIZCA gerekli sayısal ve taktiksel güncellemeleri yapacaksın.

KESİN KURALLAR:
1. Dil %100 Türkçe kalacaktır. Rehberin kendi yerleşik Türkçe eşya adları ve kısaltmaları (örn. Derebeyi'nin Kanlı Zırhı (Bloodmail), DV, SG, YG, YH, BS, ZS, MR) korunacak, resmi Data Dragon adıyla zorla değiştirilmeyecektir.
2. Mevcut tüm HTML etiketleri, HTML varlıkları ve CSS sınıfları (<strong>, <em>, <br />, <span class="slot-num">, <span class="gold-tag">, <span class="item-tag">, <span class="rune-tag">, <span class="vamp-tag">, <span class="shield-tag">, <span class="pen-tag">, <span class="wall-tag">, <span class="vision-tag">, <span class="bounty-tag">, &rarr;, &amp; vb.) birebir korunacaktır. Asla <script>, http:// veya https:// bağlantısı eklenmeyecektir.
3. Yamanın etkilemediği hiçbir cümle, eşya yuvası veya taktik not kısaltılmayacak, özetlenmeyecek veya silinmeyecektir.
4. Yalnızca yamada değişen sayılar (altın eşikleri, bekleme süreleri, taban hasarlar, yüzdeler, nitelikler) ve bu sayısal değişimin doğrudan gerektirdiği taktik uyarılar güncellenecektir.
5. İDEMPOTENTLİK KURALI: Mevcut HTML metnindeki sayılar zaten yeni yama ("after") değerleriyle uyumluysa hiçbir gereksiz kelime değişikliği yapma ve {"updates": []} döndür.
6. Her güncelleme öğesinde "path" değeri sana verilen listedeki birebir aynı anahtar olmalıdır."""


def norm_tr(text: str) -> str:
    clean = re.sub(r"<[^>]+>", " ", text)
    clean = unescape(clean)
    clean = clean.replace("’", "'").replace("‘", "'").replace("`", "'")
    clean = clean.replace("İ", "i").replace("I", "ı").lower()
    return " ".join(clean.split())


def strip_html_text(raw_html: str) -> str:
    text = re.sub(r"<[^>]+>", " ", raw_html)
    text = unescape(text)
    return " ".join(text.split())


def build_word_pattern(term: str) -> re.Pattern[str]:
    nt = norm_tr(term)
    return re.compile(rf"(?<![a-zçğıöşü0-9]){re.escape(nt)}(?![a-zçğıöşü0-9])")


class TagBalanceParser(HTMLParser):
    """HTML parçacıklarında etiket açılış/kapanış dengesini ve sınıf sayılarını doğrular."""

    VOID_TAGS = {"input", "br", "meta", "hr", "img", "link"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.stack: list[str] = []
        self.badge_counts: dict[str, int] = {cls: 0 for cls in PROTECTED_BADGE_CLASSES}
        self.errors: list[str] = []

    def _count_badges(self, attrs: list[tuple[str, str | None]]) -> None:
        for k, v in attrs:
            if k == "class" and v:
                classes = set(v.split())
                for cls in PROTECTED_BADGE_CLASSES:
                    if cls in classes:
                        self.badge_counts[cls] += 1

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._count_badges(attrs)
        if tag.lower() not in self.VOID_TAGS:
            self.stack.append(tag.lower())

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._count_badges(attrs)

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in self.VOID_TAGS:
            return
        if not self.stack:
            self.errors.append(f"Açılmamış kapanış etiketi: </{t}>")
            return
        if self.stack[-1] != t:
            self.errors.append(f"Etiket uyuşmazlığı: beklenen </{self.stack[-1]}>, gelen </{t}>")
            return
        self.stack.pop()


def parse_html_fragment(fragment: str) -> TagBalanceParser:
    parser = TagBalanceParser()
    parser.feed(fragment)
    parser.close()
    if parser.stack:
        parser.errors.append(f"Kapatılmamış etiket(ler): {', '.join(parser.stack)}")
    return parser


def validate_html_update(
    original_html: str,
    updated_html: str,
    path: str,
    valid_paths: set[str],
) -> tuple[bool, str]:
    """Model çıktısını güvenlik, etiket dengesi, rozet ve veri kaybı açısından doğrular.

    Returns:
        (uygulanacak_mi, temiz_html) — Değişiklik yoksa False döner.
    """
    if path not in valid_paths:
        raise ValueError(f"Geçersiz hedef yolu döndürüldü: {path!r}")

    if not isinstance(updated_html, str) or not updated_html.strip():
        raise ValueError(f"Boş updated_html döndürüldü: {path}")

    if updated_html.strip() == original_html.strip():
        return False, original_html

    lowered = updated_html.lower()
    if "<script" in lowered:
        raise ValueError(f"Yasaklı <script> etiketi tespit edildi: {path}")
    if "http://" in lowered or "https://" in lowered:
        raise ValueError(f"Yasaklı harici URL (http/https) tespit edildi: {path}")

    orig_parsed = parse_html_fragment(original_html)
    new_parsed = parse_html_fragment(updated_html)
    if new_parsed.errors:
        raise ValueError(f"HTML etiket dengesi bozuk ({path}): {'; '.join(new_parsed.errors)}")

    for cls in PROTECTED_BADGE_CLASSES:
        if orig_parsed.badge_counts[cls] != new_parsed.badge_counts[cls]:
            raise ValueError(
                f"Korumalı sınıf '{cls}' sayısı değişti ({path}): "
                f"{orig_parsed.badge_counts[cls]} -> {new_parsed.badge_counts[cls]}"
            )

    orig_len = len(strip_html_text(original_html))
    new_len = len(strip_html_text(updated_html))
    if orig_len >= 40 and new_len < int(orig_len * 0.75):
        raise ValueError(
            f"Olası metin kısaltması / veri kaybı tespit edildi ({path}): "
            f"{orig_len} krk -> {new_len} krk (< %75)"
        )

    return True, updated_html


def dd_version_to_guide_patch(dd_ver: str) -> str:
    parts = dd_ver.split(".")
    if len(parts) >= 2 and parts[0].isdigit() and parts[1].isdigit():
        major = int(parts[0])
        minor = int(parts[1])
        display_major = major + 10 if major >= 15 else major
        return f"{display_major}.{minor}"
    return dd_ver


def load_api_key() -> str | None:
    env_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if env_key:
        return env_key

    dotenv_path = ROOT / ".env"
    if dotenv_path.exists():
        for raw_line in dotenv_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("GEMINI_API_KEY="):
                val = line.split("=", 1)[1].strip().strip('"').strip("'")
                if val:
                    return val

    if sys.platform == "win32":
        try:
            import winreg

            for root_key, sub_path in (
                (winreg.HKEY_CURRENT_USER, "Environment"),
                (winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
            ):
                try:
                    with winreg.OpenKey(root_key, sub_path) as key_handle:
                        val, _ = winreg.QueryValueEx(key_handle, "GEMINI_API_KEY")
                        if isinstance(val, str) and val.strip():
                            return val.strip()
                except FileNotFoundError:
                    continue
        except OSError:
            pass

    return None


def resolve_model_name(requested_model: str) -> str:
    if any(requested_model.startswith(prefix) for prefix in DEPRECATED_MODEL_PREFIXES):
        print(
            f"Uyarı: '{requested_model}' eski/kullanımdan kaldırılan model grubundadır; "
            f"yerine '{DEFAULT_MODEL}' kullanılacak.",
            file=sys.stderr,
        )
        return DEFAULT_MODEL
    return requested_model


def enrich_diff_items(diff_items: list[dict], item_map: dict) -> list[dict]:
    items_index = item_map.get("items", {})
    enriched: list[dict] = []
    for item in diff_items:
        copy_item = dict(item)
        meta = items_index.get(str(item.get("item_id", "")), {})
        copy_item["guide_names"] = meta.get("guide_names", [])
        copy_item["gold_total"] = meta.get("gold_total")
        enriched.append(copy_item)
    return enriched


def extract_champion_leaves(champ: dict) -> list[tuple[str, str]]:
    leaves: list[tuple[str, str]] = []
    quick_meta = champ.get("quick_meta", [])
    if len(quick_meta) >= 3:
        leaves.append(("quick_meta[2].html", quick_meta[2]["html"]))

    secs = champ["sections"]
    sel = secs["select"]
    leaves.append(("sections.select.draft_rule_html", sel["draft_rule_html"]))
    for i, row in enumerate(sel.get("rune_scenarios", [])):
        leaves.append((f"sections.select.rune_scenarios[{i}].rest_html", row["rest_html"]))
    for i, b in enumerate(sel.get("builds", [])):
        leaves.append((f"sections.select.builds[{i}].html", b["html"]))

    for i, it in enumerate(secs["runes"].get("items", [])):
        leaves.append((f"sections.runes.items[{i}].html", it["html"]))
    for i, it in enumerate(secs["vamp"].get("items", [])):
        leaves.append((f"sections.vamp.items[{i}].html", it["html"]))
    for i, box in enumerate(secs["items"].get("boxes", [])):
        leaves.append((f"sections.items.boxes[{i}].html", box["html"]))

    cmb = secs["combos"]
    for i, c in enumerate(cmb.get("combos", [])):
        leaves.append((f"sections.combos.combos[{i}].label_html", c["label_html"]))
        leaves.append((f"sections.combos.combos[{i}].combo_html", c["combo_html"]))
    leaves.append(("sections.combos.note_html", cmb["note_html"]))
    leaves.append(("sections.combos.wall_html", cmb["wall_html"]))

    ear = secs["early"]
    for field in ("spike_html", "gold_html", "wave_html", "vision_html", "do_html", "dont_html"):
        leaves.append((f"sections.early.{field}", ear[field]))

    win = secs["win"]
    leaves.append(("sections.win.role_tag_html", win["role_tag_html"]))
    for i in range(len(win.get("points", []))):
        leaves.append((f"sections.win.points[{i}]", win["points"][i]))
    leaves.append(("sections.win.bounty_html", win["bounty_html"]))
    return leaves


def apply_champion_leaf(champ: dict, path: str, new_html: str) -> None:
    if path == "quick_meta[2].html":
        champ["quick_meta"][2]["html"] = new_html
        return

    secs = champ["sections"]
    if path == "sections.select.draft_rule_html":
        secs["select"]["draft_rule_html"] = new_html
        return

    m = re.fullmatch(r"sections\.select\.rune_scenarios\[(\d+)\]\.rest_html", path)
    if m:
        secs["select"]["rune_scenarios"][int(m.group(1))]["rest_html"] = new_html
        return

    m = re.fullmatch(r"sections\.select\.builds\[(\d+)\]\.html", path)
    if m:
        secs["select"]["builds"][int(m.group(1))]["html"] = new_html
        return

    m = re.fullmatch(r"sections\.(runes|vamp)\.items\[(\d+)\]\.html", path)
    if m:
        secs[m.group(1)]["items"][int(m.group(2))]["html"] = new_html
        return

    m = re.fullmatch(r"sections\.items\.boxes\[(\d+)\]\.html", path)
    if m:
        secs["items"]["boxes"][int(m.group(1))]["html"] = new_html
        return

    m = re.fullmatch(r"sections\.combos\.combos\[(\d+)\]\.(label_html|combo_html)", path)
    if m:
        secs["combos"]["combos"][int(m.group(1))][m.group(2)] = new_html
        return

    if path in ("sections.combos.note_html", "sections.combos.wall_html"):
        secs["combos"][path.split(".")[-1]] = new_html
        return

    m = re.fullmatch(r"sections\.early\.(spike_html|gold_html|wave_html|vision_html|do_html|dont_html)", path)
    if m:
        secs["early"][m.group(1)] = new_html
        return

    if path == "sections.win.role_tag_html":
        secs["win"]["role_tag_html"] = new_html
        return
    if path == "sections.win.bounty_html":
        secs["win"]["bounty_html"] = new_html
        return
    m = re.fullmatch(r"sections\.win\.points\[(\d+)\]", path)
    if m:
        secs["win"]["points"][int(m.group(1))] = new_html
        return

    raise KeyError(f"Bilinmeyen şampiyon yaprak yolu: {path}")


def item_search_terms(item_diff: dict) -> list[str]:
    terms: list[str] = []
    if item_diff.get("official_name"):
        terms.append(item_diff["official_name"])
    for gname in item_diff.get("guide_names", []):
        if gname and gname not in terms:
            terms.append(gname)
    name_change = item_diff.get("changes", {}).get("name", {})
    if name_change.get("before"):
        terms.append(name_change["before"])
    return terms


def select_affected_targets(
    champions_data: dict,
    glossary_data: dict,
    diff_champs: list[dict],
    diff_items: list[dict],
) -> dict:
    direct_champ_map = {c["riot_id"]: c for c in diff_champs}
    item_by_champ: dict[str, list[dict]] = {}

    # 1) Şampiyon hedeflerini belirle
    for ch in champions_data["champions"]:
        rid = ch["riot_id"]
        leaves = extract_champion_leaves(ch)
        combined_norm = norm_tr(" ".join(html for _, html in leaves))

        matched_items: list[dict] = []
        for it in diff_items:
            terms = item_search_terms(it)
            used_by = set(it.get("used_by_champions", []))
            if rid in used_by or any(build_word_pattern(t).search(combined_norm) for t in terms if len(norm_tr(t)) >= 3):
                matched_items.append(it)
        if matched_items:
            item_by_champ[rid] = matched_items

    champ_targets: list[dict] = []
    for ch in champions_data["champions"]:
        rid = ch["riot_id"]
        is_direct = rid in direct_champ_map
        rel_items = item_by_champ.get(rid, [])
        if not is_direct and not rel_items:
            continue

        all_leaves = extract_champion_leaves(ch)
        if is_direct:
            selected_leaves = all_leaves
        else:
            item_patterns = [build_word_pattern(t) for it in rel_items for t in item_search_terms(it) if len(norm_tr(t)) >= 3]
            gold_changed = any("gold" in it.get("changes", {}) for it in rel_items)
            selected_leaves = []
            for p, html in all_leaves:
                nh = norm_tr(html)
                if (
                    p.startswith("sections.select.builds[")
                    or (gold_changed and p == "sections.early.gold_html")
                    or any(pat.search(nh) for pat in item_patterns)
                ):
                    selected_leaves.append((p, html))

        champ_targets.append({
            "riot_id": rid,
            "display_name": strip_html_text(ch["name_html"]),
            "mode": "direct+items" if (is_direct and rel_items) else ("direct" if is_direct else "items_only"),
            "champion_diff": direct_champ_map.get(rid),
            "item_diffs": rel_items,
            "leaves": selected_leaves,
        })

    # 2) Sözlük hedeflerini belirle
    item_patterns_all = [
        build_word_pattern(t)
        for it in diff_items
        for t in item_search_terms(it)
        if len(norm_tr(t)) >= 3
    ]
    any_gold_changed = any("gold" in it.get("changes", {}) for it in diff_items)
    any_stat_changed = any(
        "stat_lines" in it.get("changes", {}) or "raw_stats" in it.get("changes", {})
        for it in diff_items
    )
    direct_champ_patterns = [
        build_word_pattern(alias)
        for rid in direct_champ_map
        for alias in CHAMPION_SEARCH_ALIASES.get(rid, (rid,))
    ]

    glossary_targets: list[dict] = []
    for sec_idx, sec in enumerate(glossary_data.get("sections", [])):
        sec_id = sec.get("id")
        items = sec.get("items", [])
        sec_text = norm_tr(sec.get("title_html", "") + " " + " ".join(it.get("html", "") for it in items))

        matched = False
        if item_patterns_all and any(pat.search(sec_text) for pat in item_patterns_all):
            matched = True
        if any_gold_changed and sec_id == 3:
            matched = True
        if any_stat_changed and sec_id == 9 and any("delme" in norm_tr(str(it)) or "nüfuz" in norm_tr(str(it)) for it in diff_items):
            matched = True
        if direct_champ_patterns and any(pat.search(sec_text) for pat in direct_champ_patterns):
            matched = True

        if matched:
            sec_leaves = [(f"sections[{sec_idx}].items[{i}].html", it["html"]) for i, it in enumerate(items)]
            glossary_targets.append({
                "sec_idx": sec_idx,
                "sec_id": sec_id,
                "title": strip_html_text(sec.get("title_html", f"Bölüm {sec_id}")),
                "leaves": sec_leaves,
            })

    # 3) Ortak ban havuzu hedefleri
    ban_leaves: list[tuple[str, str]] = []
    if direct_champ_patterns:
        for i, bitem in enumerate(champions_data.get("master_ban_pool", {}).get("items", [])):
            nb = norm_tr(bitem.get("html", ""))
            if any(pat.search(nb) for pat in direct_champ_patterns):
                ban_leaves.append((f"master_ban_pool.items[{i}].html", bitem["html"]))

    return {
        "champions": champ_targets,
        "glossary": glossary_targets,
        "ban_pool": ban_leaves,
    }


def call_gemini_api(
    *,
    api_key: str,
    model: str,
    thinking_level: str,
    api_surface: str,
    user_payload: dict,
) -> dict:
    user_text = json.dumps(user_payload, ensure_ascii=False, indent=2)

    if api_surface == "interactions":
        url = INTERACTIONS_URL
        headers = {
            "x-goog-api-key": api_key,
            "Content-Type": "application/json; charset=utf-8",
            "Api-Revision": "2026-05-20",
            "User-Agent": "LoL-Cep-Rehberi-Updater/6.4",
        }
        body = {
            "model": model,
            "system_instruction": SYSTEM_PROMPT,
            "input": user_text,
            "store": False,
            "generation_config": {"thinking_level": thinking_level},
            "response_format": {
                "type": "text",
                "mime_type": "application/json",
                "schema": UPDATE_JSON_SCHEMA,
            },
        }
    else:
        url = GENERATE_CONTENT_URL_TMPL.format(model=model)
        headers = {
            "x-goog-api-key": api_key,
            "Content-Type": "application/json; charset=utf-8",
            "User-Agent": "LoL-Cep-Rehberi-Updater/6.4",
        }
        body = {
            "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
            "contents": [{"parts": [{"text": user_text}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "responseJsonSchema": UPDATE_JSON_SCHEMA,
            },
        }

    data_bytes = json.dumps(body, ensure_ascii=False).encode("utf-8")
    retry_delays = (2, 4, 8)
    last_error: Exception | None = None

    for attempt in range(len(retry_delays) + 1):
        req = urllib.request.Request(url, data=data_bytes, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                raw = resp.read().decode("utf-8")
                parsed = json.loads(raw)
                return extract_structured_json(parsed, api_surface)
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="replace")
            last_error = RuntimeError(f"Gemini API HTTP {exc.code}: {err_body}")
            if exc.code in (429, 500, 502, 503, 504) and attempt < len(retry_delays):
                time.sleep(retry_delays[attempt])
                continue
            raise last_error from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            last_error = RuntimeError(f"Gemini API bağlantı hatası: {exc}")
            if attempt < len(retry_delays):
                time.sleep(retry_delays[attempt])
                continue
            raise last_error from exc

    assert last_error is not None
    raise last_error


def extract_structured_json(api_response: dict, api_surface: str) -> dict:
    text_out = ""
    if api_surface == "interactions":
        steps = api_response.get("steps", [])
        for step in reversed(steps):
            if step.get("type") == "model_output":
                parts = [
                    c.get("text", "")
                    for c in step.get("content", [])
                    if c.get("type") == "text" and isinstance(c.get("text"), str)
                ]
                text_out = "".join(parts).strip()
                if text_out:
                    break
    else:
        candidates = api_response.get("candidates", [])
        if candidates:
            parts = candidates[0].get("content", {}).get("parts", [])
            text_out = "".join(p.get("text", "") for p in parts if isinstance(p.get("text"), str)).strip()

    if not text_out:
        raise ValueError(f"Gemini API yanıtında metin çıktısı bulunamadı: {json.dumps(api_response, ensure_ascii=False)[:400]}")

    result = json.loads(text_out)
    if not isinstance(result, dict) or not isinstance(result.get("updates"), list):
        raise ValueError(f"Beklenen 'updates' dizisi bulunamadı: {text_out[:300]}")
    return result


def update_version_metadata(
    *,
    base_html: str,
    champions_data: dict,
    glossary_data: dict,
    new_patch: str,
) -> tuple[str, list[dict]]:
    changes: list[dict] = []

    def sub_track(text: str, pattern: str, repl: str, target_label: str) -> str:
        updated, count = re.subn(pattern, repl, text, count=1)
        if count and updated != text:
            changes.append({"target": target_label, "before": text.strip(), "after": updated.strip()})
            return updated
        return text

    # 1) templates/base.html
    new_base = base_html
    lines = new_base.splitlines(keepends=True)
    for idx, line in enumerate(lines):
        if "<title>" in line:
            lines[idx] = sub_track(line, r"(\d+\.\d+)\s+Yaması", f"{new_patch} Yaması", "templates/base.html <title>")
        elif 'class="version-badge"' in line:
            lines[idx] = sub_track(line, r"\((\d+\.\d+)\s+YAMASI\)", f"({new_patch} YAMASI)", "templates/base.html .version-badge")
        elif "<footer" in line:
            lines[idx] = sub_track(line, r"•\s*(\d+\.\d+)\s+Yaması\s*•", f"• {new_patch} Yaması •", "templates/base.html <footer>")
    new_base = "".join(lines)

    # 2) data/champions.json meta
    meta = champions_data.get("meta", {})
    if meta.get("patch") != new_patch:
        changes.append({"target": "data/champions.json meta.patch", "before": str(meta.get("patch")), "after": new_patch})
        meta["patch"] = new_patch
    if isinstance(meta.get("title"), str):
        meta["title"] = sub_track(meta["title"], r"(\d+\.\d+)\s+Yaması", f"{new_patch} Yaması", "data/champions.json meta.title")

    # 3) data/glossary.json hedefli alanlar
    if isinstance(glossary_data.get("title_html"), str):
        glossary_data["title_html"] = sub_track(
            glossary_data["title_html"], r"(\d+\.\d+)\s+Yaması", f"{new_patch} Yaması", "data/glossary.json title_html"
        )

    for sec_idx, sec in enumerate(glossary_data.get("sections", [])):
        t = sec.get("title_html", "")
        new_t = sub_track(t, r"\((\d+\.\d+)\s+Güncel\)", f"({new_patch} Güncel)", f"data/glossary.json sections[{sec_idx}].title_html")
        if new_t == t:
            new_t = sub_track(t, r"(\d+\.\d+)\s+Yaması", f"{new_patch} Yaması", f"data/glossary.json sections[{sec_idx}].title_html")
        sec["title_html"] = new_t

    secs = glossary_data.get("sections", [])
    if len(secs) > 2 and len(secs[2].get("items", [])) > 2:
        secs[2]["items"][2]["html"] = sub_track(
            secs[2]["items"][2]["html"],
            r"\((\d+\.\d+)\s+Güncel\)",
            f"({new_patch} Güncel)",
            "data/glossary.json sections[2].items[2].html",
        )
    if len(secs) > 16 and len(secs[16].get("items", [])) > 1:
        secs[16]["items"][0]["html"] = sub_track(
            secs[16]["items"][0]["html"],
            r"•\s*(\d+\.\d+)\s+Yaması",
            f"• {new_patch} Yaması",
            "data/glossary.json sections[16].items[0].html",
        )
        secs[16]["items"][1]["html"] = sub_track(
            secs[16]["items"][1]["html"],
            r"(\d+\.\d+)\s+yamasındaki referans kurulumlardır",
            f"{new_patch} yamasındaki referans kurulumlardır",
            "data/glossary.json sections[16].items[1].html",
        )

    return new_base, changes


def prepare_workspace(dry_run: bool) -> tuple[Path, Path | None]:
    if dry_run:
        staging = ROOT / "data" / "_dry_run"
        if staging.exists():
            shutil.rmtree(staging)
        (staging / "templates").mkdir(parents=True, exist_ok=True)
        (staging / "data").mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / "build.py", staging / "build.py")
        shutil.copy2(ROOT / "templates" / "base.html", staging / "templates" / "base.html")
        shutil.copy2(ROOT / "data" / "champions.json", staging / "data" / "champions.json")
        shutil.copy2(ROOT / "data" / "glossary.json", staging / "data" / "glossary.json")
        shutil.copy2(ROOT / "data" / "item_map.json", staging / "data" / "item_map.json")
        return staging, None

    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    backup_dir = ROOT / "data" / "_backup" / ts
    (backup_dir / "templates").mkdir(parents=True, exist_ok=True)
    (backup_dir / "data").mkdir(parents=True, exist_ok=True)
    (backup_dir / "dist").mkdir(parents=True, exist_ok=True)

    shutil.copy2(ROOT / "templates" / "base.html", backup_dir / "templates" / "base.html")
    shutil.copy2(ROOT / "data" / "champions.json", backup_dir / "data" / "champions.json")
    shutil.copy2(ROOT / "data" / "glossary.json", backup_dir / "data" / "glossary.json")
    dist_file = ROOT / "dist" / "index.html"
    if dist_file.exists():
        shutil.copy2(dist_file, backup_dir / "dist" / "index.html")
    return ROOT, backup_dir


def restore_backup(backup_dir: Path) -> None:
    shutil.copy2(backup_dir / "templates" / "base.html", ROOT / "templates" / "base.html")
    shutil.copy2(backup_dir / "data" / "champions.json", ROOT / "data" / "champions.json")
    shutil.copy2(backup_dir / "data" / "glossary.json", ROOT / "data" / "glossary.json")
    backed_dist = backup_dir / "dist" / "index.html"
    if backed_dist.exists():
        shutil.copy2(backed_dist, ROOT / "dist" / "index.html")


def render_update_report(
    *,
    dry_run: bool,
    diff_meta: dict,
    new_patch: str,
    model_name: str,
    api_surface: str,
    api_calls: int,
    targets: dict,
    applied_changes: list[dict],
    version_changes: list[dict],
    build_stdout: str,
    dist_bytes: int,
) -> str:
    mode_label = "DRY-RUN (Yalıtılmış Test Kopyası)" if dry_run else "CANLI GÜNCELLEME"
    targeted_champs = [f"{t['display_name']} (`{t['riot_id']}`, {t['mode']})" for t in targets["champions"]]
    targeted_glossary = [f"Bölüm {t['sec_id']}: {t['title']}" for t in targets["glossary"]]

    lines: list[str] = [
        f"# Rehber Güncelleme Raporu ({diff_meta.get('old_version')} → {diff_meta.get('new_version')} / {new_patch} Yaması)",
        "",
        f"- **Çalışma Zamanı (UTC):** `{datetime.now(timezone.utc).isoformat()}`",
        f"- **Çalışma Modu:** `{mode_label}`",
        f"- **Model / Yüzey:** `{model_name}` (`{api_surface}`)",
        f"- **Toplam API Çağrısı:** `{api_calls}`",
        f"- **Derlenen Çıktı:** `dist/index.html` (`{dist_bytes}` bayt)",
        "",
        "## 1. Hedefleme Özeti (Parça Parça İşleme)",
        "",
        f"- **Hedeflenen Şampiyonlar ({len(targeted_champs)}/13):** {', '.join(targeted_champs) if targeted_champs else 'Yok'}",
        f"- **Atlanan Şampiyonlar:** {13 - len(targeted_champs)}/13",
        f"- **Hedeflenen Sözlük Bölümleri ({len(targeted_glossary)}/17):** {', '.join(targeted_glossary) if targeted_glossary else 'Yok'}",
        f"- **Ortak Ban Havuzu Yaprakları:** {len(targets['ban_pool'])}",
        "",
        "## 2. İçerik Değişiklikleri (Eski / Yeni Karşılaştırmalı)",
        "",
    ]

    if not applied_changes:
        lines.append("> Mevcut rehber metinleri yeni yama değerleriyle zaten uyumlu olduğu için metin değişikliği gerekmedi (idempotent kontrol başarılı).")
        lines.append("")
    else:
        for idx, chg in enumerate(applied_changes, 1):
            lines.append(f"### {idx}. {chg['scope']} — `{chg['path']}`")
            lines.append("")
            lines.append(f"- **Gerekçe:** {chg['reason']}")
            lines.append("")
            lines.append("**Eski HTML:**")
            lines.append("```html")
            lines.append(chg["before"])
            lines.append("```")
            lines.append("**Yeni HTML:**")
            lines.append("```html")
            lines.append(chg["after"])
            lines.append("```")
            diff_lines = list(
                difflib.unified_diff(
                    chg["before"].splitlines(),
                    chg["after"].splitlines(),
                    fromfile="eski",
                    tofile="yeni",
                    lineterm="",
                )
            )
            if diff_lines:
                lines.append("**Satır Farkı:**")
                lines.append("```diff")
                lines.extend(diff_lines)
                lines.append("```")
            lines.append("")

    lines.append("## 3. Başlık / Alt Bilgi ve Yama Sürüm Etiketi Değişiklikleri")
    lines.append("")
    if not version_changes:
        lines.append(f"> Sürüm etiketleri zaten `{new_patch}` ile günceldi.")
        lines.append("")
    else:
        lines.append("| Hedef | Eski | Yeni |")
        lines.append("| --- | --- | --- |")
        for vc in version_changes:
            b = " ".join(vc["before"].split()).replace("|", "\\|")
            a = " ".join(vc["after"].split()).replace("|", "\\|")
            lines.append(f"| `{vc['target']}` | {b} | {a} |")
        lines.append("")

    lines.append("## 4. Derleme (`build.py`) Çıktısı")
    lines.append("")
    lines.append("```text")
    lines.append(build_stdout.strip())
    lines.append("```")
    lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="patch_diff.json ile LoL Cep Rehberini Gemini API üzerinden günceller.")
    parser.add_argument("--dry-run", action="store_true", help="Canlı dosyalara dokunmadan data/_dry_run üzerinde test et")
    parser.add_argument("--diff", type=Path, default=DEFAULT_DIFF_PATH, help="Yama fark JSON dosyası yolu")
    parser.add_argument("--model", default=os.environ.get("GEMINI_MODEL", DEFAULT_MODEL), help="Gemini model kimliği")
    parser.add_argument(
        "--thinking-level",
        default="medium",
        choices=("low", "medium", "high", "xhigh"),
        help="Gemini 4 düşünme seviyesi",
    )
    parser.add_argument(
        "--api-surface",
        default="interactions",
        choices=("interactions", "generate-content"),
        help="Kullanılacak Gemini REST yüzeyi",
    )
    parser.add_argument("--patch-label", default=None, help="Rehberdeki görünen yama etiketi (ör. 26.24)")
    parser.add_argument("--mock-response", type=Path, default=None, help="Çevrimdışı testler için sahte JSON yanıt dosyası")
    args = parser.parse_args()

    if not args.diff.exists():
        print(f"HATA: Fark dosyası bulunamadı: {args.diff}", file=sys.stderr)
        sys.exit(1)

    diff_data = json.loads(args.diff.read_text(encoding="utf-8"))
    diff_champs = diff_data.get("champions", [])
    diff_items = diff_data.get("items", [])

    if not diff_champs and not diff_items:
        print("Güncelleme gerekmiyor: 13 şampiyonda ve rehber eşyalarında değişiklik bulunmadı.")
        sys.exit(0)

    mock_map: dict | None = None
    api_key: str | None = None
    if args.mock_response is not None:
        mock_map = json.loads(args.mock_response.read_text(encoding="utf-8"))
    else:
        api_key = load_api_key()

    champions_raw = json.loads((ROOT / "data" / "champions.json").read_text(encoding="utf-8"))
    glossary_raw = json.loads((ROOT / "data" / "glossary.json").read_text(encoding="utf-8"))
    item_map_raw = json.loads((ROOT / "data" / "item_map.json").read_text(encoding="utf-8"))

    enriched_items = enrich_diff_items(diff_items, item_map_raw)
    targets = select_affected_targets(champions_raw, glossary_raw, diff_champs, enriched_items)

    print(
        f"Hedef Analizi: {len(targets['champions'])}/13 şampiyon, "
        f"{len(targets['glossary'])}/17 sözlük bölümü, "
        f"{len(targets['ban_pool'])} ban havuzu maddesi etkilendi."
    )
    for ct in targets["champions"]:
        print(f"  - Şampiyon: {ct['riot_id']} ({ct['mode']}, {len(ct['leaves'])} yaprak)")
    for gt in targets["glossary"]:
        print(f"  - Sözlük: Bölüm {gt['sec_id']} ({len(gt['leaves'])} yaprak)")

    if mock_map is None and not api_key:
        print(
            "HATA: GEMINI_API_KEY ortam değişkeni (veya .env) bulunamadı. "
            "Lütfen GEMINI_API_KEY tanımlayıp tekrar deneyin.",
            file=sys.stderr,
        )
        sys.exit(2)

    model_name = resolve_model_name(args.model)
    diff_meta = diff_data.get("meta", {})
    new_patch = args.patch_label or dd_version_to_guide_patch(str(diff_meta.get("new_version", "")))

    work_root, backup_dir = prepare_workspace(args.dry_run)
    try:
        champions_json_path = work_root / "data" / "champions.json"
        glossary_json_path = work_root / "data" / "glossary.json"
        base_html_path = work_root / "templates" / "base.html"

        champions_data = json.loads(champions_json_path.read_text(encoding="utf-8"))
        glossary_data = json.loads(glossary_json_path.read_text(encoding="utf-8"))
        base_html = base_html_path.read_text(encoding="utf-8")

        champ_by_rid = {ch["riot_id"]: ch for ch in champions_data["champions"]}
        applied_changes: list[dict] = []
        api_calls = 0

        def invoke_chunk(chunk_key: str, payload: dict) -> dict:
            nonlocal api_calls
            api_calls += 1
            if mock_map is not None:
                return mock_map.get(chunk_key, {"updates": []})
            assert api_key is not None
            return call_gemini_api(
                api_key=api_key,
                model=model_name,
                thinking_level=args.thinking_level,
                api_surface=args.api_surface,
                user_payload=payload,
            )

        # 1) Şampiyon parçalarını güncelle
        for ct in targets["champions"]:
            rid = ct["riot_id"]
            leaves_dict = dict(ct["leaves"])
            payload = {
                "scope": "champion",
                "riot_id": rid,
                "display_name": ct["display_name"],
                "old_version": diff_meta.get("old_version"),
                "new_version": diff_meta.get("new_version"),
                "target_guide_patch": new_patch,
                "champion_diff": ct["champion_diff"],
                "item_diffs": ct["item_diffs"],
                "leaves": [{"path": p, "html": h} for p, h in ct["leaves"]],
            }
            resp = invoke_chunk(rid, payload)
            champ_obj = champ_by_rid[rid]
            for upd in resp.get("updates", []):
                path = upd["path"]
                orig = leaves_dict.get(path, "")
                changed, clean_html = validate_html_update(orig, upd["updated_html"], path, set(leaves_dict))
                if changed:
                    apply_champion_leaf(champ_obj, path, clean_html)
                    applied_changes.append({
                        "scope": f"Şampiyon: {ct['display_name']} ({rid})",
                        "path": path,
                        "reason": upd.get("reason", ""),
                        "before": orig,
                        "after": clean_html,
                    })

        # 2) Sözlük bölümlerini güncelle
        for gt in targets["glossary"]:
            sec_idx = gt["sec_idx"]
            leaves_dict = dict(gt["leaves"])
            payload = {
                "scope": "glossary_section",
                "section_id": gt["sec_id"],
                "section_title": gt["title"],
                "old_version": diff_meta.get("old_version"),
                "new_version": diff_meta.get("new_version"),
                "target_guide_patch": new_patch,
                "champion_diffs": diff_champs,
                "item_diffs": enriched_items,
                "leaves": [{"path": p, "html": h} for p, h in gt["leaves"]],
            }
            resp = invoke_chunk(f"glossary_{gt['sec_id']}", payload)
            for upd in resp.get("updates", []):
                path = upd["path"]
                orig = leaves_dict.get(path, "")
                changed, clean_html = validate_html_update(orig, upd["updated_html"], path, set(leaves_dict))
                if changed:
                    m = re.fullmatch(r"sections\[(\d+)\]\.items\[(\d+)\]\.html", path)
                    if not m:
                        raise ValueError(f"Beklenmeyen sözlük yolu: {path}")
                    glossary_data["sections"][int(m.group(1))]["items"][int(m.group(2))]["html"] = clean_html
                    applied_changes.append({
                        "scope": f"Genel Sözlük (Bölüm {gt['sec_id']})",
                        "path": path,
                        "reason": upd.get("reason", ""),
                        "before": orig,
                        "after": clean_html,
                    })

        # 3) Ortak ban havuzu (yalnızca ilgili şampiyon değiştiyse)
        if targets["ban_pool"]:
            leaves_dict = dict(targets["ban_pool"])
            payload = {
                "scope": "master_ban_pool",
                "old_version": diff_meta.get("old_version"),
                "new_version": diff_meta.get("new_version"),
                "target_guide_patch": new_patch,
                "champion_diffs": diff_champs,
                "leaves": [{"path": p, "html": h} for p, h in targets["ban_pool"]],
            }
            resp = invoke_chunk("master_ban_pool", payload)
            for upd in resp.get("updates", []):
                path = upd["path"]
                orig = leaves_dict.get(path, "")
                changed, clean_html = validate_html_update(orig, upd["updated_html"], path, set(leaves_dict))
                if changed:
                    m = re.fullmatch(r"master_ban_pool\.items\[(\d+)\]\.html", path)
                    if not m:
                        raise ValueError(f"Beklenmeyen ban havuzu yolu: {path}")
                    champions_data["master_ban_pool"]["items"][int(m.group(1))]["html"] = clean_html
                    applied_changes.append({
                        "scope": "Ortak Ban Havuzu",
                        "path": path,
                        "reason": upd.get("reason", ""),
                        "before": orig,
                        "after": clean_html,
                    })

        # 4) Başlık / alt bilgi yama sürüm numarasını güncelle
        updated_base_html, version_changes = update_version_metadata(
            base_html=base_html,
            champions_data=champions_data,
            glossary_data=glossary_data,
            new_patch=new_patch,
        )

        # 5) Dosyaları yaz ve build.py ile derle
        champions_json_path.write_text(json.dumps(champions_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        glossary_json_path.write_text(json.dumps(glossary_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        base_html_path.write_text(updated_base_html, encoding="utf-8")

        build_proc = subprocess.run(
            [sys.executable, str(work_root / "build.py")],
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        dist_html_path = work_root / "dist" / "index.html"
        dist_bytes = dist_html_path.stat().st_size

        report_text = render_update_report(
            dry_run=args.dry_run,
            diff_meta=diff_meta,
            new_patch=new_patch,
            model_name=model_name,
            api_surface=args.api_surface,
            api_calls=api_calls,
            targets=targets,
            applied_changes=applied_changes,
            version_changes=version_changes,
            build_stdout=build_proc.stdout,
            dist_bytes=dist_bytes,
        )
        report_path = work_root / "data" / "update_report.md"
        report_path.write_text(report_text, encoding="utf-8")

        print(f"Tamamlandı ({'DRY-RUN' if args.dry_run else 'CANLI'}): {len(applied_changes)} içerik, {len(version_changes)} sürüm değişikliği.")
        print(f"Derleme: {build_proc.stdout.strip()}")
        print(f"Rapor yazıldı: {report_path.relative_to(ROOT)}")

    except Exception:
        if backup_dir is not None:
            restore_backup(backup_dir)
            print("Hata nedeniyle canlı dosyalar yedekten geri yüklendi.", file=sys.stderr)
        raise


if __name__ == "__main__":
    main()
