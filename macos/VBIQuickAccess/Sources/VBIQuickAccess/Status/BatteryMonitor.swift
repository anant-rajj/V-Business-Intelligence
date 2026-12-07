import Foundation
import IOKit.ps

struct BatterySnapshot {
    var percent: Int?
    var isCharging: Bool
    var isCharged: Bool
    var onACPower: Bool
    var present: Bool
}

enum BatteryMonitor {
    static func snapshot() -> BatterySnapshot {
        var snap = BatterySnapshot(percent: nil, isCharging: false, isCharged: false, onACPower: false, present: false)
        guard let info = IOPSCopyPowerSourcesInfo()?.takeRetainedValue(),
              let list = IOPSCopyPowerSourcesList(info)?.takeRetainedValue() as? [CFTypeRef]
        else { return snap }

        for ps in list {
            guard let desc = IOPSGetPowerSourceDescription(info, ps)?.takeUnretainedValue() as? [String: Any],
                  (desc["Type"] as? String) == "InternalBattery"
            else { continue }

            snap.present = (desc["Is Present"] as? Int).map { $0 != 0 } ?? false
            snap.onACPower = (desc["Power Source State"] as? String) == "AC Power"
            snap.isCharging = (desc["Is Charging"] as? Int).map { $0 != 0 } ?? false
            snap.isCharged = (desc["Is Charged"] as? Int).map { $0 != 0 } ?? false
            if let cur = desc["Current Capacity"] as? Int,
               let max = desc["Max Capacity"] as? Int, max > 0 {
                snap.percent = Int((Double(cur) / Double(max) * 100).rounded())
            }
            break
        }
        return snap
    }

    static func statusLine(for b: BatterySnapshot) -> String {
        if b.isCharging { return "Status: Charging" }
        if b.onACPower { return b.isCharged ? "Status: Charged" : "Status: On AC power" }
        return "Status: Not charging — plug in charger"
    }

    static func tooltip(for b: BatterySnapshot) -> String {
        guard b.present, let pct = b.percent else { return "Charge your Mac" }
        if b.isCharging { return "Battery \(pct)% — Charging" }
        if b.onACPower { return b.isCharged ? "Battery \(pct)% — Charged" : "Battery \(pct)% — On AC power" }
        return "Battery \(pct)% — Plug in to charge"
    }
}
