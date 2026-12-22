import AppKit
import SwiftUI
import UniformTypeIdentifiers

struct ContentView: View {
    @EnvironmentObject var controller: Controller
    @EnvironmentObject var store: Store
    @EnvironmentObject var midi: MidiInput
    @EnvironmentObject var obs: OBSClient

    @State private var selected = 0
    @State private var showSettings = false
    /// Mode edit: klik slot untuk memilih dan mengatur. Mode biasa: klik slot = tekan pad.
    @State private var editMode = false

    private let columns = Array(repeating: GridItem(.flexible(), spacing: 8), count: 8)

    var body: some View {
        HStack(alignment: .top, spacing: 0) {
            VStack(alignment: .leading, spacing: 14) {
                header
                LazyVGrid(columns: columns, spacing: 8) {
                    ForEach(store.slots) { slot in
                        slotButton(slot)
                    }
                }
                Spacer(minLength: 0)
            }
            .padding(20)
            .frame(maxWidth: .infinity, alignment: .topLeading)

            Divider()

            ScrollView {
                editor
                    .padding(20)
            }
            .frame(width: 340)
        }
        .frame(minWidth: 960, minHeight: 600)
        .onChange(of: store.slots) { _ in store.save() }
        .sheet(isPresented: $showSettings) {
            SettingsView(obs: obs, isPresented: $showSettings)
        }
    }

    // MARK: - Header

    private var header: some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack(spacing: 10) {
                Text("OBS")
                    .font(.headline)
                Text(obsStatusText)
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
                if obs.streaming { badge("LIVE", color: .red) }
                if obs.recording { badge("REC", color: .purple) }
                Spacer()
                Toggle(isOn: $editMode) {
                    Text(editMode ? "Selesai edit" : "Edit pad")
                }
                .toggleStyle(.button)
                Button("Pengaturan OBS") { showSettings = true }
            }
            if let scene = obs.currentScene {
                Text("Scene aktif: \(scene)")
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }
            Text("Pad MIDI: \(MidiOutput.deviceName) (pilih di Advanced Scene Switcher)")
                .font(.caption)
                .foregroundStyle(.secondary)
            Text(midi.sourceNames.isEmpty
                 ? "HP: belum tersambung lewat Bluetooth MIDI"
                 : "HP: \(midi.sourceNames.joined(separator: ", "))")
                .font(.caption)
                .foregroundStyle(.secondary)
            if let error = controller.lastError {
                Text(error)
                    .font(.caption)
                    .foregroundStyle(.red)
            }
        }
    }

    private var obsStatusText: String {
        switch obs.state {
        case .connected: return "Terhubung"
        case .connecting: return "Menghubungkan…"
        case .authFailed: return "Password salah"
        case .disconnected: return "Terputus"
        }
    }

    private func badge(_ text: String, color: Color) -> some View {
        Text(text)
            .font(.system(size: 11, weight: .bold))
            .padding(.horizontal, 8)
            .padding(.vertical, 2)
            .background(Capsule().fill(color))
            .foregroundStyle(.white)
    }

    // MARK: - Slot

    private func slotButton(_ slot: Slot) -> some View {
        let isPressed = midi.lastNote == slot.note
        let isSelected = selected == slot.id
        let hasActions = !slot.actions.isEmpty

        return Button {
            if editMode {
                selected = slot.id
            } else {
                controller.padPressed(index: slot.id)
            }
        } label: {
            VStack(spacing: 4) {
                Text(slot.label.isEmpty ? "Slot \(slot.id + 1)" : slot.label)
                    .font(.system(size: 12, weight: .semibold))
                    .lineLimit(2)
                    .multilineTextAlignment(.center)
                Text("\(slot.note)")
                    .font(.system(size: 10, design: .monospaced))
                    .foregroundStyle(.secondary)
            }
            .frame(maxWidth: .infinity, minHeight: 56)
            .padding(6)
            .background(
                RoundedRectangle(cornerRadius: 10)
                    .fill(isPressed ? Color.accentColor.opacity(0.9)
                          : hasActions ? Color.accentColor.opacity(0.25)
                          : Color.secondary.opacity(0.12))
            )
            .overlay(
                RoundedRectangle(cornerRadius: 10)
                    .stroke(isSelected ? Color.primary : Color.clear, lineWidth: 2)
            )
        }
        .buttonStyle(.plain)
    }

    // MARK: - Editor

    private var editor: some View {
        VStack(alignment: .leading, spacing: 14) {
            Text("Slot \(selected + 1) · note \(firstNote + selected)")
                .font(.headline)

            VStack(alignment: .leading, spacing: 6) {
                Text("Nama")
                    .font(.caption)
                    .foregroundStyle(.secondary)
                TextField("Mis. Tawa", text: $store.slots[selected].label)
                    .textFieldStyle(.roundedBorder)
            }

            Toggle("Konfirmasi sebelum jalan", isOn: $store.slots[selected].confirm)

            Divider()

            Text("Aksi (berurutan)")
                .font(.caption)
                .foregroundStyle(.secondary)

            if store.slots[selected].actions.isEmpty {
                Text("Belum ada aksi.")
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
            }

            ForEach(Array(store.slots[selected].actions.enumerated()), id: \.element.id) { index, action in
                ActionRow(
                    action: binding(for: index),
                    scenes: obs.scenes,
                    inputs: obs.inputs,
                    onMoveUp: index > 0 ? { move(index, by: -1) } : nil,
                    onMoveDown: index < store.slots[selected].actions.count - 1 ? { move(index, by: 1) } : nil,
                    onDelete: { delete(index) },
                    onPickSound: { pickSound(forAction: index) }
                )
            }

            Menu("+ Tambah aksi") {
                ForEach(ActionKind.allCases) { kind in
                    Button(kind.title) { addAction(kind) }
                }
            }
            .menuStyle(.borderlessButton)
            .fixedSize()

            Divider()

            HStack {
                Button("Tes slot") { controller.run(selected) }
                    .disabled(store.slots[selected].actions.isEmpty)
                Button("Stop suara") { controller.stopSounds() }
            }
        }
    }

    private func binding(for index: Int) -> Binding<Action> {
        Binding(
            get: { store.slots[selected].actions[index] },
            set: { store.slots[selected].actions[index] = $0 }
        )
    }

    private func addAction(_ kind: ActionKind) {
        store.slots[selected].actions.append(Action(kind: kind))
    }

    private func move(_ index: Int, by offset: Int) {
        let target = index + offset
        store.slots[selected].actions.swapAt(index, target)
    }

    private func delete(_ index: Int) {
        let removed = store.slots[selected].actions.remove(at: index)
        if removed.kind == .sound { store.removeSoundFile(removed.file) }
    }

    private func pickSound(forAction index: Int) {
        let panel = NSOpenPanel()
        panel.allowedContentTypes = [.audio]
        panel.allowsMultipleSelection = false
        panel.canChooseDirectories = false
        panel.message = "Pilih file suara"
        guard panel.runModal() == .OK, let url = panel.url,
              let name = store.importSound(from: url) else { return }
        let old = store.slots[selected].actions[index].file
        store.slots[selected].actions[index].file = name
        store.removeSoundFile(old)
    }
}

