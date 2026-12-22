// swift-tools-version:5.9
import PackageDescription

let package = Package(
    name: "VirtualLaunchpad",
    platforms: [.macOS(.v13)],
    targets: [
        .executableTarget(
            name: "VirtualLaunchpad",
            path: "Sources/VirtualLaunchpad"
        )
    ]
)
