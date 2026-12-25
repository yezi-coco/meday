import Foundation

enum SnapshotCache {
    private static let folderName = "meday_snapshots"
    private static let ioQueue = DispatchQueue(label: "com.yezi.meday.snapshot", qos: .utility)
    private static let encoder = JSONEncoder()
    private static let decoder = JSONDecoder()

    private static var directory: URL {
        let caches = FileManager.default.urls(for: .cachesDirectory, in: .userDomainMask).first!
        let dir = caches.appendingPathComponent(folderName, isDirectory: true)
        if !FileManager.default.fileExists(atPath: dir.path) {
            try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        }
        return dir
    }

    static func save<T: Encodable & Sendable>(_ value: T, key: String) {
        ioQueue.async {
            let url = directory.appendingPathComponent("\(key).json")
            guard let data = try? encoder.encode(value) else { return }
            try? data.write(to: url, options: .atomic)
        }
    }

    static func load<T: Decodable>(_ type: T.Type, key: String) -> T? {
        let url = directory.appendingPathComponent("\(key).json")
        guard let data = try? Data(contentsOf: url) else { return nil }
        return try? decoder.decode(type, from: data)
    }

    static func totalBytes() -> Int64 {
        guard let files = try? FileManager.default.contentsOfDirectory(
            at: directory,
            includingPropertiesForKeys: [.fileSizeKey]
        ) else { return 0 }
        return files.reduce(0) { acc, file in
            let size = (try? file.resourceValues(forKeys: [.fileSizeKey]).fileSize) ?? 0
            return acc + Int64(size)
        }
    }

    static func sizeLabel() -> String {
        formatBytes(totalBytes())
    }

    static func sizeLabelAsync() async -> String {
        await withCheckedContinuation { cont in
            ioQueue.async {
                cont.resume(returning: formatBytes(totalBytes()))
            }
        }
    }

    private static func formatBytes(_ total: Int64) -> String {
        let bytes = Double(total)
        if bytes < 1024 { return "0 KB" }
        if bytes < 1024 * 1024 { return String(format: "%.0f KB", bytes / 1024.0) }
        return String(format: "%.1f MB", bytes / (1024.0 * 1024.0))
    }

    static func clearAll() {
        ioQueue.async {
            try? FileManager.default.removeItem(at: directory)
        }
    }
}
