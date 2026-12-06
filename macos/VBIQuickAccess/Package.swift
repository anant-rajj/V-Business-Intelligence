// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "VBIQuickAccess",
    platforms: [.macOS(.v14)],
    products: [
        .executable(name: "VBIQuickAccess", targets: ["VBIQuickAccess"])
    ],
    targets: [
        .executableTarget(
            name: "VBIQuickAccess",
            path: "Sources/VBIQuickAccess"
        )
    ]
)
