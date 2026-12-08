import AppKit
import Carbon
import Combine

@MainActor
final class QuickAccessCoordinator: NSObject, ObservableObject, NSMenuDelegate {
    @Published private(set) var isProcessing = false
    @Published var mode: String = "chat" {
        didSet { rebuildModeMenuItems() }
    }

    private let stateManager = QuickAccessStateManager()
    private let input = HiddenInputController()
    private let indicator: StatusIndicatorController
    private let hotkey = CarbonHotkey()
    private let apiClient: VBIAPIClient
    private let outputManager = OutputManager()
    private var statusMenu: NSMenu?
    private var modeMenu: NSMenu?
    private var settingsWindow: NSWindow?
    private var recordingMonitor: Any?
    private var resignObserver: NSObjectProtocol?

    override init() {
        self.indicator = StatusIndicatorController()
        self.apiClient = VBIAPIClient(baseURL: VBIAPIClient.configuredBaseURL)
        super.init()
        input.onSubmit = { [weak self] prompt in
            Task { @MainActor in await self?.submit(prompt: prompt) }
        }
        input.onCancel = { [weak self] in
            guard let self else { return }
            if case .input = self.stateManager.state { self.stateManager.reset() }
        }
    }

    func start() {
        indicator.install(stateManager: stateManager)
        buildMenuBarItem()
        hotkey.register { [weak self] in
            Task { @MainActor in self?.toggleInput() }
        }
        resignObserver = NotificationCenter.default.addObserver(
            forName: NSApplication.didResignActiveNotification,
            object: nil, queue: .main
        ) { [weak self] _ in
            Task { @MainActor in self?.input.appDidResignActive() }
        }
        stateManager.setState(.idle)
    }

    func shutdown() {
        hotkey.unregister()
        if let mon = recordingMonitor { NSEvent.removeMonitor(mon); recordingMonitor = nil }
        if let obs = resignObserver { NotificationCenter.default.removeObserver(obs) }
        input.disarm()
    }

    // MARK: - Invisible input session

    /// Global shortcut: arm/disarm the hidden input session.
    func toggleInput() {
        if isProcessing {
            // Never start a second inference; show status menu instead.
            indicator.statusItem?.button?.performClick(nil)
            return
        }
        if input.isArmed {
            input.disarm(notify: true)
            if case .input = stateManager.state { stateManager.reset() }
        } else {
            input.activate()
            stateManager.setState(.input)
        }
    }

    /// Launch the VBI backend if it isn't already running, then wait for it.
    /// The .app auto-starts uvicorn on 127.0.0.1:8001 when opened.
    private func ensureBackend() async {
        if await apiClient.ping() { return }
        let appURL = URL(fileURLWithPath: "/Applications/V Business Intelligence.app")
        if FileManager.default.fileExists(atPath: appURL.path) {
            NSWorkspace.shared.openApplication(at: appURL, configuration: NSWorkspace.OpenConfiguration()) { _, _ in }
        }
        for _ in 0..<30 {
            try? await Task.sleep(nanoseconds: 2_000_000_000)
            if await apiClient.ping() { return }
        }
    }

    func submit(prompt: String) async {
        let clean = prompt.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !clean.isEmpty, !isProcessing else { return }
        isProcessing = true

        stateManager.setRequest(UUID().uuidString, prompt: clean)
        stateManager.setState(.submitting)

        await ensureBackend()

        do {
            stateManager.setState(.thinking)
            let response = try await apiClient.submit(prompt: clean, mode: mode)
            stateManager.setRequestID(response.requestId)
            stateManager.setResponsePreview(response.answer)

            stateManager.setState(.saving)
            let save = await outputManager.save(prompt: clean, response: response, mode: mode)

            // File save is the canonical output — required. Notes is best-effort:
            // a missing Automation permission must never turn a good answer orange.
            if save.fileError == nil {
                if let noteErr = save.noteError {
                    FileHandle.standardError.write("qa: notes save failed (non-fatal): \(noteErr)\n".data(using: .utf8)!)
                }
                stateManager.setState(.completed)
            } else {
                stateManager.setState(.error("Save failed — \(save.fileError!)"))
            }
        } catch {
            stateManager.setState(.error(error.localizedDescription))
        }

        isProcessing = false

        // Return to Ready shortly after a success so the dot doesn't sit on Completed.
        if case .completed = stateManager.state {
            try? await Task.sleep(nanoseconds: 4_000_000_000)
            if case .completed = stateManager.state { stateManager.reset() }
        }
    }

