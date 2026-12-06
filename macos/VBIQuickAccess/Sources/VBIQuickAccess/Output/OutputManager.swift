import Foundation

struct SaveResult {
    var fileURL: URL?
    var htmlURL: URL?
    var noteID: String?
    var fileError: String?
    var noteError: String?

    var allRequiredSucceeded: Bool { fileError == nil && noteError == nil }
    var errorSummary: String {
        [fileError.map { "file: \($0)" }, noteError.map { "notes: \($0)" }]
            .compactMap { $0 }.joined(separator: "; ")
    }
}

final class OutputManager: @unchecked Sendable {
    private let markdownWriter = MarkdownWriter()
    private let notesWriter = NotesWriter()
    private let renderer = MarkdownRenderer()

    func save(prompt: String, response: QuickAccessResponse, mode: String) async -> SaveResult {
        var result = SaveResult()

        // 1) Canonical .md (raw source) + rendered .html preview.
        do {
            let paths = try markdownWriter.save(
                prompt: prompt, response: response, mode: mode,
                html: renderer.renderDocument(markdown: response.answer, title: response.title))
            result.fileURL = paths.md
            result.htmlURL = paths.html
        } catch {
            result.fileError = error.localizedDescription
        }

        // 2) Apple Notes — rendered HTML fragment, not raw Markdown.
        do {
            let title = "[VBI] \(response.title) — \(Self.dateStamp())"
            let sources = (response.citations ?? []).compactMap { $0.filename }.joined(separator: ", ")
            let meta = "Mode: \(mode) · Model: \(response.model ?? "unknown") · \(response.elapsedMs) ms · \(response.requestId)"
                + (sources.isEmpty ? "" : " · Sources: \(sources)")
            result.noteID = try await notesWriter.createNote(
                title: title, markdown: response.answer, prompt: prompt, meta: meta)
        } catch {
            result.noteError = error.localizedDescription
        }

        return result
    }

    static func dateStamp() -> String {
        let f = DateFormatter()
        f.dateFormat = "dd MMM yyyy"
        return f.string(from: Date())
    }
}

final class MarkdownWriter: @unchecked Sendable {
    private var rootDirectory: URL {
        let docs = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask).first
            ?? URL(fileURLWithPath: NSHomeDirectory()).appending(path: "Documents")
        return docs.appending(path: "VBI/QuickAccess")
    }

    func save(prompt: String, response: QuickAccessResponse, mode: String, html: String) throws -> (md: URL, html: URL) {
        let now = Date()
        let monthDir = rootDirectory.appending(path: monthPath(now), directoryHint: .isDirectory)
        try FileManager.default.createDirectory(at: monthDir, withIntermediateDirectories: true)

        let ts = timestamp(now)
        let base = "\(ts)_\(sanitise(response.title))"
        var mdDest = monthDir.appending(path: "\(base).md")
        var htmlDest = monthDir.appending(path: "\(base).html")
        var suffix = 2
        while FileManager.default.fileExists(atPath: mdDest.path) || FileManager.default.fileExists(atPath: htmlDest.path) {
            mdDest = monthDir.appending(path: "\(base)-\(suffix).md")
            htmlDest = monthDir.appending(path: "\(base)-\(suffix).html")
            suffix += 1
        }

        let doc = """
        # \(response.title)

        **Application:** VBI Quick Access
        **Date:** \(ISO8601DateFormatter().string(from: now))
        **Mode:** \(mode.capitalized)
        **Model:** \(response.model ?? "unknown")
        **Request ID:** \(response.requestId)
        **Generation Time:** \(response.elapsedMs) ms

        ---

        ## ORIGINAL PROMPT

        \(prompt)

        ---

        ## VBI RESPONSE

        \(response.answer)

        """
        try Data(doc.utf8).write(to: mdDest, options: .atomic)
        try Data(html.utf8).write(to: htmlDest, options: .atomic)
        return (mdDest, htmlDest)
    }

    private func monthPath(_ d: Date) -> String {
        let f = DateFormatter(); f.dateFormat = "yyyy/MM"; return f.string(from: d)
    }
    private func timestamp(_ d: Date) -> String {
        let f = DateFormatter(); f.dateFormat = "yyyy-MM-dd_HHmmss"; return f.string(from: d)
    }
    private func sanitise(_ value: String) -> String {
        let allowed = CharacterSet.alphanumerics.union(CharacterSet(charactersIn: "-_"))
        let scalars = value.lowercased().replacingOccurrences(of: " ", with: "-").unicodeScalars.filter { allowed.contains($0) }
        return String(String.UnicodeScalarView(scalars)).prefix(50).description
    }
}

final class NotesWriter: @unchecked Sendable {
    /// AppleScript embedded — avoids bundle-resource complexity for a SwiftPM executable.
    private static let script = """
    on run argv
        set folderName to item 1 of argv
        set noteTitle to item 2 of argv
        set noteHTML to item 3 of argv
        tell application "Notes"
            set targetAccount to first account
            try
                set targetFolder to first folder of targetAccount whose name is folderName
            on error
                set targetFolder to make new folder at targetAccount with properties {name:folderName}
            end try
            set createdNote to make new note at targetFolder with properties {name:noteTitle, body:noteHTML}
            return id of createdNote
        end tell
    end run
    """

    private var scriptURL: URL {
        let url = FileManager.default.temporaryDirectory.appending(path: "vbi_create_note.applescript")
        if !FileManager.default.fileExists(atPath: url.path) {
            try? Data(Self.script.utf8).write(to: url)
        }
        return url
    }

    private let renderer = MarkdownRenderer()

    /// Creates a formatted note: title header + meta line + prompt + rendered answer.
    /// Markdown is converted to HTML inside this type — callers pass raw Markdown.
    func createNote(title: String, markdown: String, prompt: String, meta: String) async throws -> String {
        let body = """
        <h2>\(Self.escape(title))</h2>
        <p><i>\(Self.escape(meta))</i></p>
        <hr>
        <p><b>Prompt:</b><br>\(Self.escape(prompt).replacingOccurrences(of: "\n", with: "<br>"))</p>
        <hr>
        \(renderer.renderNotesHTML(markdown: markdown))
        """
        return try await withCheckedThrowingContinuation { cont in
            DispatchQueue.global(qos: .userInitiated).async {
                do { cont.resume(returning: try self.runOSAScript(title: title, html: body)) }
                catch { cont.resume(throwing: error) }
            }
        }
    }

    private static func escape(_ s: String) -> String {
        s.replacingOccurrences(of: "&", with: "&amp;")
         .replacingOccurrences(of: "<", with: "&lt;")
         .replacingOccurrences(of: ">", with: "&gt;")
         .replacingOccurrences(of: "\"", with: "&quot;")
    }

    private func runOSAScript(title: String, html: String) throws -> String {
        let process = Process()
        process.executableURL = URL(fileURLWithPath: "/usr/bin/osascript")
        process.arguments = [scriptURL.path, "VBI", title, html]
        let out = Pipe(); let err = Pipe()
        process.standardOutput = out; process.standardError = err
        try process.run()
        process.waitUntilExit()
        let errData = err.fileHandleForReading.readDataToEndOfFile()
        guard process.terminationStatus == 0 else {
            let msg = String(data: errData, encoding: .utf8) ?? "osascript failed (\(process.terminationStatus))"
            throw NSError(domain: "VBI.NotesWriter", code: Int(process.terminationStatus),
                          userInfo: [NSLocalizedDescriptionKey: msg])
        }
        return String(data: out.fileHandleForReading.readDataToEndOfFile(), encoding: .utf8)?
            .trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
    }
}
