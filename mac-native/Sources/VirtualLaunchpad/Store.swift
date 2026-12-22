import Foundation

/// Nomor note pertama. Slot 1 = note 36, sama dengan urutan pad di HP.
let firstNote = 36
let slotCount = 32

enum ActionKind: String, Codable, CaseIterable, Identifiable {
    case scene, mute, stream, record, sound, wait

    var id: String { rawValue }

    var title: String {
        switch self {
        case .scene: return "Pindah scene"
        case .mute: return "Mute / unmute"
        case .stream: return "Stream"
        case .record: return "Rekam"
        case .sound: return "Putar suara"
        case .wait: return "Tunggu"
        }
    }
}

struct Action: Codable, Identifiable, Equatable {
    var id = UUID()
    var kind: ActionKind
    /// Nama scene atau input OBS.
    var name: String = ""
    /// Untuk mute: "toggle" / "mute" / "unmute". Untuk stream dan rekam: "toggle" / "start" / "stop".
    var value: String = "toggle"
    /// Durasi tunggu dalam milidetik.
    var ms: Int = 1000
    /// Nama file suara di folder aplikasi.
    var file: String?

    enum CodingKeys: String, CodingKey {
        case id, kind, name, value, ms, file
    }
}

struct Slot: Codable, Identifiable, Equatable {
    /// Urutan slot, 0...31. Note MIDI = firstNote + id.
    var id: Int
    var label: String
    /// true = minta konfirmasi sebelum aksi dijalankan (untuk stream dan scene saat live).
    var confirm: Bool = false
    var actions: [Action] = []

    var note: Int { firstNote + id }

    enum CodingKeys: String, CodingKey {
        case id, label, confirm, actions
        /// Format lama: satu file suara per slot. Dipertahankan agar konfigurasi lama tetap terbaca.
        case soundFile
    }

    init(id: Int, label: String = "", confirm: Bool = false, actions: [Action] = []) {
        self.id = id
        self.label = label
        self.confirm = confirm
        self.actions = actions
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        id = try c.decode(Int.self, forKey: .id)
        label = try c.decodeIfPresent(String.self, forKey: .label) ?? ""
        confirm = try c.decodeIfPresent(Bool.self, forKey: .confirm) ?? false
        actions = try c.decodeIfPresent([Action].self, forKey: .actions) ?? []
        if let legacy = try c.decodeIfPresent(String.self, forKey: .soundFile), actions.isEmpty {
            actions = [Action(kind: .sound, file: legacy)]
        }
    }

    func encode(to encoder: Encoder) throws {
        var c = encoder.container(keyedBy: CodingKeys.self)
        try c.encode(id, forKey: .id)
        try c.encode(label, forKey: .label)
        try c.encode(confirm, forKey: .confirm)
        try c.encode(actions, forKey: .actions)
    }
}

/// Menyimpan pengaturan slot dan file suara di ~/Library/Application Support/VirtualLaunchpad.
final class Store: ObservableObject {
    @Published var slots: [Slot]

    let soundsDir: URL
    private let configURL: URL

    init() {
        let base = FileManager.default
            .urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
            .appendingPathComponent("VirtualLaunchpad", isDirectory: true)
        soundsDir = base.appendingPathComponent("sounds", isDirectory: true)
        configURL = base.appendingPathComponent("config.json")
        try? FileManager.default.createDirectory(at: soundsDir, withIntermediateDirectories: true)

        if let data = try? Data(contentsOf: configURL),
           let loaded = try? JSONDecoder().decode([Slot].self, from: data),
           loaded.count == slotCount {
            slots = loaded
        } else {
            slots = (0..<slotCount).map { Slot(id: $0) }
        }
    }

    func save() {
        guard let data = try? JSONEncoder().encode(slots) else { return }
        try? data.write(to: configURL, options: .atomic)
    }

    func soundURL(file: String?) -> URL? {
        file.map { soundsDir.appendingPathComponent($0) }
    }

    /// Menyalin file ke folder aplikasi dan mengembalikan namanya.
    func importSound(from source: URL) -> String? {
        let ext = source.pathExtension.isEmpty ? "wav" : source.pathExtension
        let name = "\(UUID().uuidString).\(ext)"
        do {
            try FileManager.default.copyItem(at: source, to: soundsDir.appendingPathComponent(name))
            return name
        } catch {
            NSLog("Gagal menyalin suara: \(error.localizedDescription)")
            return nil
        }
    }

    func removeSoundFile(_ name: String?) {
        guard let name else { return }
        try? FileManager.default.removeItem(at: soundsDir.appendingPathComponent(name))
    }
}
