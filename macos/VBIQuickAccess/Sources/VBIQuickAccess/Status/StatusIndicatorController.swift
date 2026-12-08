import AppKit
import Combine
import QuartzCore

@MainActor
final class StatusIndicatorController {
    private(set) var statusItem: NSStatusItem?
    private var pulseAnimation: CABasicAnimation?
    private var batteryTimer: Timer?
    private weak var stateManager: QuickAccessStateManager?
    private var cancellables = Set<AnyCancellable>()

    func install(stateManager: QuickAccessStateManager) {
        self.stateManager = stateManager
        statusItem = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
        update(for: .idle)

        batteryTimer = Timer.scheduledTimer(withTimeInterval: 30, repeats: true) { [weak self] _ in
            Task { @MainActor in self?.refreshBatteryTooltip() }
        }

        stateManager.$state
            .receive(on: RunLoop.main)
            .sink { [weak self] state in self?.update(for: state) }
            .store(in: &cancellables)
    }

    private func update(for state: QuickAccessState) {
        guard let button = statusItem?.button else { return }
        let color: NSColor
        switch state {
        case .idle: color = NSColor(calibratedRed: 0.09, green: 0.16, blue: 0.33, alpha: 1)       // #172554
        case .input: color = NSColor(calibratedRed: 0.15, green: 0.39, blue: 0.92, alpha: 1)      // #2563EB
        case .submitting: color = NSColor(calibratedRed: 0.23, green: 0.51, blue: 0.96, alpha: 1) // #3B82F6
        case .thinking: color = NSColor(calibratedRed: 0.38, green: 0.65, blue: 0.98, alpha: 1)   // #60A5FA
        case .saving: color = NSColor(calibratedRed: 0.23, green: 0.51, blue: 0.96, alpha: 1)
        case .completed: color = NSColor(calibratedRed: 0.05, green: 0.60, blue: 0.25, alpha: 1)  // #109940 success green
        case .error: color = NSColor(calibratedRed: 0.85, green: 0.47, blue: 0.10, alpha: 1)
        }
        button.image = Self.dotImage(color: color)
        button.toolTip = BatteryMonitor.tooltip(for: BatteryMonitor.snapshot())

        switch state {
        case .thinking, .saving:
            startPulse(on: button)
        default:
            stopPulse(on: button)
        }
    }

    private func refreshBatteryTooltip() {
        statusItem?.button?.toolTip = BatteryMonitor.tooltip(for: BatteryMonitor.snapshot())
    }

    static func label(for state: QuickAccessState) -> String {
        switch state {
        case .idle: return "Ready"
        case .input: return "Input open"
        case .submitting: return "Submitting"
        case .thinking: return "Thinking"
        case .saving: return "Saving output"
        case .completed: return "Completed"
        case .error(let m): return "Error: \(m)"
        }
    }

    static func dotImage(color: NSColor) -> NSImage {
        let image = NSImage(size: NSSize(width: 14, height: 14))
        image.lockFocus()
        color.setFill()
        NSBezierPath(ovalIn: NSRect(x: 3, y: 3, width: 8, height: 8)).fill()
        image.unlockFocus()
        image.isTemplate = false
        return image
    }

    private func startPulse(on button: NSStatusBarButton) {
        guard pulseAnimation == nil else { return }
        button.wantsLayer = true
        let anim = CABasicAnimation(keyPath: "opacity")
        anim.fromValue = 1.0
        anim.toValue = 0.35
        anim.duration = 1.0 // 1s down + 1s up (autoreverse) = ~2s cycle
        anim.autoreverses = true
        anim.repeatCount = .infinity
        anim.timingFunction = CAMediaTimingFunction(name: .easeInEaseOut)
        button.layer?.add(anim, forKey: "vbi-thinking-pulse")
        pulseAnimation = anim
    }

    private func stopPulse(on button: NSStatusBarButton) {
        button.layer?.removeAnimation(forKey: "vbi-thinking-pulse")
        button.layer?.opacity = 1.0
        pulseAnimation = nil
    }
}
