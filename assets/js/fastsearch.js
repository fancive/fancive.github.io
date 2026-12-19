// PaperMod bundles this override with its local copy of Fuse.js on /search/.
import { fuseOpts } from "@params";

const box = document.getElementById("searchbox");
const input = document.getElementById("searchInput");
const status = document.getElementById("searchStatus");
const results = document.getElementById("searchResults");

const SHORT_LATIN_RE = /^[a-z0-9][a-z0-9+#]{0,2}$/i;
const ENTITIES = {
    amp: "&", lt: "<", gt: ">", quot: '"', apos: "'", nbsp: " ",
    ldquo: "“", rdquo: "”", lsquo: "‘", rsquo: "’", hellip: "…", mdash: "—", ndash: "–",
};

let engine;
box.hidden = false;
input.focus();

function decodeEntities(text) {
    return (text || "").replace(/&(#x?[0-9a-f]+|[a-z]+);/gi, (match, code) => {
        if (code[0] === "#") {
            const cp = code[1] === "x" || code[1] === "X"
                ? parseInt(code.slice(2), 16)
                : parseInt(code.slice(1), 10);
            return Number.isFinite(cp) && cp >= 0 && cp <= 0x10ffff ? String.fromCodePoint(cp) : match;
        }
        return ENTITIES[code.toLowerCase()] ?? match;
    });
}

function slugFromPermalink(permalink) {
    return (permalink || "")
        .replace(/^https?:\/\/[^/]+/i, "")
        .replace(/^\/(?:posts\/)?|\/+$/g, "");
}

function isAsciiAlnum(ch) {
    if (!ch) return false;
    const code = ch.charCodeAt(0);
    return (code >= 48 && code <= 57) || (code >= 65 && code <= 90) || (code >= 97 && code <= 122);
}

function escapeRegExp(text) {
    return text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function buildMatcher(query) {
    const lower = query.toLowerCase();
    const isShortLatin = SHORT_LATIN_RE.test(query);
    const parts = query.split(/[-_\s]+/).filter(Boolean);
    const sepRegex = parts.length > 1
        ? new RegExp(parts.map(escapeRegExp).join("[-_\\s]+"), "i")
        : null;

    function find(text, fromIndex = 0) {
        if (!text) return null;
        const hay = text.toLowerCase();
        if (isShortLatin) {
            const checkLeft = isAsciiAlnum(lower[0]);
            const checkRight = isAsciiAlnum(lower[lower.length - 1]);
            let idx = hay.indexOf(lower, fromIndex);
            while (idx !== -1) {
                const leftOk = !checkLeft || !isAsciiAlnum(text[idx - 1]);
                const rightOk = !checkRight || !isAsciiAlnum(text[idx + lower.length]);
                if (leftOk && rightOk) return { start: idx, length: lower.length };
                idx = hay.indexOf(lower, idx + 1);
            }
            return null;
        }
        const idx = hay.indexOf(lower, fromIndex);
        if (idx !== -1) return { start: idx, length: lower.length };
        if (sepRegex) {
            const slice = fromIndex ? text.slice(fromIndex) : text;
            const match = sepRegex.exec(slice);
            if (match) return { start: fromIndex + match.index, length: match[0].length };
        }
        return null;
    }

    function count(text, cap = 8) {
        let hits = 0;
        let pos = 0;
        while (hits < cap) {
            const hit = find(text, pos);
            if (!hit) break;
            hits += 1;
            pos = hit.start + Math.max(1, hit.length);
        }
        return hits;
    }

    function isExactTerm(text) {
        if (!text) return false;
        if (text.toLowerCase() === lower) return true;
        if (sepRegex) {
            const match = sepRegex.exec(text);
            return Boolean(match && match.index === 0 && match[0].length === text.length);
        }
        return false;
    }

    return { query, lower, isShortLatin, find, count, isExactTerm };
}

function appendHighlighted(element, text, matcher) {
    const hit = matcher.find(text);
    if (!hit) {
        element.append(text);
        return;
    }
    const mark = document.createElement("mark");
    mark.textContent = text.slice(hit.start, hit.start + hit.length);
    element.append(text.slice(0, hit.start), mark, text.slice(hit.start + hit.length));
}

function buildExcerpt(content, hit) {
    let start = Math.max(0, hit.start - 40);
    let end = Math.min(content.length, hit.start + hit.length + 68);
    if (start > 0 && isAsciiAlnum(content[start - 1]) && isAsciiAlnum(content[start])) {
        let shift = 0;
        while (shift < 14 && start + shift < hit.start && isAsciiAlnum(content[start + shift])) shift += 1;
        if (start + shift < hit.start) start += shift;
    }
    if (end < content.length && isAsciiAlnum(content[end - 1]) && isAsciiAlnum(content[end])) {
        let shift = 0;
        while (shift < 14 && end + shift < content.length && isAsciiAlnum(content[end + shift])) shift += 1;
        end += shift;
    }
    const before = content.slice(start, hit.start).replace(/\s+/g, " ").trimStart();
    const matched = content.slice(hit.start, hit.start + hit.length);
    const after = content.slice(hit.start + hit.length, end).replace(/\s+/g, " ").trimEnd();
    return (start ? "…" : "") + before + matched + after + (end < content.length ? "…" : "");
}

function evaluateResult(result, matcher) {
    const { item } = result;
    const titleHit = matcher.find(item.title);
    const matchedTags = item.tags.filter(tag => matcher.find(tag));
    const matchedCategories = item.categories.filter(cat => matcher.find(cat));
    const summaryHit = matcher.find(item.summary);
    const slugHit = matcher.find(slugFromPermalink(item.permalink));
    const contentHit = matcher.find(item.content);
    const hasDirectHit = Boolean(
        titleHit || matchedTags.length || matchedCategories.length || summaryHit || slugHit || contentHit
    );

    if (matcher.isShortLatin && !hasDirectHit) return null;

    let rank = 0;
    if (titleHit) rank += 120;
    if (matchedTags.length) {
        rank += 80 + (matchedTags.some(tag => matcher.isExactTerm(tag)) ? 25 : 0);
    }
    if (matchedCategories.length) {
        rank += 70 + (matchedCategories.some(cat => matcher.isExactTerm(cat)) ? 20 : 0);
    }
    if (summaryHit) rank += 40;
    if (slugHit) rank += 15;
    if (contentHit) rank += 10 + Math.min(8, matcher.count(item.content, 8));

    if (!hasDirectHit && Array.isArray(result.matches)) {
        const fuzzyKeys = new Set(result.matches.map(match => match.key));
        if (fuzzyKeys.has("title")) rank += 8;
        if (fuzzyKeys.has("tags")) rank += 6;
        if (fuzzyKeys.has("categories")) rank += 5;
        if (fuzzyKeys.has("summary")) rank += 4;
        if (fuzzyKeys.has("permalink")) rank += 2;
        if (fuzzyKeys.has("content")) rank += 1;
    }

    return {
        item,
        score: result.score ?? 1,
        rank,
        titleHit,
        matchedTags,
        matchedCategories,
        summaryHit,
        slugHit,
        contentHit,
    };
}

function resultRow(entry, matcher) {
    const { item, titleHit, matchedTags, matchedCategories, summaryHit, slugHit, contentHit } = entry;
    const row = document.createElement("li");
    const link = document.createElement("a");
    link.href = item.permalink;
    appendHighlighted(link, item.title, matcher);

    const summary = document.createElement("p");
    const hasFrontMatch = Boolean(titleHit || summaryHit || matchedTags.length || matchedCategories.length);
    const bodyOnly = !hasFrontMatch && Boolean(contentHit);
    const excerpt = (bodyOnly || (!item.summary && contentHit)) ? buildExcerpt(item.content, contentHit) : item.summary;
    appendHighlighted(summary, excerpt, matcher);

    const meta = document.createElement("small");
    const parts = [];
    if (item.date) parts.push({ text: item.date, highlight: false });
    for (const cat of item.categories) parts.push({ text: cat, highlight: true });
    for (const tag of matchedTags.slice(0, 3)) parts.push({ text: tag, highlight: true });
    if (bodyOnly) parts.push({ text: "正文匹配", highlight: false });
    else if (!hasFrontMatch && slugHit) parts.push({ text: "链接匹配", highlight: false });

    parts.forEach((part, idx) => {
        if (idx) meta.append(" · ");
        if (part.highlight) appendHighlighted(meta, part.text, matcher);
        else meta.append(part.text);
    });

    row.append(link, summary, meta);
    return row;
}

function search() {
    if (!engine) return;
    const query = input.value.trim();
    results.replaceChildren();
    if (!query) {
        status.textContent = "可搜索标题、主题、标签和正文。";
        return;
    }

    const matcher = buildMatcher(query);
    const matches = engine
        .search(query)
        .map(result => evaluateResult(result, matcher))
        .filter(Boolean)
        .sort((a, b) => (b.rank - a.rank) || (a.score - b.score) || (b.item.date || "").localeCompare(a.item.date || ""));

    const shown = matches.slice(0, fuseOpts.limit);
    status.textContent = !matches.length ? "没有匹配的结果。试试更短的关键词，或按主题浏览。"
        : matches.length > shown.length ? `找到 ${matches.length} 条结果，显示前 ${shown.length} 条`
        : `找到 ${matches.length} 条结果`;
    results.replaceChildren(...shown.map(entry => resultRow(entry, matcher)));
}

input.addEventListener("input", event => {
    if (!event.isComposing) search();
});
input.addEventListener("compositionend", search);
box.addEventListener("keydown", event => {
    if (event.isComposing || event.altKey || event.ctrlKey || event.metaKey) return;
    const row = event.target.closest("li");
    let target;
    switch (event.key) {
        case "Escape":
            input.value = "";
            search();
            target = input;
            break;
        case "ArrowDown":
            target = (row ? row.nextElementSibling : results.firstElementChild)?.querySelector("a");
            break;
        case "ArrowUp":
            if (row) target = row.previousElementSibling?.querySelector("a") || input;
            break;
        case "Enter":
            if (event.target === input) results.querySelector("a")?.click();
            break;
    }
    if (target) {
        event.preventDefault();
        target.focus();
    }
});

async function loadIndex() {
    try {
        const response = await fetch("../index.json");
        if (!response.ok) throw new Error(response.status);
        const rawPages = await response.json();
        const pages = rawPages.map(page => ({
            ...page,
            title: decodeEntities(page.title),
            summary: decodeEntities(page.summary),
            content: decodeEntities(page.content),
            categories: Array.isArray(page.categories) ? page.categories : [],
            tags: Array.isArray(page.tags) ? page.tags : [],
        }));
        const keys = (fuseOpts.keys || []).map(key => {
            if (typeof key === "string") {
                return key === "permalink" ? { name: key, getFn: item => slugFromPermalink(item.permalink) } : key;
            }
            return key.name === "permalink" ? { ...key, getFn: item => slugFromPermalink(item.permalink) } : key;
        });
        engine = new Fuse(pages, {
            ignoreLocation: true,
            threshold: fuseOpts.threshold,
            includeScore: true,
            includeMatches: true,
            keys,
        });
    } catch {
        status.textContent = "搜索索引加载失败。请刷新重试，或使用下方的分类导航。";
        return;
    }
    search(); // Include queries entered while the index was loading.
}

loadIndex();
