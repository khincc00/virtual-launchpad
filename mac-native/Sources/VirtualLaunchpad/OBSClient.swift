import CryptoKit
import Foundation

enum OBSError: LocalizedError {
    case notConnected
    case request(String)

    var errorDescription: String? {
        switch self {
        case .notConnected: return "OBS belum terhubung"
        case .request(let message): return message
        }
    }
}

/// Klien OBS WebSocket v5. Semua state diubah di main thread.
final class OBSClient: ObservableObject {
    enum State: Equatable {
        case disconnected
        case connecting
        case connected
        case authFailed
    }

    @Published var state: State = .disconnected
    @Published var currentScene: String?
    @Published var scenes: [String] = []
    @Published var inputs: [String] = []
    @Published var streaming = false
    @Published var recording = false

    static let urlKey = "obs.url"
    static let passwordKey = "obs.password"

    private var task: URLSessionWebSocketTask?
    private let session = URLSession(configuration: .default)
    private var pending: [String: CheckedContinuation<[String: Any], Error>] = [:]
    private var seq = 0
    private var retryWork: DispatchWorkItem?

    var url: URL {
        let raw = UserDefaults.standard.string(forKey: OBSClient.urlKey) ?? "ws://127.0.0.1:4455"
        return URL(string: raw) ?? URL(string: "ws://127.0.0.1:4455")!
    }

    var password: String {
        UserDefaults.standard.string(forKey: OBSClient.passwordKey) ?? ""
    }

    var isConnected: Bool { state == .connected }

    func connect() {
        retryWork?.cancel()
        task?.cancel(with: .goingAway, reason: nil)
        state = .connecting

        var request = URLRequest(url: url)
        request.setValue("obswebsocket.json", forHTTPHeaderField: "Sec-WebSocket-Protocol")
        let socket = session.webSocketTask(with: request)
        task = socket
        socket.resume()
        listen(on: socket)
    }

    func disconnect() {
        retryWork?.cancel()
        task?.cancel(with: .normalClosure, reason: nil)
        task = nil
        failPending(OBSError.notConnected)
        state = .disconnected
    }

    // MARK: - Request

    /// Mengirim request ke OBS dan menunggu balasannya.
    func send(_ type: String, _ data: [String: Any] = [:]) async throws -> [String: Any] {
        guard isConnected else { throw OBSError.notConnected }
        return try await withCheckedThrowingContinuation { continuation in
            seq += 1
            let id = String(seq)
            pending[id] = continuation
            sendJSON(op: 6, d: ["requestType": type, "requestId": id, "requestData": data])
        }
    }

    // MARK: - Socket

    private func listen(on socket: URLSessionWebSocketTask) {
        socket.receive { [weak self] result in
            DispatchQueue.main.async {
                guard let self, self.task === socket else { return }
                switch result {
                case .failure:
                    self.handleClosed()
                case .success(let message):
                    if case .string(let text) = message {
                        self.handle(text)
                    }
                    self.listen(on: socket)
                }
            }
        }
    }

    private func handleClosed() {
        failPending(OBSError.notConnected)
        if state != .authFailed {
            state = .disconnected
            scheduleRetry()
        }
    }

    private func scheduleRetry() {
        retryWork?.cancel()
        let work = DispatchWorkItem { [weak self] in self?.connect() }
        retryWork = work
        DispatchQueue.main.asyncAfter(deadline: .now() + 3, execute: work)
    }

    private func sendJSON(op: Int, d: [String: Any]) {
        guard let data = try? JSONSerialization.data(withJSONObject: ["op": op, "d": d]),
              let text = String(data: data, encoding: .utf8) else { return }
        task?.send(.string(text)) { _ in }
    }

    private func handle(_ text: String) {
        guard let data = text.data(using: .utf8),
              let message = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let op = message["op"] as? Int,
              let d = message["d"] as? [String: Any] else { return }

        switch op {
        case 0:
            identify(hello: d)
        case 2:
            state = .connected
            loadInitialState()
        case 5:
            handleEvent(d)
        case 7:
            handleResponse(d)
        default:
            break
        }
    }

    private func identify(hello d: [String: Any]) {
        var identify: [String: Any] = [
            "rpcVersion": 1,
            "eventSubscriptions": (1 << 2) | (1 << 3) | (1 << 6), // Scenes, Inputs, Outputs
        ]
        if let auth = d["authentication"] as? [String: Any],
           let challenge = auth["challenge"] as? String,
           let salt = auth["salt"] as? String {
            let secret = Self.base64SHA256(password + salt)
            identify["authentication"] = Self.base64SHA256(secret + challenge)
        }
        sendJSON(op: 1, d: identify)
    }

    private static func base64SHA256(_ text: String) -> String {
        Data(SHA256.hash(data: Data(text.utf8))).base64EncodedString()
    }

    // MARK: - State

    private func loadInitialState() {
        Task { @MainActor in
            do {
                let scene = try await send("GetCurrentProgramScene")
                currentScene = scene["currentProgramSceneName"] as? String

                let stream = try await send("GetStreamStatus")
                streaming = stream["outputActive"] as? Bool ?? false

                let record = try await send("GetRecordStatus")
                recording = record["outputActive"] as? Bool ?? false

                let sceneList = try await send("GetSceneList")
                let entries = sceneList["scenes"] as? [[String: Any]] ?? []
                scenes = entries.compactMap { $0["sceneName"] as? String }

                let inputList = try await send("GetInputList")
                let inputEntries = inputList["inputs"] as? [[String: Any]] ?? []
                inputs = inputEntries.compactMap { $0["inputName"] as? String }
            } catch {
                NSLog("Gagal membaca status OBS: \(error.localizedDescription)")
            }
        }
    }

    private func handleEvent(_ d: [String: Any]) {
        guard let type = d["eventType"] as? String else { return }
        let data = d["eventData"] as? [String: Any] ?? [:]
        switch type {
        case "CurrentProgramSceneChanged":
            currentScene = data["sceneName"] as? String
        case "StreamStateChanged":
            streaming = data["outputActive"] as? Bool ?? streaming
        case "RecordStateChanged":
            recording = data["outputActive"] as? Bool ?? recording
        default:
            break
        }
    }

    private func handleResponse(_ d: [String: Any]) {
        guard let id = d["requestId"] as? String,
              let continuation = pending.removeValue(forKey: id) else { return }
        let status = d["requestStatus"] as? [String: Any] ?? [:]
        if status["result"] as? Bool == true {
            continuation.resume(returning: d["responseData"] as? [String: Any] ?? [:])
        } else {
            let comment = status["comment"] as? String ?? "Permintaan OBS gagal"
            continuation.resume(throwing: OBSError.request(comment))
        }
    }

    private func failPending(_ error: Error) {
        for continuation in pending.values {
            continuation.resume(throwing: error)
        }
        pending.removeAll()
    }
}