// MARK: - Satu baris aksi

private struct ActionRow: View {
    @Binding var action: Action
    let scenes: [String]
    let inputs: [String]
    let onMoveUp: (() -> Void)?
    let onMoveDown: (() -> Void)?
    let onDelete: () -> Void
    let onPickSound: () -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack(spacing: 6) {
                Picker("", selection: $action.kind) {
                    ForEach(ActionKind.allCases) { kind in
                        Text(kind.title).tag(kind)
                    }
                }
                .labelsHidden()
                .frame(maxWidth: .infinity, alignment: .leading)

                Button { onMoveUp?() } label: { Image(systemName: "arrow.up") }
                    .disabled(onMoveUp == nil)
                Button { onMoveDown?() } label: { Image(systemName: "arrow.down") }
                    .disabled(onMoveDown == nil)
                Button(role: .destructive) { onDelete() } label: { Image(systemName: "trash") }
            }
            .buttonStyle(.borderless)

            detail
        }
        .padding(10)
        .background(RoundedRectangle(cornerRadius: 8).fill(Color.secondary.opacity(0.08)))
    }

    @ViewBuilder
    private var detail: some View {
        switch action.kind {
        case .scene:
            nameField(placeholder: "Nama scene", options: scenes)

        case .mute:
            nameField(placeholder: "Nama input (mic)", options: inputs)
            Picker("", selection: $action.value) {
                Text("Toggle").tag("toggle")
                Text("Mute").tag("mute")
                Text("Unmute").tag("unmute")
            }
            .labelsHidden()

        case .stream, .record:
            Picker("", selection: $action.value) {
                Text("Toggle").tag("toggle")
                Text("Mulai").tag("start")
                Text("Berhenti").tag("stop")
            }
            .labelsHidden()

        case .sound:
            HStack {
                Text(action.file == nil ? "Belum ada file" : "File terpasang")
                    .font(.caption)
                    .foregroundStyle(.secondary)
                Spacer()
                Button("Pilih…") { onPickSound() }
            }

        case .wait:
            HStack {
                TextField("ms", value: $action.ms, format: .number)
                    .textFieldStyle(.roundedBorder)
                    .frame(width: 90)
                Text("milidetik")
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }
        }
    }

    private func nameField(placeholder: String, options: [String]) -> some View {
        HStack {
            TextField(placeholder, text: $action.name)
                .textFieldStyle(.roundedBorder)
            if !options.isEmpty {
                Menu {
                    ForEach(options, id: \.self) { option in
                        Button(option) { action.name = option }
                    }
                } label: {
                    Image(systemName: "list.bullet")
                }
                .menuStyle(.borderlessButton)
                .fixedSize()
            }
        }
    }
}

// MARK: - Pengaturan OBS

private struct SettingsView: View {
    @ObservedObject var obs: OBSClient
    @Binding var isPresented: Bool

    @AppStorage(OBSClient.urlKey) private var url = "ws://127.0.0.1:4455"
    @AppStorage(OBSClient.passwordKey) private var password = ""

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            Text("Pengaturan OBS")
                .font(.headline)
            TextField("Alamat WebSocket", text: $url)
                .textFieldStyle(.roundedBorder)
            SecureField("Password (kosongkan jika tidak ada)", text: $password)
                .textFieldStyle(.roundedBorder)
            Text("Di OBS: Tools → WebSocket Server Settings. Password harus sama dengan yang diisi di sini.")
                .font(.caption)
                .foregroundStyle(.secondary)
            HStack {
                Spacer()
                Button("Batal") { isPresented = false }
                Button("Simpan & sambungkan") {
                    obs.connect()
                    isPresented = false
                }
                .keyboardShortcut(.defaultAction)
            }
        }
        .padding(20)
        .frame(width: 420)
    }
}
