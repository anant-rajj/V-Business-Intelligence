import AppKit

@main
enum VBIQuickAccessApp {
    static func main() {
        let app = NSApplication.shared
        app.setActivationPolicy(.accessory)

        // Single-instance guard via flock on a lock file.
        let lockPath = NSHomeDirectory() + "/.vbi-quickaccess.lock"
        let lockFD = open(lockPath, O_CREAT | O_RDWR, 0o644)
        if lockFD >= 0 {
            if flock(lockFD, LOCK_EX | LOCK_NB) != 0 {
                // Another instance is running.
                exit(0)
            }
        }

        let coordinator = QuickAccessCoordinator()
        let delegate = AppDelegate(coordinator: coordinator)
        app.delegate = delegate
        app.run()
    }
}

final class AppDelegate: NSObject, NSApplicationDelegate {
    private let coordinator: QuickAccessCoordinator

    init(coordinator: QuickAccessCoordinator) {
        self.coordinator = coordinator
        super.init()
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        coordinator.start()
        if ProcessInfo.processInfo.arguments.contains("--selftest") {
            Task { @MainActor in
                try? await Task.sleep(nanoseconds: 1_000_000_000)
                await coordinator.debugSubmitForTest()
            }
        }
    }

    func applicationWillTerminate(_ notification: Notification) {
        coordinator.shutdown()
    }
}
