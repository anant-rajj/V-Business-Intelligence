import AppKit

/// Borderless, fully transparent panel that can become key window.
/// Invisible by design: no chrome, no shadow, alpha 0, ignores mouse.
final class HiddenInputPanel: NSPanel {
    override var canBecomeKey: Bool { true }
    override var canBecomeMain: Bool { false }

    init() {
        super.init(
            contentRect: NSRect(x: 0, y: 0, width: 10, height: 10),
            styleMask: [.borderless],
            backing: .buffered,
            defer: false
        )
        isOpaque = false
        backgroundColor = .clear
        hasShadow = false
        alphaValue = 0.0
        ignoresMouseEvents = true
        hidesOnDeactivate = false
        isReleasedWhenClosed = false
        level = .normal
        collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary]
        isMovable = false
        // Parked off the visible frame origin; invisible regardless.
        setFrameOrigin(NSPoint(x: -10000, y: -10000))
    }
}

/// Hidden text responder: Return submits, Shift+Return newline, Escape cancels.
/// Only receives input while the armed session's panel is key.
final class HiddenPromptTextView: NSTextView {
    var onSubmit: (() -> Void)?
    var onEscape: (() -> Void)?

    override var acceptsFirstResponder: Bool { true }

    override func performKeyEquivalent(with event: NSEvent) -> Bool {
        let flags = event.modifierFlags.intersection(.deviceIndependentFlagsMask)
        if flags == .command, let chars = event.charactersIgnoringModifiers?.lowercased() {
            switch chars {
            case "v":
                pasteAsPlainText(nil)
                return true
            case "c":
                copy(nil)
                return true
            case "x":
                cut(nil)
                return true
            case "a":
                selectAll(nil)
                return true
            case "z":
                undoManager?.undo()
                return true
            default:
                break
            }
        } else if flags == [.command, .shift], event.charactersIgnoringModifiers?.lowercased() == "z" {
            undoManager?.redo()
            return true
        }
        return super.performKeyEquivalent(with: event)
    }

    override func keyDown(with event: NSEvent) {
        FileHandle.standardError.write("qa-input: keyDown keyCode=\(event.keyCode)\n".data(using: .utf8)!)
        switch event.keyCode {
        case 36: // Return
            if event.modifierFlags.contains(.shift) {
                insertNewlineIgnoringFieldEditor(nil)
            } else {
                onSubmit?()
            }
        case 53: // Escape
            onEscape?()
        default:
            super.keyDown(with: event)
        }
    }
}

/// Owns the invisible input session lifecycle.
@MainActor
final class HiddenInputController {
    private var panel: HiddenInputPanel?
    private(set) var textView: HiddenPromptTextView?
    private var previousApp: NSRunningApplication?

    var onSubmit: ((String) -> Void)?
    var onCancel: (() -> Void)?

    var isArmed: Bool { panel?.isVisible ?? false }

    func arm() {
        guard panel == nil else { return }
        let tv = HiddenPromptTextView(frame: NSRect(x: 0, y: 0, width: 10, height: 10))
        tv.isRichText = false
        tv.allowsUndo = true
        tv.font = .systemFont(ofSize: 13)
        if #available(macOS 12.0, *) {
            tv.isAutomaticSpellingCorrectionEnabled = false
            tv.isAutomaticTextReplacementEnabled = false
            tv.isAutomaticQuoteSubstitutionEnabled = false
            tv.isAutomaticDashSubstitutionEnabled = false
        }
        tv.string = ""
        tv.onSubmit = { [weak self] in self?.submit() }
        tv.onEscape = { [weak self] in self?.disarm(notify: true) }

        let p = HiddenInputPanel()
        p.contentView = tv
        p.initialFirstResponder = tv
        self.panel = p
        self.textView = tv
    }

    /// Activate the hidden session. Records the frontmost app for focus restore.
    func activate() {
        arm()
        guard let panel, let tv = textView else { return }
        previousApp = NSWorkspace.shared.frontmostApplication
        NSApp.activate(ignoringOtherApps: true)
        panel.orderFrontRegardless()
        panel.makeKey()
        panel.makeFirstResponder(tv)
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.3) {
            FileHandle.standardError.write("qa-input: active=\(NSApp.isActive) key=\(panel.isKeyWindow) firstResp=\(String(describing: type(of: panel.firstResponder)))\n".data(using: .utf8)!)
        }
    }

    func submit() {
        let prompt = (textView?.string ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        FileHandle.standardError.write("qa-input: submit len=\(prompt.count)\n".data(using: .utf8)!)
        guard !prompt.isEmpty else { disarm(notify: false); return }
        let cb = onSubmit
        textView?.string = ""
        disarm(notify: false)
        cb?(prompt)
    }

    /// Cancel the session (Escape, hotkey toggle, or app deactivation).
    /// Restores keyboard focus to the previously frontmost app unless the user
    /// already switched away themselves (restoreFocus=false).
    func disarm(notify: Bool = false, restoreFocus: Bool = true) {
        panel?.orderOut(nil)
        textView?.string = ""
        if restoreFocus { self.restoreFocus() }
        previousApp = nil
        if notify { onCancel?() }
    }

    /// Called when our app resigns active — if still armed, user switched away: cancel.
    /// Do NOT restore focus; the user already chose another app.
    func appDidResignActive() {
        if isArmed { disarm(notify: true, restoreFocus: false) }
    }

    func restoreFocus() {
        guard let app = previousApp, app.processIdentifier != ProcessInfo.processInfo.processIdentifier else { return }
        app.activate(options: [.activateAllWindows])
        previousApp = nil
    }
}
