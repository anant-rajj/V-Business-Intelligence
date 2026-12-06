import AppKit
import Carbon

/// Global hotkey via Carbon RegisterEventHotKey — zero dependencies,
/// works without Xcode/SwiftUI. Shortcut stored in UserDefaults:
///   vbi.hotkey.keyCode (default 40 = 'k'), vbi.hotkey.modifiers (carbon mask, default cmd+shift)
final class CarbonHotkey {
    static let keyCodeKey = "vbi.hotkey.keyCode"
    static let modifiersKey = "vbi.hotkey.modifiers"

    private var hotKeyRef: EventHotKeyRef?
    private var handlerRef: EventHandlerRef?
    private var onTrigger: (() -> Void)?

    var keyCode: UInt32 {
        get {
            let v = UInt32(UserDefaults.standard.integer(forKey: Self.keyCodeKey))
            return v == 0 ? 40 : v // default: 'k'
        }
        set { UserDefaults.standard.set(Int(newValue), forKey: Self.keyCodeKey) }
    }
    var modifiers: UInt32 {
        get {
            let v = UserDefaults.standard.integer(forKey: Self.modifiersKey)
            return v == 0 ? UInt32(cmdKey | shiftKey) : UInt32(v)
        }
        set { UserDefaults.standard.set(Int(newValue), forKey: Self.modifiersKey) }
    }

    func shortcutDescription() -> String {
        var parts: [String] = []
        if modifiers & UInt32(controlKey) != 0 { parts.append("⌃") }
        if modifiers & UInt32(optionKey) != 0 { parts.append("⌥") }
        if modifiers & UInt32(shiftKey) != 0 { parts.append("⇧") }
        if modifiers & UInt32(cmdKey) != 0 { parts.append("⌘") }
        parts.append(keyLabel(for: keyCode))
        return parts.joined()
    }

    private func keyLabel(for code: UInt32) -> String {
        let map: [UInt32: String] = [
            0: "A",1:"S",2:"D",3:"F",4:"H",5:"G",6:"Z",7:"X",8:"C",9:"V",11:"B",
            12:"Q",13:"W",14:"E",15:"R",16:"Y",17:"T",18:"1",19:"2",20:"3",21:"4",
            22:"6",23:"5",24:"=",25:"9",26:"7",27:"-",28:"8",29:"0",30:"]",31:"O",
            32:"U",33:"[",34:"I",35:"P",36:"↩",37:"L",38:"J",39:"'",40:"K",41:";",
            42:"\\",43:",",44:"/",45:"N",46:"M",47:".",48:"⇥",49:"Space",50:"`",
            51:"⌫",53:"⎋",122:"F1",120:"F2",99:"F5",118:"F3",96:"F4",97:"F6",
            98:"F7",100:"F8",101:"F9",109:"F10",103:"F11",111:"F12",115:"↖",116:"↘",
            119:"⌦",121:"⇞",117:"⇟",
        ]
        return map[code] ?? "key\(code)"
    }

    func register(onTrigger: @escaping () -> Void) {
        unregister()
        self.onTrigger = onTrigger

        var eventType = EventTypeSpec(
            eventClass: OSType(kEventClassKeyboard),
            eventKind: UInt32(kEventHotKeyPressed)
        )
        let selfPtr = Unmanaged.passUnretained(self).toOpaque()
        InstallEventHandler(GetApplicationEventTarget(), { _, event, userData -> OSStatus in
            guard let event, let userData else { return OSStatus(eventNotHandledErr) }
            var hotKeyID = EventHotKeyID()
            GetEventParameter(event, EventParamName(kEventParamDirectObject),
                              EventParamType(typeEventHotKeyID), nil,
                              MemoryLayout<EventHotKeyID>.size, nil, &hotKeyID)
            let hk = Unmanaged<CarbonHotkey>.fromOpaque(userData).takeUnretainedValue()
            if hotKeyID.id == 1 { hk.onTrigger?() }
            return noErr
        }, 1, &eventType, selfPtr, &handlerRef)

        var hotKeyID = EventHotKeyID(signature: OSType(0x56424951), id: 1) // 'VBIQ'
        let status = RegisterEventHotKey(keyCode, modifiers, hotKeyID,
                            GetApplicationEventTarget(), 0, &hotKeyRef)
        FileHandle.standardError.write("hotkey register status=\(status) key=\(keyCode) mods=\(modifiers)\n".data(using: .utf8)!)
    }

    func unregister() {
        if let ref = hotKeyRef {
            UnregisterEventHotKey(ref)
            hotKeyRef = nil
        }
        if let ref = handlerRef {
            RemoveEventHandler(ref)
            handlerRef = nil
        }
        onTrigger = nil
    }

    /// Carbon modifier mask from an NSEvent modifierFlags.
    static func carbonModifiers(from flags: NSEvent.ModifierFlags) -> UInt32 {
        var m: UInt32 = 0
        if flags.contains(.command) { m |= UInt32(cmdKey) }
        if flags.contains(.shift) { m |= UInt32(shiftKey) }
        if flags.contains(.option) { m |= UInt32(optionKey) }
        if flags.contains(.control) { m |= UInt32(controlKey) }
        return m
    }
}
