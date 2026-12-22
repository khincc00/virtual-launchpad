import SwiftUI

@main
struct VirtualLaunchpadApp: App {
    @StateObject private var controller = Controller()

    var body: some Scene {
        WindowGroup("Virtual Launchpad") {
            ContentView()
                .environmentObject(controller)
                .environmentObject(controller.store)
                .environmentObject(controller.midi)
                .environmentObject(controller.obs)
        }
        .defaultSize(width: 960, height: 640)
    }
}
