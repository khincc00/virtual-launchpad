import AVFoundation
import Foundation

/// Memutar suara di Mac. Setiap pemicu punya pemutar sendiri, jadi beberapa suara bisa berbunyi bersamaan.
final class SoundPlayer {
    private var active: [AVAudioPlayer] = []

    func play(_ url: URL) {
        guard let player = try? AVAudioPlayer(contentsOf: url) else {
            NSLog("Tidak bisa membuka suara: \(url.lastPathComponent)")
            return
        }
        player.prepareToPlay()
        player.play()
        active.append(player)

        DispatchQueue.main.asyncAfter(deadline: .now() + player.duration + 0.5) { [weak self] in
            self?.active.removeAll { $0 === player }
        }
    }

    func stopAll() {
        active.forEach { $0.stop() }
        active.removeAll()
    }
}
