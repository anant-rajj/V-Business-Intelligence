import Foundation

/// Structured Markdown → HTML renderer (GFM subset: headings, emphasis,
/// strikethrough, code, lists, tables, blockquotes, links, rules).
/// Two-phase: block parser produces an AST, inline parser emits HTML.
/// No regex-based string replacement — real tokenization.
struct MarkdownRenderer: @unchecked Sendable {

    // MARK: - Public API

    /// Full standalone HTML document (self-contained, offline).
    func renderDocument(markdown: String, title: String) -> String {
        """
        <!DOCTYPE html>
        <html><head><meta charset="utf-8"><title>\(escapeAttr(title))</title>
        <style>
        body{font-family:-apple-system,"Helvetica Neue",sans-serif;max-width:760px;margin:40px auto;padding:0 24px;color:#1a1a1a;line-height:1.6;font-size:15px}
        h1{font-size:26px;border-bottom:2px solid #ddd;padding-bottom:8px}
        h2{font-size:21px;border-bottom:1px solid #eee;padding-bottom:6px;margin-top:28px}
        h3{font-size:17px;margin-top:22px}
        table{border-collapse:collapse;width:100%;margin:16px 0;font-size:14px}
        th,td{border:1px solid #ccc;padding:7px 10px;text-align:left}
        th{background:#f4f6fb}
        code{font-family:Menlo,monospace;font-size:13px;background:#f2f2f2;padding:1px 5px;border-radius:4px}
        pre{background:#f7f7f9;border:1px solid #e4e4e8;border-radius:8px;padding:14px;overflow-x:auto}
        pre code{background:none;padding:0}
        blockquote{border-left:4px solid #2563eb;margin:12px 0;padding:6px 16px;color:#444;background:#f6f8ff}
        a{color:#1d4ed8}
        hr{border:none;border-top:1px solid #ddd;margin:24px 0}
        ul,ol{padding-left:24px}
        li{margin:4px 0}
        </style></head><body>
        \(renderFragment(markdown: markdown, forNotes: false))
        </body></html>
        """
    }

    /// HTML fragment for Apple Notes. Notes renders <table>, <b>, <i>, <hN>
    /// but flattens <ul>/<ol> — lists become bullet divs there.
    func renderNotesHTML(markdown: String) -> String {
        renderFragment(markdown: markdown, forNotes: true)
    }

    // MARK: - Block parsing

    private func renderFragment(markdown: String, forNotes: Bool) -> String {
        var html = ""
        let lines = markdown.components(separatedBy: "\n")
        var i = 0
        var para: [String] = []

        func flushPara() {
            guard !para.isEmpty else { return }
            html += "<p>\(inline(para.joined(separator: " "), forNotes: forNotes))</p>\n"
            para.removeAll()
        }

        while i < lines.count {
            let line = lines[i]
            let trimmed = line.trimmingCharacters(in: .whitespaces)

            if trimmed.isEmpty { flushPara(); i += 1; continue }

            // Fenced code
            if trimmed.hasPrefix("```") {
                flushPara()
                var code: [String] = []
                i += 1
                while i < lines.count && !lines[i].trimmingCharacters(in: .whitespaces).hasPrefix("```") {
                    code.append(lines[i]); i += 1
                }
                i += 1 // skip closing fence
                html += "<pre><code>\(escapeHtml(code.joined(separator: "\n")))</code></pre>\n"
                continue
            }

            // Heading
            if let h = headingLevel(trimmed) {
                flushPara()
                let text = String(trimmed.dropFirst(h)).trimmingCharacters(in: .whitespaces)
                if forNotes {
                    html += "<h\(h) style=\"margin:12px 0 4px 0\"><b>\(inline(text, forNotes: forNotes))</b></h\(h)>\n"
                } else {
                    html += "<h\(h)>\(inline(text, forNotes: forNotes))</h\(h)>\n"
                }
                i += 1; continue
            }

            // Horizontal rule
            if isHR(trimmed) {
                flushPara(); html += "<hr>\n"; i += 1; continue
            }

            // Table: current line has pipes AND next line is separator
            if trimmed.contains("|") && i + 1 < lines.count && isTableSeparator(lines[i + 1]) {
                flushPara()
                let (tableHTML, consumed) = parseTable(lines: lines, start: i, forNotes: forNotes)
                html += tableHTML
                i += consumed
                continue
            }

            // Blockquote
            if trimmed.hasPrefix(">") {
                flushPara()
                var quote: [String] = []
                while i < lines.count {
                    let t = lines[i].trimmingCharacters(in: .whitespaces)
                    if t.hasPrefix(">") {
                        quote.append(String(t.dropFirst()).trimmingCharacters(in: .whitespaces))
                        i += 1
                    } else if t.isEmpty { break } else { break }
                }
                html += "<blockquote>\(renderFragment(markdown: quote.joined(separator: "\n"), forNotes: forNotes))</blockquote>\n"
                continue
            }

            // Lists (unordered -/*/+ or ordered N.)
            if isListItem(trimmed) {
                flushPara()
                let (listHTML, consumed) = parseList(lines: lines, start: i, forNotes: forNotes)
                html += listHTML
                i += consumed
                continue
            }

            para.append(trimmed)
            i += 1
        }
        flushPara()
        return html
    }

