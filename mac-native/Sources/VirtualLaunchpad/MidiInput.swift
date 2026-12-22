import CoreMIDI
import Foundation

/// Membaca Note On dari semua sumber MIDI (termasuk HP lewat Bluetooth MIDI).
final class MidiInput: ObservableObject {
    @Published var sourceNames: [String] = []
    @Published var lastNote: Int?

    /// Dipanggil di main thread setiap ada Note On dengan velocity > 0.
    var onNoteOn: ((Int) -> Void)?

    private var client = MIDIClientRef()
    private var port = MIDIPortRef()

    init() {
        MIDIClientCreateWithBlock("VirtualLaunchpad" as CFString, &client) { [weak self] notification in
            let id = notification.pointee.messageID
            if id == .msgObjectAdded || id == .msgObjectRemoved {
                DispatchQueue.main.async { self?.connectAll() }
            }
        }
        MIDIInputPortCreateWithBlock(client, "Input" as CFString, &port) { [weak self] packetList, _ in
            self?.handle(packetList)
        }
        connectAll()
    }

    /// Menyambungkan port ke semua sumber MIDI yang sedang tersedia.
    func connectAll() {
        var names: [String] = []
        for i in 0..<MIDIGetNumberOfSources() {
            let source = MIDIGetSource(i)
            let name = displayName(of: source)
            // Jangan membaca output pad sendiri (endpoint virtual dan IAC Bus 1), supaya pad tidak memicu dirinya sendiri
            if name == MidiOutput.deviceName || name == MidiOutput.iacBusName { continue }
            MIDIPortConnectSource(port, source, nil)
            names.append(name)
        }
        sourceNames = names
    }

    private func displayName(of endpoint: MIDIEndpointRef) -> String {
        var param: Unmanaged<CFString>?
        guard MIDIObjectGetStringProperty(endpoint, kMIDIPropertyDisplayName, &param) == noErr,
              let name = param?.takeRetainedValue() else {
            return "Tidak diketahui"
        }
        return name as String
    }

    private func handle(_ listPointer: UnsafePointer<MIDIPacketList>) {
        let count = Int(listPointer.pointee.numPackets)
        var packet = listPointer.pointee.packet
        for index in 0..<count {
            let length = Int(packet.length)
            let bytes: [UInt8] = withUnsafeBytes(of: packet.data) { Array($0.prefix(length)) }
            parse(bytes)
            if index < count - 1 {
                packet = MIDIPacketNext(&packet).pointee
            }
        }
    }

    private func parse(_ bytes: [UInt8]) {
        var i = 0
        while i < bytes.count {
            let status = bytes[i]
            guard status & 0x80 != 0 else {
                i += 1
                continue
            }
            let kind = status & 0xF0
            if kind == 0x90, i + 2 < bytes.count {
                let note = Int(bytes[i + 1])
                let velocity = bytes[i + 2]
                if velocity > 0 {
                    DispatchQueue.main.async { [weak self] in
                        self?.lastNote = note
                        self?.onNoteOn?(note)
                    }
                }
                i += 3
            } else if (kind == 0x80 || kind == 0xA0 || kind == 0xB0 || kind == 0xE0), i + 2 < bytes.count {
                i += 3
            } else if (kind == 0xC0 || kind == 0xD0), i + 1 < bytes.count {
                i += 2
            } else {
                i += 1
            }
        }
    }
}