    // MARK: - Menu bar

    private func buildMenuBarItem() {
        guard let item = indicator.statusItem else { return }
        let menu = NSMenu()
        menu.delegate = self
        statusMenu = menu

        let header = NSMenuItem(title: "● VBI Quick Access", action: nil, keyEquivalent: "")
        header.isEnabled = false
        menu.addItem(header)

        let status = NSMenuItem(title: "Status: Ready", action: nil, keyEquivalent: "")
        status.identifier = NSUserInterfaceItemIdentifier("qaStatus")
        menu.addItem(status)

        menu.addItem(.separator())

        let open = NSMenuItem(title: "Arm Input (\(hotkey.shortcutDescription()))", action: #selector(armAction(_:)), keyEquivalent: "")
        open.target = self
        menu.addItem(open)

        let modeItem = NSMenuItem(title: "Mode", action: nil, keyEquivalent: "")
        let sub = NSMenu()
        for m in ["chat", "coach", "council", "agent"] {
            let mi = NSMenuItem(title: m.capitalized, action: #selector(pickMode(_:)), keyEquivalent: "")
            mi.target = self
            mi.representedObject = m
            mi.state = m == mode ? .on : .off
            sub.addItem(mi)
        }
        modeItem.submenu = sub
        menu.addItem(modeItem)
        modeMenu = sub

        let last = NSMenuItem(title: "Last Response…", action: #selector(showLastResponse(_:)), keyEquivalent: "")
        last.target = self
        menu.addItem(last)

        let testItem = NSMenuItem(title: "Debug: Test Request", action: #selector(debugTest(_:)), keyEquivalent: "")
        testItem.target = self
        menu.addItem(testItem)

        let outDir = NSMenuItem(title: "Open VBI Output Folder", action: #selector(openOutputFolder(_:)), keyEquivalent: "")
        outDir.target = self
        menu.addItem(outDir)

        menu.addItem(.separator())

        let shortcut = NSMenuItem(title: "Change Shortcut…", action: #selector(openShortcutSettings(_:)), keyEquivalent: ",")
        shortcut.target = self
        menu.addItem(shortcut)

        let login = NSMenuItem(title: "Launch at Login", action: #selector(toggleLogin(_:)), keyEquivalent: "")
        login.target = self
        login.identifier = NSUserInterfaceItemIdentifier("qaLogin")
        login.state = LaunchAtLogin.isEnabled ? .on : .off
        menu.addItem(login)

        menu.addItem(.separator())

        let quit = NSMenuItem(title: "Quit VBI Quick Access", action: #selector(quitApp(_:)), keyEquivalent: "q")
        quit.target = self
        menu.addItem(quit)

        // Stealth mode: normal click shows a battery decoy menu with live
        // charge state; Control+Click opens the real VBI menu.
        item.menu = nil
        item.button?.target = self
        item.button?.action = #selector(statusBarButtonClicked(_:))
        item.button?.sendAction(on: [.leftMouseDown, .rightMouseDown])
    }

    @objc private func statusBarButtonClicked(_ sender: NSStatusBarButton) {
        guard let item = indicator.statusItem else { return }
        let isControl = NSEvent.modifierFlags.contains(.control)
            || (NSApp.currentEvent?.modifierFlags.contains(.control) ?? false)
        if isControl, let menu = statusMenu {
            refreshMenuStatus()
            item.menu = menu
            item.button?.performClick(nil)
            item.menu = nil
        } else {
            item.menu = buildDecoyMenu()
            item.button?.performClick(nil)
            item.menu = nil
        }
    }

    /// Disguised battery menu shown on a normal click: real percentage,
    /// charging state, and power source so it blends with macOS battery UI.
    private func buildDecoyMenu() -> NSMenu {
        let b = BatteryMonitor.snapshot()
        let menu = NSMenu()

        // "Charge your Mac" only makes sense on battery; on AC/charging the
        // header stays neutral like the real macOS battery menu.
        let title = NSMenuItem(
            title: (b.present && !b.onACPower) ? "Charge your Mac" : "Battery",
            action: nil, keyEquivalent: "")
        title.isEnabled = false
        menu.addItem(title)

        if b.present, let pct = b.percent {
            let batt = NSMenuItem(title: "Battery: \(pct)%", action: nil, keyEquivalent: "")
            batt.isEnabled = false
            menu.addItem(batt)
        }

        let status = NSMenuItem(title: BatteryMonitor.statusLine(for: b), action: nil, keyEquivalent: "")
        status.isEnabled = false
        menu.addItem(status)

        let source = NSMenuItem(
            title: "Power Source: \(b.onACPower ? "AC Power" : "Battery Power")",
            action: nil, keyEquivalent: "")
        source.isEnabled = false
        menu.addItem(source)
        return menu
    }

    private func refreshMenuStatus() {
        guard let menu = statusMenu else { return }
        for mi in menu.items where mi.identifier?.rawValue == "qaStatus" {
            mi.title = "Status: \(StatusIndicatorController.label(for: stateManager.state)) — \(hotkey.shortcutDescription())"
        }
        for mi in menu.items where mi.identifier?.rawValue == "qaLogin" {
            mi.state = LaunchAtLogin.isEnabled ? .on : .off
        }
        rebuildModeMenuItems()
    }

    private func rebuildModeMenuItems() {
        guard let sub = modeMenu else { return }
        for mi in sub.items {
            mi.state = (mi.representedObject as? String) == mode ? .on : .off
        }
    }

    nonisolated func menuWillOpen(_ menu: NSMenu) {
        Task { @MainActor in self.refreshMenuStatus() }
    }

    @objc private func armAction(_ sender: Any) { toggleInput() }

    @objc private func debugTest(_ sender: Any) {
        Task { @MainActor in await debugSubmitForTest() }
    }

    /// Runs scripts/repair.sh — the same auto-fix pipeline used in the field:
    /// starts Ollama/backend if down, aliases missing models, warms the model,
    /// then smoke-tests inference. Idempotent; ~3s when healthy.
    private func runRepairScript() async -> String {
        let path = UserDefaults.standard.string(forKey: "vbi.repairScript")
            ?? NSHomeDirectory() + "/Desktop/NECCC/V-Business-Intelligence/scripts/repair.sh"
        guard FileManager.default.isExecutableFile(atPath: path) else {
            return "repair script missing or not executable: \(path)"
        }
        return await withCheckedContinuation { cont in
            DispatchQueue.global(qos: .userInitiated).async {
                let p = Process()
                p.executableURL = URL(fileURLWithPath: "/bin/bash")
                p.arguments = [path]
                let pipe = Pipe()
                p.standardOutput = pipe
                p.standardError = pipe
                do { try p.run() } catch {
                    cont.resume(returning: "repair failed to launch: \(error.localizedDescription)")
                    return
                }
                let data = pipe.fileHandleForReading.readDataToEndOfFile()
                p.waitUntilExit()
                cont.resume(returning: String(data: data, encoding: .utf8) ?? "")
            }
        }
    }

    /// Full pipeline test without keyboard: auto-repair -> inference -> markdown -> notes.
    func debugSubmitForTest() async {
        stateManager.setState(.thinking)
        let report = await runRepairScript()
        FileHandle.standardError.write(("qa repair report:\n" + report + "\n").data(using: .utf8)!)
        if !report.contains("failed=0") {
            let alert = NSAlert()
            alert.messageText = "Auto-repair found problems"
            alert.informativeText = String(report.suffix(900))
            alert.addButton(withTitle: "OK")
            alert.runModal()
        }
        await submit(prompt: "Explain the concept of unit economics in simple terms.")
        FileHandle.standardError.write("qa: selftest done state=\(stateManager.state)\n".data(using: .utf8)!)
    }

    @objc private func pickMode(_ sender: NSMenuItem) {
        if let m = sender.representedObject as? String { mode = m }
    }

    @objc private func showLastResponse(_ sender: Any) {
        refreshMenuStatus()
        let alert = NSAlert()
        alert.messageText = stateManager.lastResponsePreview ?? "No response yet"
        alert.informativeText = "Prompt: \(stateManager.lastPrompt ?? "-")\nID: \(stateManager.lastRequestID ?? "-")"
        alert.addButton(withTitle: "OK")
        alert.runModal()
    }

    @objc private func openOutputFolder(_ sender: Any) {
        let docs = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask).first
            ?? URL(fileURLWithPath: NSHomeDirectory()).appending(path: "Documents")
        let dir = docs.appending(path: "VBI/QuickAccess")
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        NSWorkspace.shared.open(dir)
    }

    // MARK: - Shortcut recording

    @objc private func openShortcutSettings(_ sender: Any) {
        if settingsWindow == nil {
            let w = NSWindow(
                contentRect: NSRect(x: 0, y: 0, width: 380, height: 140),
                styleMask: [.titled, .closable],
                backing: .buffered, defer: false)
            w.title = "VBI Quick Access — Shortcut"
            w.isReleasedWhenClosed = false
            w.center()
            settingsWindow = w
        }
        guard let w = settingsWindow else { return }

        let content = NSView(frame: NSRect(x: 0, y: 0, width: 380, height: 140))
        let label = NSTextField(labelWithString: "Current shortcut: \(hotkey.shortcutDescription())")
        label.frame = NSRect(x: 20, y: 90, width: 340, height: 20)
        content.addSubview(label)

        let recBtn = NSButton(title: "Record New Shortcut", target: self, action: #selector(startRecording(_:)))
        recBtn.bezelStyle = .rounded
        recBtn.frame = NSRect(x: 20, y: 50, width: 180, height: 28)
        content.addSubview(recBtn)

        let hint = NSTextField(wrappingLabelWithString: "Click Record, then press the desired key combination. Esc cancels.")
        hint.font = .systemFont(ofSize: 11)
        hint.textColor = .secondaryLabelColor
        hint.frame = NSRect(x: 20, y: 12, width: 340, height: 34)
        content.addSubview(hint)

        w.contentView = content
        NSApp.activate(ignoringOtherApps: true)
        w.makeKeyAndOrderFront(nil)
    }

    @objc private func startRecording(_ sender: Any) {
        guard recordingMonitor == nil else { return }
        recordingMonitor = NSEvent.addLocalMonitorForEvents(matching: .keyDown) { [weak self] event in
            guard let self else { return event }
            if event.keyCode == 53 { self.stopRecording(); return nil }
            let mods = CarbonHotkey.carbonModifiers(from: event.modifierFlags)
            guard mods & UInt32(cmdKey | optionKey | controlKey) != 0 else { return event }
            self.hotkey.keyCode = UInt32(event.keyCode)
            self.hotkey.modifiers = mods
            self.hotkey.register { [weak self] in
                Task { @MainActor in self?.toggleInput() }
            }
            self.stopRecording()
            self.refreshMenuStatus()
            return nil
        }
    }

    private func stopRecording() {
        if let mon = recordingMonitor { NSEvent.removeMonitor(mon); recordingMonitor = nil }
    }

    // MARK: - Login item / quit

    @objc private func toggleLogin(_ sender: NSMenuItem) {
        LaunchAtLogin.toggle()
        sender.state = LaunchAtLogin.isEnabled ? .on : .off
    }

    @objc private func quitApp(_ sender: Any) {
        NSApp.terminate(nil)
    }
}

enum LaunchAtLogin {
    private static var plistURL: URL {
        FileManager.default.homeDirectoryForCurrentUser
            .appending(path: "Library/LaunchAgents/com.vbi.quickaccess.plist")
    }

    static var isEnabled: Bool {
        FileManager.default.fileExists(atPath: plistURL.path)
    }

    static func toggle() {
        if isEnabled { disable() } else { enable() }
    }

    static func executablePath() -> String {
        if let exe = Bundle.main.executableURL { return exe.path }
        return CommandLine.arguments[0]
    }

    static func enable() {
        let plist: [String: Any] = [
            "Label": "com.vbi.quickaccess",
            "ProgramArguments": [executablePath()],
            "RunAtLoad": true,
            "KeepAlive": false,
        ]
        try? FileManager.default.createDirectory(
            at: plistURL.deletingLastPathComponent(), withIntermediateDirectories: true)
        if let data = try? PropertyListSerialization.data(fromPropertyList: plist, format: .xml, options: 0) {
            try? data.write(to: plistURL)
        }
        let uid = getuid()
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/bin/launchctl")
        p.arguments = ["bootstrap", "gui/\(uid)", plistURL.path]
        try? p.run()
    }

    static func disable() {
        let uid = getuid()
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/bin/launchctl")
        p.arguments = ["bootout", "gui/\(uid)/com.vbi.quickaccess"]
        try? p.run()
        try? FileManager.default.removeItem(at: plistURL)
    }
}