    private func headingLevel(_ s: String) -> Int? {
        var n = 0
        for c in s { if c == "#" { n += 1 } else { break } }
        return (n >= 1 && n <= 6 && s.count > n && s[s.index(s.startIndex, offsetBy: n)] == " ") ? n : nil
    }

    private func isHR(_ s: String) -> Bool {
        let t = s.replacingOccurrences(of: " ", with: "")
        return t.count >= 3 && (t.allSatisfy { $0 == "-" } || t.allSatisfy { $0 == "*" } || t.allSatisfy { $0 == "_" })
    }

    private func isTableSeparator(_ s: String) -> Bool {
        let t = s.trimmingCharacters(in: .whitespaces)
        guard t.contains("-") && (t.contains("|") || t.contains("+")) else { return false }
        return t.allSatisfy { $0 == "|" || $0 == "+" || $0 == "-" || $0 == ":" || $0 == " " || $0 == "\t" }
    }

    private func splitRow(_ line: String) -> [String] {
        var s = line.trimmingCharacters(in: .whitespaces)
        if s.hasPrefix("|") { s.removeFirst() }
        if s.hasSuffix("|") { s.removeLast() }
        return s.components(separatedBy: "|").map { $0.trimmingCharacters(in: .whitespaces) }
    }

    private func parseTable(lines: [String], start: Int, forNotes: Bool) -> (String, Int) {
        var i = start
        let header = splitRow(lines[i])
        let aligns = splitRow(lines[i + 1]).map { cell -> String in
            let left = cell.hasPrefix(":"), right = cell.hasSuffix(":")
            return (left && right) ? "center" : right ? "right" : left ? "left" : ""
        }
        i += 2
        var rows: [[String]] = []
        while i < lines.count {
            let t = lines[i].trimmingCharacters(in: .whitespaces)
            if t.isEmpty || !t.contains("|") { break }
            rows.append(splitRow(lines[i]))
            i += 1
        }

        if forNotes {
            var html = "<table border=\"1\" cellspacing=\"0\" cellpadding=\"6\" style=\"border-collapse:collapse;width:100%;margin:8px 0\"><tr>"
            for (idx, h) in header.enumerated() {
                let al = idx < aligns.count && !aligns[idx].isEmpty ? aligns[idx] : "left"
                html += "<th style=\"border:1px solid #d0d7de;padding:6px 10px;background-color:#f4f6fb;font-weight:bold;text-align:\(al)\"><b>\(inline(h, forNotes: true))</b></th>"
            }
            html += "</tr>"
            for row in rows {
                html += "<tr>"
                for idx in 0..<header.count {
                    let cell = idx < row.count ? row[idx] : ""
                    let al = idx < aligns.count && !aligns[idx].isEmpty ? aligns[idx] : "left"
                    html += "<td style=\"border:1px solid #d0d7de;padding:6px 10px;text-align:\(al)\">\(inline(cell, forNotes: true))</td>"
                }
                html += "</tr>"
            }
            html += "</table><br>\n"
            return (html, i - start)
        }

        var html = "<table><thead><tr>"
        for (idx, h) in header.enumerated() {
            let al = idx < aligns.count ? aligns[idx] : ""
            html += "<th\(al.isEmpty ? "" : " style=\"text-align:\(al)\"")>\(inline(h, forNotes: forNotes))</th>"
        }
        html += "</tr></thead><tbody>"
        for row in rows {
            html += "<tr>"
            for (idx, cell) in row.enumerated() {
                let al = idx < aligns.count ? aligns[idx] : ""
                html += "<td\(al.isEmpty ? "" : " style=\"text-align:\(al)\"")>\(inline(cell, forNotes: forNotes))</td>"
            }
            html += "</tr>"
        }
        html += "</tbody></table>\n"
        return (html, i - start)
    }

    private func isListItem(_ s: String) -> Bool {
        if s.hasPrefix("- ") || s.hasPrefix("* ") || s.hasPrefix("+ ") { return true }
        // ordered: digits + . or )
        var idx = s.startIndex
        var digits = 0
        while idx < s.endIndex && s[idx].isNumber { idx = s.index(after: idx); digits += 1 }
        if digits > 0 && idx < s.endIndex && (s[idx] == "." || s[idx] == ")") {
            let next = s.index(after: idx)
            return next < s.endIndex && s[next] == " "
        }
        return false
    }

    private func parseList(lines: [String], start: Int, forNotes: Bool) -> (String, Int) {
        // Flat list with simple indentation nesting (2+ spaces per level).
        var items: [(indent: Int, ordered: Bool, text: String)] = []
        var i = start
        while i < lines.count {
            let raw = lines[i]
            let t = raw.trimmingCharacters(in: .whitespaces)
            if t.isEmpty || isListItem(t) == false {
                // continuation lines belonging to previous item
                if !items.isEmpty && (raw.hasPrefix(" ") || raw.hasPrefix("\t")) && !t.isEmpty {
                    items[items.count - 1].text += " " + t
                    i += 1; continue
                }
                break
            }
            let indent = raw.prefix(while: { $0 == " " }).count / 2
            if raw.trimmingCharacters(in: .whitespaces).range(of: #"^\d+[.)]"#, options: .regularExpression) != nil {
                let text = t.replacingOccurrences(of: #"^\d+[.)]\s*"#, with: "", options: .regularExpression)
                items.append((indent, true, text))
            } else {
                let text = String(t.dropFirst(2))
                items.append((indent, false, text))
            }
            i += 1
        }
        return (renderListItems(items, forNotes: forNotes), i - start)
    }

    private func renderListItems(_ items: [(indent: Int, ordered: Bool, text: String)], forNotes: Bool) -> String {
        // Group into nested lists by indent.
        var html = ""
        var stack: [Bool] = [] // ordered flag per open level
        var counters = [Int: Int]()
        var lastIndent = -1

        for item in items {
            if forNotes {
                // Notes flattens <ul>/<ol> — emit indented bullet/number divs
                // instead, no list wrapper tags at all.
                let pad = String(repeating: "&nbsp;&nbsp;&nbsp;&nbsp;", count: item.indent)
                if item.ordered {
                    counters[item.indent, default: 0] += 1
                    html += "<div>\(pad)\(counters[item.indent]!). \(inline(item.text, forNotes: true))</div>\n"
                } else {
                    html += "<div>\(pad)• \(inline(item.text, forNotes: true))</div>\n"
                }
                lastIndent = item.indent
                continue
            }
            if item.indent > lastIndent {
                // open new list(s)
                while stack.count <= item.indent {
                    stack.append(item.ordered)
                    html += item.ordered ? "<ol>" : "<ul>"
                }
            } else if item.indent < lastIndent {
                while stack.count > item.indent + 1 {
                    html += stack.removeLast() ? "</ol>" : "</ul>"
                }
            } else if stack.last != item.ordered, !stack.isEmpty {
                html += stack.removeLast() ? "</ol>" : "</ul>"
                stack.append(item.ordered)
                html += item.ordered ? "<ol>" : "<ul>"
            }
            lastIndent = item.indent
            html += "<li>\(inline(item.text, forNotes: false))</li>\n"
        }
        while !stack.isEmpty {
            html += stack.removeLast() ? "</ol>" : "</ul>"
        }
        return html + "\n"
    }

    // MARK: - Inline parsing

    /// Inline: code spans, bold, italic, strike, links, images, escapes.
    /// Operates on already-HTML-escaped? No — escapes text nodes, keeps tags intact.
    private func inline(_ text: String, forNotes: Bool) -> String {
        // Tokenize: extract code spans first (protected), then links/images,
        // then emphasis on remaining text.
        var out = ""
        var rest = Substring(text)

        while !rest.isEmpty {
            // Inline code `...`
            if let range = rest.range(of: "`") {
                let before = String(rest[..<range.lowerBound])
                out += inlineEmphasis(escapeHtml(before))
                let afterTick = rest[range.upperBound...]
                if let endTick = afterTick.range(of: "`") {
                    let code = String(afterTick[..<endTick.lowerBound])
                    out += "<code>\(escapeHtml(code))</code>"
                    rest = afterTick[endTick.upperBound...]
                } else {
                    out += "`"
                    rest = afterTick
                }
                continue
            }
            out += inlineEmphasis(escapeHtml(String(rest)))
            break
        }
        // Links/images on the assembled string (they contain no backticks typically)
        out = renderLinks(out)
        return out
    }

    private func inlineEmphasis(_ escaped: String) -> String {
        var s = escaped
        // Bold+italic ***x*** first, then **x**, then *x*, then ~~x~~
        s = replacePairs(s, marker: "***", open: "<b><i>", close: "</i></b>", requireTight: true)
        s = replacePairs(s, marker: "**", open: "<b>", close: "</b>", requireTight: true)
        s = replacePairs(s, marker: "__", open: "<b>", close: "</b>", requireTight: true)
        s = replacePairs(s, marker: "~~", open: "<del>", close: "</del>", requireTight: true)
        // single * or _ italic — skip spaces around * and underscores inside snake_case words
        s = replacePairs(s, marker: "*", open: "<i>", close: "</i>", requireTight: true)
        s = replacePairs(s, marker: "_", open: "<i>", close: "</i>", requireTight: true, skipWordInternal: true)
        return s
    }

    /// Replace `marker content marker` pairs non-greedily.
    private func replacePairs(
        _ s: String,
        marker: String,
        open: String,
        close: String,
        requireTight: Bool = false,
        skipWordInternal: Bool = false
    ) -> String {
        var result = ""
        var rest = Substring(s)
        while let start = rest.range(of: marker) {
            let before = rest[..<start.lowerBound]
            let afterStart = rest[start.upperBound...]
            if skipWordInternal,
               let prev = before.last, prev.isLetter || prev.isNumber,
               let next = afterStart.first, next.isLetter || next.isNumber {
                result += before + marker
                rest = afterStart
                continue
            }
            if requireTight, let firstChar = afterStart.first, firstChar.isWhitespace {
                result += before + marker
                rest = afterStart
                continue
            }
            if let end = afterStart.range(of: marker) {
                let content = afterStart[..<end.lowerBound]
                let validClose = !requireTight || !(content.last?.isWhitespace ?? true)
                if !content.isEmpty && validClose {
                    result += before + open + content + close
                    rest = afterStart[end.upperBound...]
                    continue
                }
            }
            result += before + marker
            rest = afterStart
        }
        result += rest
        return result
    }

    /// Convert escaped [text](url) and ![alt](url) into anchors.
    private func renderLinks(_ html: String) -> String {
        var result = ""
        var rest = Substring(html)
        while let openBracket = rest.range(of: "[") {
            result += rest[..<openBracket.lowerBound]
            let afterOpen = rest[openBracket.upperBound...]
            guard let closeBracket = afterOpen.range(of: "]("),
                  let closeParen = afterOpen[closeBracket.upperBound...].range(of: ")") else {
                result += "["
                rest = afterOpen
                continue
            }
            let text = String(afterOpen[..<closeBracket.lowerBound])
            let url = String(afterOpen[closeBracket.upperBound..<closeParen.lowerBound])
            result += "<a href=\"\(escapeAttr(url))\">\(text)</a>"
            rest = afterOpen[closeParen.upperBound...]
        }
        result += rest
        return result
    }

    // MARK: - Escaping

    private func escapeHtml(_ s: String) -> String {
        s.replacingOccurrences(of: "&", with: "&amp;")
         .replacingOccurrences(of: "<", with: "&lt;")
         .replacingOccurrences(of: ">", with: "&gt;")
    }

    private func escapeAttr(_ s: String) -> String {
        escapeHtml(s).replacingOccurrences(of: "\"", with: "&quot;")
    }
}
