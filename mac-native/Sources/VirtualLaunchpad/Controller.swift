import AppKit
import Foundation

/// Menghubungkan semua pad: tekanan dari HP (MIDI masuk) atau klik di Mac.
/// Setiap pad mengirim MIDI keluar lewat "Virtual Launchpad", lalu menjalankan aksinya.
@MainActor
final class Controller: ObservableObject {
    let store = Store()
    let midi = MidiInput()
    let midiOut = MidiOutput()
    let obs = OBSClient()
    let player = SoundPlayer()

    @Published var lastError: String?

    private var running: [Int: Task<Void, Never>] = [:]

    init() {
        midi.onNoteOn = { [weak self] note in
            Task { @MainActor in self?.padPressed(index: note - firstNote) }
        }
        obs.connect()
    }

    /// Dipanggil saat pad ditekan dari mana pun.
    func padPressed(index: Int) {
        guard store.slots.indices.contains(index) else { return }
        midiOut.sendNote(store.slots[index].note)
        run(index)
    }

    /// Menjalankan aksi slot secara berurutan. Pad yang sedang berjalan tidak bisa dipicu ulang.
    func run(_ index: Int) {
        guard store.slots.indices.contains(index), running[index] == nil else { return }
        let slot = store.slots[index]
        guard !slot.actions.isEmpty else { return }
        if slot.confirm && !confirm(slot) { return }

        running[index] = Task { @MainActor in
            do {
                for action in slot.actions {
                    try await perform(action)
                }
            } catch {
                lastError = error.localizedDescription
            }
            running[index] = nil
        }
    }

    func stopSounds() {
        player.stopAll()
    }

    private func perform(_ action: Action) async throws {
        switch action.kind {
        case .scene:
            _ = try await obs.send("SetCurrentProgramScene", ["sceneName": action.name])

        case .mute:
            if action.value == "toggle" {
                _ = try await obs.send("ToggleInputMute", ["inputName": action.name])
            } else {
                _ = try await obs.send("SetInputMute", [
                    "inputName": action.name,
                    "inputMuted": action.value == "mute",
                ])
            }

        case .stream:
            let request = ["start": "StartStream", "stop": "StopStream"][action.value] ?? "ToggleStream"
            _ = try await obs.send(request)

        case .record:
            let request = ["start": "StartRecord", "stop": "StopRecord"][action.value] ?? "ToggleRecord"
            _ = try await obs.send(request)

        case .sound:
            if let url = store.soundURL(file: action.file) {
                player.play(url)
            }

        case .wait:
            try await Task.sleep(nanoseconds: UInt64(max(0, action.ms)) * 1_000_000)
        }
    }

    private func confirm(_ slot: Slot) -> Bool {
        let name = slot.label.isEmpty ? "Slot \(slot.id + 1)" : slot.label
        let alert = NSAlert()
        alert.messageText = "Jalankan \"\(name)\"?"
        alert.addButton(withTitle: "Jalankan")
        alert.addButton(withTitle: "Batal")
        return alert.runModal() == .alertFirstButtonReturn
    }
}
