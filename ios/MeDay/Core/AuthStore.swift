import Foundation
import Security

enum AuthStore {
    private static let service = "com.yezi.meday"
    private static let urlAccount = "serverURL"
    private static let tokenAccount = "appToken"

    private static let lock = NSLock()
    private static var loaded = false
    private static var cachedURL: String = ""
    private static var cachedToken: String = ""

    private static func ensureLoaded() {
        lock.lock()
        if loaded {
            lock.unlock()
            return
        }
        let url = read(account: urlAccount) ?? ""
        let token = read(account: tokenAccount) ?? ""
        cachedURL = url
        cachedToken = token
        loaded = true
        lock.unlock()
    }

    static func loadServerURL() -> String {
        ensureLoaded()
        lock.lock()
        defer { lock.unlock() }
        return cachedURL
    }

    static func loadToken() -> String {
        ensureLoaded()
        lock.lock()
        defer { lock.unlock() }
        return cachedToken
    }

    static func save(serverURL: String, token: String) {
        let normalized = serverURL.trimmingCharacters(in: .whitespacesAndNewlines)
            .trimmingCharacters(in: CharacterSet(charactersIn: "/"))
        let cleanToken = token.trimmingCharacters(in: .whitespacesAndNewlines)
        write(account: urlAccount, value: normalized)
        write(account: tokenAccount, value: cleanToken)
        lock.lock()
        cachedURL = normalized
        cachedToken = cleanToken
        loaded = true
        lock.unlock()
    }

    static func clear() {
        delete(account: urlAccount)
        delete(account: tokenAccount)
        lock.lock()
        cachedURL = ""
        cachedToken = ""
        loaded = true
        lock.unlock()
    }

    static var isConfigured: Bool {
        ensureLoaded()
        lock.lock()
        defer { lock.unlock() }
        return !cachedURL.isEmpty && !cachedToken.isEmpty
    }

    // MARK: - Keychain Helpers

    private static func write(account: String, value: String) {
        guard let data = value.data(using: .utf8) else { return }
        delete(account: account)
        let query: [CFString: Any] = [
            kSecClass: kSecClassGenericPassword,
            kSecAttrService: service,
            kSecAttrAccount: account,
            kSecValueData: data,
            kSecAttrAccessible: kSecAttrAccessibleAfterFirstUnlock,
        ]
        SecItemAdd(query as CFDictionary, nil)
    }

    private static func read(account: String) -> String? {
        let query: [CFString: Any] = [
            kSecClass: kSecClassGenericPassword,
            kSecAttrService: service,
            kSecAttrAccount: account,
            kSecReturnData: true,
            kSecMatchLimit: kSecMatchLimitOne,
        ]
        var result: AnyObject?
        let status = SecItemCopyMatching(query as CFDictionary, &result)
        guard status == errSecSuccess, let data = result as? Data else { return nil }
        return String(data: data, encoding: .utf8)
    }

    private static func delete(account: String) {
        let query: [CFString: Any] = [
            kSecClass: kSecClassGenericPassword,
            kSecAttrService: service,
            kSecAttrAccount: account,
        ]
        SecItemDelete(query as CFDictionary)
    }
}
