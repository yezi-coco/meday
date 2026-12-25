import Foundation
import Security

enum AuthStore {
    private static let service = "com.yezi.meday"
    private static let urlAccount = "serverURL"
    private static let tokenAccount = "appToken"

    static func loadServerURL() -> String {
        read(account: urlAccount) ?? ""
    }

    static func loadToken() -> String {
        read(account: tokenAccount) ?? ""
    }

    static func save(serverURL: String, token: String) {
        let normalized = serverURL.trimmingCharacters(in: .whitespacesAndNewlines)
            .trimmingCharacters(in: CharacterSet(charactersIn: "/"))
        write(account: urlAccount, value: normalized)
        write(account: tokenAccount, value: token.trimmingCharacters(in: .whitespacesAndNewlines))
    }

    static func clear() {
        delete(account: urlAccount)
        delete(account: tokenAccount)
    }

    static var isConfigured: Bool {
        !loadServerURL().isEmpty && !loadToken().isEmpty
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
