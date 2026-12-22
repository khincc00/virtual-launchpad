import CoreMIDI
import Foundation

/// Mengirim pad sebagai MIDI. Dikirim ke dua tempat:
/// - perangkat virtual "Virtual Launchpad" (dipakai aplikasi yang mendukung endpoint virtual)
/// - IAC Driver Bus 1 (bawaan macOS, terbaca Advanced Scene Switcher di OBS)
final class MidiOutput {
    static let deviceName = "Virtual Launchpad"
    /// Nama bus IAC yang dikirimi pad. Jangan dibaca lagi oleh input, supaya tidak terjadi loop.
    static let iacBusName = "IAC Driver Bus 1"

    private var client = MIDIClientRef()
    private var source = MIDIEndpointRef()
    private var outPort = MIDIPortRef()
    private var iacDestination: MIDIEndpointRef?

    init() {
        MIDIClientCreateWithBlock("VirtualLaunchpadOut" as CFString, &client) { _ in }
        MIDISourceCreate(client, MidiOutput.deviceName as CFString, &source)
        MIDIOutputPortCreate(client, "Output" as CFString, &outPort)
        iacDestination = MidiOutput.findDestination(named: MidiOutput.iacBusName)
    }

    deinit {
        MIDIEndpointDispose(source)
        MIDIPortDispose(outPort)
        MIDIClientDispose(client)
    }

    /// Note On, lalu Note Off setelah durasi. Dipakai seperti tekanan pad.
    func sendNote(_ note: Int, velocity: UInt8 = 127, durationMs: Int = 100, channel: UInt8 = 0) {
        let key = UInt8(clamping: note)
        send([0x90 | channel, key, velocity])
        DispatchQueue.main.asyncAfter(deadline: .now() + .milliseconds(durationMs)) { [weak self] in
            self?.send([0x80 | channel, key, 0])
        }
    }

    private func send(_ bytes: [UInt8]) {
        var list = MIDIPacketList()
        withUnsafeMutablePointer(to: &list) { listPointer in
            let first = MIDIPacketListInit(listPointer)
            _ = MIDIPacketListAdd(listPointer, MemoryLayout<MIDIPacketList>.size, first, 0, bytes.count, bytes)
            MIDIReceived(source, listPointer)
            if let destination = iacDestination {
                MIDISend(outPort, destination, listPointer)
            }
        }
    }

    private static func findDestination(named target: String) -> MIDIEndpointRef? {
        for i in 0..<MIDIGetNumberOfDestinations() {
            let endpoint = MIDIGetDestination(i)
            var param: Unmanaged<CFString>?
            guard MIDIObjectGetStringProperty(endpoint, kMIDIPropertyDisplayName, &param) == noErr,
                  let name = param?.takeRetainedValue() as String?,
                  name == target else { continue }
            return endpoint
        }
        return nil
    }
}
